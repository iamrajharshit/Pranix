# SPDX-License-Identifier: AGPL-3.0-only
"""Sentence-by-sentence output check while VEDA streams (FR-CHAT-03).

Pieces arrive in any size; a sentence is sent only once it is complete and has passed the same checks
as every reading (no numerals, fear, medical words or template tokens) plus the entity check against
the chart facts (planets, signs, stars, houses and charts that the facts never mention). A failing
sentence is replaced by one calm line and counted; its words are never logged (rule 3). A sentence that
puts a planet in a house or sign the chart doesn't is replaced too (insight.placements).
"""

from __future__ import annotations

import re
from collections.abc import Iterator

import structlog

from ..insight.inspect_reading import unknown_names
from ..insight.placements import Truth, wrong_claims
from ..insight.validators import GuardrailError, check_text
from .copy import SAFE_LINE

log = structlog.get_logger()

MAX_CHARS = 1400  # about 120 words and room to finish; the prompt asks for 60 to 120 words
_END = re.compile(r"(?<=[.!?…])[\"')\]]*\s+|\n{2,}")
_MARKUP = re.compile(r"^\s*(?:[#>*-]+|\d+[.)])\s+|\*\*|__|`")


class Guard:
    def __init__(self, given: str, truth: Truth | None = None, keep: bool = False) -> None:
        self.given, self.truth = given, truth
        # D88 developer view only: the refused sentences with their rule, kept in memory for this turn
        self.dropped: list[dict[str, str]] | None = [] if keep else None
        self.buffer = ""
        self.sent = 0
        self.replaced = 0
        self.rules: list[str] = []
        self.full = False
        self._last_safe = False

    def feed(self, piece: str) -> Iterator[str]:
        """Complete, checked sentences (with their trailing space) ready to send."""
        if self.full:
            return
        self.buffer += piece
        while not self.full:
            m = _END.search(self.buffer)
            if m is None:
                return
            sentence, self.buffer = self.buffer[: m.start()], self.buffer[m.end() :]
            sep = "\n\n" if "\n\n" in m.group(0) else " "
            out = self._check(sentence)
            if out:
                yield out + sep

    def flush(self) -> Iterator[str]:
        rest, self.buffer = self.buffer, ""
        if rest.strip() and not self.full:
            out = self._check(rest)
            if out:
                yield out

    def _check(self, sentence: str) -> str | None:
        text = _MARKUP.sub("", sentence).strip()
        if not text:
            return None
        rule = None
        try:
            check_text("chat", text)
        except GuardrailError as e:
            rule = e.rule
        if rule is None and unknown_names(text, self.given):
            rule = "UNKNOWN_ENTITY"
        if rule is None and self.truth is not None and wrong_claims(text, self.truth):
            rule = "WRONG_PLACEMENT"  # "Saturn is in the seventh house" when it sits in the third
        if rule is not None:
            self.replaced += 1
            self.rules.append(rule)
            if self.dropped is not None:
                self.dropped.append({"rule": rule, "sentence": text})
            log.info("chat.guard", rule=rule)  # the rule only, never the sentence
            if self._last_safe:
                return None  # one calm line is enough, however many sentences failed in a row
            self._last_safe = True
            text = SAFE_LINE
        else:
            self._last_safe = False
        if self.sent + len(text) > MAX_CHARS:
            self.full = True
            return None
        self.sent += len(text) + 1
        return text
