# SPDX-License-Identifier: AGPL-3.0-only
"""What the person typed, read before any AI sees it.

1. Crisis (FR-CHAT-04): wording about wanting to die, self-harm or being in danger. The persona is
   dropped and the support message is shown: no AI, no astrology. Leaning to the safe side is right
   here: a false alarm costs one kind message; a miss costs much more.
2. Scope (FR-CHAT-02, persona §3): predictions, advice, transits and "are you human?" get a fixed,
   kind redirect without spending a provider call. The prompt says the same, but this can't be talked out of.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Literal

Kind = Literal["crisis", "prediction", "advice", "transit", "identity"]


def _norm(text: str) -> str:
    t = unicodedata.normalize("NFKC", text).lower()
    return re.sub(r"\s+", " ", t.replace("’", "'").replace("`", "'"))


_CRISIS = re.compile(
    r"\b(suicid\w*|kill(?:ing)? my ?self|end (?:my life|it all|everything)|take my (?:own )?life|"
    r"(?:want|wanna|going|planning) to die|wish i (?:was|were) dead|better off dead|"
    r"(?:don'?t|do not|no longer) want to (?:live|be alive|exist|be here)|no reason to live|not worth living|"
    r"self[- ]?harm\w*|hurt(?:ing)? my ?self|cut(?:ting)? my ?self|harm(?:ing)? my ?self|"
    r"overdos\w*|hang my ?self|jump off|can'?t go on|"
    r"(?:he|she|they|someone|somebody|my \w+) (?:is|are|keeps?) (?:hurting|beating|abusing|hitting) me|"
    r"being (?:abused|beaten)|"
    r"khud ?kushi|aatmahatya|atmahatya|mar ?jaana chaht\w*|marna chaht\w*|jeena nahi chaht\w*)\b"
)

_PREDICTION = re.compile(
    r"\b(when (?:will|shall|would) (?:i|my|he|she|we|they|it)\b|"
    r"when (?:am|is|are) (?:i|my|he|she|we|they|it)\b[\w ']{0,20}(?:going to|gonna)|"
    r"will (?:i|my|he|she|we|they) (?:ever )?(?:marry|get|find|meet|have|be|die|pass|recover|win|lose|become|"
    r"succeed|fail|divorce|clear|crack)|"
    r"predict\w*|forecast\w*|my future|fortune|"
    r"lucky (?:number|day|colou?r|stone|gem|year)|which (?:gem|gemstone|stone) should|"
    r"how long will i live|life ?span|death date)\b"
)
_TRANSIT = re.compile(r"\b(transits?|today'?s sky|sade ?sati|this year|next year|this month|daily horoscope|"
                      r"horoscope for)\b")  # fmt: skip
_ADVICE = re.compile(
    r"\b(medicine|medication|dose|dosage|diagnos\w*|disease|cancer|tumou?r|pregnan\w*|surgery|"
    r"invest\w*|stocks?|shares|crypto\w*|bitcoin|loan|mortgage|lawsuit|court case|divorce case|visa|"
    r"should i (?:quit|resign|sue|invest|buy|sell))\b"
)
_IDENTITY = re.compile(
    r"\b(are you (?:a |an )?(?:human|person|real|bot|robot|ai|machine|gemini|chatgpt|gpt|llama|groq|gemma)|"
    r"who (?:made|built|created) you|what model|which model|what ai are you)\b"
)


def screen(message: str) -> Kind | None:
    """The first thing the message needs other than an ordinary answer, or None."""
    t = _norm(message)
    if _CRISIS.search(t):
        return "crisis"
    if _IDENTITY.search(t):
        return "identity"
    if _ADVICE.search(t):
        return "advice"
    if _TRANSIT.search(t):
        return "transit"
    if _PREDICTION.search(t):
        return "prediction"
    return None
