# SPDX-License-Identifier: AGPL-3.0-only
"""VEDA's fixed lines: the ones said without any AI (persona spec v0.2 §4).

DRAFT for the owner's voice review (persona spec §6). The support message (FR-CHAT-04) names the
Government of India's Tele-MANAS helpline (14416 or 1-800-891-4416, free, 24x7; checked 28 Nov 2026)
and India's emergency number 112. It is the one place VEDA shows digits: phone numbers to call, not
chart facts, so it is not insight text and NO_NUMERALS does not apply to it.
"""

from __future__ import annotations

from typing import Any

GREETING = (
    "Hi, I'm VEDA, an AI guide for your chart. I'm happy to talk it through with you. Where would you like to start?"
)

# a sentence the guard refused (FR-CHAT-03)
SAFE_LINE = "I'll leave that part out, because I can only speak from your chart's facts."

REDIRECT = {
    "prediction": (
        "I can't say when or whether something will happen. Your chart shows tendencies, not dates or events. "
        "What I can do is look at the theme behind your question. Want to try that?"
    ),
    "advice": (
        "I'm not the right guide for that one. A doctor, a lawyer or a financial adviser can help you properly. "
        "I'm here if you'd like to look at your chart too."
    ),
    "identity": (
        "No, I'm an AI guide. I only work from the chart facts on this page, and I try to keep things simple. "
        "What would you like to look at?"
    ),
    "transit": (
        "I only look at your birth chart, not today's sky or the year ahead. "
        "Is there a part of your chart you'd like to explore instead?"
    ),
}

PREPARED_INTRO = "I can't reach my thinking tools right now, so here is what your chart says directly."
PREPARED_OUTRO = "Ask me again in a little while and I can say more."

SUPPORT: dict[str, Any] = {
    "title": "You matter, and help is here",
    "text": (
        "I'm really sorry you're going through this. I'm an AI guide for your chart, and this is more important "
        "than any chart. Please talk to someone who can help right now."
    ),
    "contacts": [
        {
            "name": "Tele-MANAS, Government of India",
            "detail": "Free, confidential, any time of day, in many languages.",
            "tel": "14416",
            "also": "1-800-891-4416",
        },
        {"name": "Emergency", "detail": "If you or someone else is in danger right now.", "tel": "112", "also": None},
    ],
    "outside": "Outside India, please call your local emergency number or a crisis line near you.",
    "close": "If you can, tell someone you trust how you're feeling. You don't have to carry this alone.",
}
