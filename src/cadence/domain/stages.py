"""One classification of pipeline stages, by allow-list.

Every decision about a stage goes through :func:`classify_stage`. A stage
outside the lists is ``UNKNOWN``: it never becomes a touch and never becomes
``Lost``; it shows up in the report. A stage renamed in the CRM therefore stops
the engine for that deal instead of quietly closing it.
"""

from __future__ import annotations

import re
import unicodedata
from enum import StrEnum

from cadence.domain.cadence import EMAIL, LINKEDIN, Touch

PRE_TOUCH_STAGES = ("Domain Verified", "Deal Qualified")
"""Waiting for D+0: drafts are only written when the D+0 gate passes."""

CADENCE_STAGES = (*PRE_TOUCH_STAGES, "Touch 1 sent", "LinkedIn sent", "Email 2 sent", "Email 3 sent")
REPLY_STAGES = ("Replied", "Meeting booked", "Proposal sent")
INBOX_STAGES = ("Opportunity",)
"""Funnel inbox: domain not verified yet. Ignored, not even listed."""
CLOSED_PREFIXES = ("lost", "won")

REPLIED = "Replied"


class StageKind(StrEnum):
    CADENCE = "cadence"
    REPLY = "reply"
    CLOSED = "closed"
    INBOX = "inbox"
    UNKNOWN = "unknown"


_OUTSIDE = re.compile(r"[^0-9a-z -]")
_SPACES = re.compile(r"\s+")


def normalize_stage(title: str | None) -> str:
    """No accents, lower case, letters, digits, space and hyphen, spaces collapsed."""
    if not title:
        return ""
    decomposed = unicodedata.normalize("NFKD", title)
    plain = "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()
    return _SPACES.sub(" ", _OUTSIDE.sub(" ", _SPACES.sub(" ", plain))).strip()


def _normalized(stages: tuple[str, ...]) -> frozenset[str]:
    return frozenset(normalize_stage(s) for s in stages)


_CADENCE = _normalized(CADENCE_STAGES)
_REPLY = _normalized(REPLY_STAGES)
_INBOX = _normalized(INBOX_STAGES)
_PRE_TOUCH = _normalized(PRE_TOUCH_STAGES)
_ORDER = tuple(normalize_stage(s) for s in CADENCE_STAGES)


def classify_stage(title: str | None) -> StageKind:
    normal = normalize_stage(title)
    if not normal:
        return StageKind.UNKNOWN
    if normal in _CADENCE:
        return StageKind.CADENCE
    if normal in _REPLY:
        return StageKind.REPLY
    if normal in _INBOX:
        return StageKind.INBOX
    if normal.startswith(CLOSED_PREFIXES):
        return StageKind.CLOSED
    return StageKind.UNKNOWN


def is_pre_touch(title: str | None) -> bool:
    return normalize_stage(title) in _PRE_TOUCH


_STAGE_AFTER_SEND: dict[tuple[str, Touch], str] = {
    (EMAIL, Touch.D0): "Touch 1 sent",
    (LINKEDIN, Touch.D0): "LinkedIn sent",
    (EMAIL, Touch.EMAIL_2): "Email 2 sent",
    (EMAIL, Touch.EMAIL_3): "Email 3 sent",
}


def stage_after_send(channel: str, touch: Touch, current: str) -> str | None:
    """Where the deal goes after sending, or ``None`` if it stays.

    Only moves forward inside the cadence. A deal in reply, closed, in the inbox
    or in an unknown stage never moves, and neither does a target at or behind
    the current stage. The LinkedIn close (D+8) has no stage of its own.
    """
    target = _STAGE_AFTER_SEND.get((channel, touch))
    now = normalize_stage(current)
    if target is None or now not in _ORDER:
        return None
    if _ORDER.index(normalize_stage(target)) <= _ORDER.index(now):
        return None
    return target


def stage_after_reply(current: str | None) -> str | None:
    """``Replied`` from inside the cadence; anywhere else the stage never goes back."""
    return REPLIED if classify_stage(current) is StageKind.CADENCE else None
