"""Deal notes as the engine's memory.

The engine keeps no database of its own. Every fact it needs to stay idempotent
is a note title on the deal in the CRM:

* ``Draft · Email 2 · D+3 · 2026-10-30``: a draft exists for that touch;
* ``Sending · ...`` before a send and ``Sent · ...`` after it: a two-phase
  reservation, so a crash between the two never produces a second send;
* ``Finding · <CODE> · <YYYY-MM-DD>``: the observation the first touch cites,
  written by a separate audit tool in a strict three-line format.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from cadence.domain.cadence import EMAIL, LINKEDIN, Touch

SEP = " · "
FINDING_PREFIX = f"Finding{SEP}"
SENDING_PREFIX = f"Sending{SEP}"
SENT_PREFIX = f"Sent{SEP}"
_FINDING_LABELS = ("Finding: ", "Evidence: ", "Approach: ")
_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_EMAIL_NUMBER = {Touch.D0: 1, Touch.EMAIL_2: 2, Touch.EMAIL_3: 3}


def touch_name(channel: str, touch: Touch) -> str:
    """``Email 1/2/3``, ``LinkedIn`` or ``LinkedIn Close``. Invalid pairs raise."""
    if touch is Touch.LOST:
        raise ValueError("D+13 has no message: it only closes the deal as lost")
    if channel == EMAIL:
        if touch is Touch.CLOSE:
            raise ValueError("The close only exists on LinkedIn")
        return f"Email {_EMAIL_NUMBER[touch]}"
    if channel == LINKEDIN:
        if touch not in (Touch.D0, Touch.CLOSE):
            raise ValueError("LinkedIn only has D+0 and the close")
        return "LinkedIn" if touch is Touch.D0 else "LinkedIn Close"
    raise ValueError(f"Unknown channel: {channel!r}")


def _suffix(channel: str, touch: Touch) -> str:
    return f"{touch_name(channel, touch)}{SEP}{touch.value}{SEP}"


def draft_title(channel: str, touch: Touch, due: date) -> str:
    return f"Draft{SEP}{_suffix(channel, touch)}{due.isoformat()}"


def sending_title(channel: str, touch: Touch, day: date) -> str:
    return f"{SENDING_PREFIX}{_suffix(channel, touch)}{day.isoformat()}"


def sent_title(channel: str, touch: Touch, day: date) -> str:
    return f"{SENT_PREFIX}{_suffix(channel, touch)}{day.isoformat()}"


class SendState(StrEnum):
    """A touch is only ever sent from ``FREE``."""

    FREE = "free"
    RESERVED = "reserved"
    SENT = "sent"


def send_state(titles: Iterable[str], channel: str, touch: Touch) -> SendState:
    """``SENT`` beats ``RESERVED`` beats ``FREE``; the date in the title is ignored.

    A ``RESERVED`` touch is one whose send may or may not have happened (the
    process died in between). It is left for a person, never retried blindly.
    """
    suffix = _suffix(channel, touch)
    state = SendState.FREE
    for title in titles:
        if title.startswith(SENT_PREFIX + suffix):
            return SendState.SENT
        if title.startswith(SENDING_PREFIX + suffix):
            state = SendState.RESERVED
    return state


@dataclass(frozen=True)
class Note:
    id: str
    title: str
    body: str


@dataclass(frozen=True)
class Finding:
    note_id: str
    code: str
    day: date
    evidence: str
    approach: str


def finding_title(code: str, day: date) -> str:
    return f"{FINDING_PREFIX}{code}{SEP}{day.isoformat()}"


def _date_from(title: str, code: str) -> date | None:
    prefix = f"{FINDING_PREFIX}{code}{SEP}"
    if not title.startswith(prefix):
        return None
    rest = title[len(prefix) :].strip()
    if not _ISO_DATE.match(rest):
        return None
    try:
        return date.fromisoformat(rest)
    except ValueError:
        return None


def _parse_body(body: str, code: str) -> tuple[str, str] | None:
    lines = [line.strip() for line in body.strip().splitlines()]
    if len(lines) != len(_FINDING_LABELS):
        return None
    values: list[str] = []
    for line, label in zip(lines, _FINDING_LABELS, strict=True):
        if not line.startswith(label):
            return None
        values.append(line[len(label) :].strip())
    if values[0] != code or not values[1] or not values[2]:
        return None
    return values[1], values[2]


def current_finding(notes: Iterable[Note], cited_code: str | None) -> Finding | None:
    """The most recent ``Finding · <cited_code> · <date>`` note, or ``None``.

    If the most recent one is malformed there is no finding: the engine does not
    fall back to an older one. When in doubt, no outreach. Ties on the date go
    to the later note in the list.
    """
    code = (cited_code or "").strip()
    if not code:
        return None
    candidates = [
        (day, index, note)
        for index, note in enumerate(notes)
        if (day := _date_from(note.title, code)) is not None
    ]
    if not candidates:
        return None
    day, _, note = max(candidates, key=lambda c: (c[0], c[1]))
    parsed = _parse_body(note.body, code)
    if parsed is None:
        return None
    return Finding(note.id, code, day, parsed[0], parsed[1])
