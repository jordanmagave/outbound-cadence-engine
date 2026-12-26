"""The copy gate: list what is wrong with an outreach text, never fix it.

A template filled with CRM data can still go wrong (a company name with an em
dash, a value that left a ``{placeholder}`` behind, a shared mailbox pasted into
the body). Every draft passes through here before it is saved; a draft with a
problem is reported and not written.
"""

from __future__ import annotations

import re
import unicodedata

from cadence.domain.cadence import EMAIL, GENERIC_PREFIXES, LINKEDIN

LINKEDIN_LIMIT = 600
BOUNDARY_PHRASE = "from the outside, without access"
"""Every email says what the sender could and could not see. Honesty is a rule."""
OPT_OUT_PHRASE = "not hear from me"

EM_DASH = chr(0x2014)
EN_DASH = chr(0x2013)
_EN_DASH_AS_DASH = re.compile(rf"\s{EN_DASH}\s")
_PLACEHOLDER = re.compile(r"\{[^}]*\}")


def copy_problems(text: str, channel: str) -> list[str]:
    """Problems for the channel; an empty list means the text passes."""
    if channel not in (EMAIL, LINKEDIN):
        raise ValueError(f"Unknown channel: {channel!r}")
    text = unicodedata.normalize("NFC", text)
    problems: list[str] = []

    if EM_DASH in text:
        problems.append("Contains an em dash: use a period, comma or colon")
    if _EN_DASH_AS_DASH.search(text):
        problems.append("Contains an en dash used as a dash between words")

    leftovers = sorted(set(_PLACEHOLDER.findall(text)))
    if leftovers:
        problems.append("Unfilled placeholder: " + ", ".join(leftovers))

    prefixes = sorted(GENERIC_PREFIXES, key=len, reverse=True)
    generic = re.compile(r"\b(" + "|".join(map(re.escape, prefixes)) + r")@", re.IGNORECASE)
    found = sorted({m.group(1).lower() + "@" for m in generic.finditer(text)})
    if found:
        problems.append("Shared mailbox in the text: " + ", ".join(found))

    lower = text.lower()
    if channel == EMAIL:
        if BOUNDARY_PHRASE not in lower:
            problems.append(f'Missing the boundary phrase ("{BOUNDARY_PHRASE}")')
        if OPT_OUT_PHRASE not in lower:
            problems.append(f'Missing the opt-out ("{OPT_OUT_PHRASE}")')
    elif len(text) > LINKEDIN_LIMIT:
        problems.append(f"Longer than {LINKEDIN_LIMIT} characters ({len(text)})")
    return problems
