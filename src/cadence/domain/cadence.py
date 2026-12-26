"""The cadence: D+0, D+3, D+7, the LinkedIn close at D+8 and the cut-off at D+13.

Every rule here is a pure function. ``today`` is always passed in, which is what
makes a scheduling engine testable to the day.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from enum import StrEnum
from typing import Literal

EMAIL = "Email"
LINKEDIN = "LinkedIn"
CHANNELS = (EMAIL, LINKEDIN)

CONNECTED = "Connected"
CONNECTION_PENDING = "Pending"

REVIEW_CONFIRMED = "Confirmed"
REVIEW_REJECTED = "Rejected"

GENERIC_PREFIXES: frozenset[str] = frozenset(
    {
        "admin",
        "admissions",
        "contact",
        "hello",
        "info",
        "marketing",
        "office",
        "sales",
        "support",
        "team",
    }
)
"""Shared mailboxes. The cadence only writes to a named person."""

MissingCode = Literal[
    "no_finding",
    "pending_review",
    "rejected",
    "no_email",
    "no_person",
    "linkedin",
    "no_d0",
    "unknown_stage",
    "generic_address",
    "linkedin_close",
]
"""Machine code for every reason a deal cannot move today."""


class Touch(StrEnum):
    D0 = "D+0"
    EMAIL_2 = "D+3"
    EMAIL_3 = "D+7"
    CLOSE = "D+8"
    LOST = "D+13"


_DAYS_AFTER_D0: dict[Touch, int] = {
    Touch.D0: 0,
    Touch.EMAIL_2: 3,
    Touch.EMAIL_3: 7,
    Touch.CLOSE: 8,
    Touch.LOST: 13,
}
_EMAIL_FOLLOW_UPS = (Touch.EMAIL_2, Touch.EMAIL_3)


def scheduled_date(d0: date, touch: Touch) -> date:
    return d0 + timedelta(days=_DAYS_AFTER_D0[touch])


def due_touch(d0: date | None, today: date, replied: bool, drafted: frozenset[Touch]) -> Touch | None:
    """The single touch due today, or ``None``.

    * A reply beats everything; no ``d0`` means nothing is due.
    * From D+13 on the deal is ``LOST``, every call: idempotency is the caller's.
    * A deal running late (eight days or more and Email 3 never drafted) closes
      the loop on LinkedIn instead of firing Email 2 and Email 3 back to back.
      Email 3 always lands on a weekday, so eight days only pass through a real
      delay, never through a weekend.
    * Otherwise the first follow-up not yet drafted and already due. ``<=`` so
      a touch that fell on a weekend is still due on Monday. One per call,
      never a burst. ``D0`` is never returned: it is gated separately.
    """
    if replied or d0 is None:
        return None
    if today >= scheduled_date(d0, Touch.LOST):
        return Touch.LOST
    if today >= scheduled_date(d0, Touch.CLOSE) and Touch.EMAIL_3 not in drafted:
        return None if Touch.CLOSE in drafted else Touch.CLOSE
    for touch in _EMAIL_FOLLOW_UPS:
        if touch not in drafted and scheduled_date(d0, touch) <= today:
            return touch
    return None


def is_named_address(email: str, generic: frozenset[str] = GENERIC_PREFIXES) -> bool:
    """True when the local part is not a shared mailbox.

    The list is closed and the comparison exact: ``infodesk@`` passes. The last
    reading is a person's.
    """
    if "@" not in email:
        return False
    local = email.rsplit("@", 1)[0].strip().lower()
    return bool(local) and local not in generic


@dataclass(frozen=True)
class Block:
    code: MissingCode
    reason: str


def _finding_block(review: str | None, has_finding: bool) -> Block | None:
    if not has_finding:
        return Block("no_finding", "no published finding")
    decision = (review or "").strip().casefold()
    if decision == REVIEW_CONFIRMED.casefold():
        return None
    if decision == REVIEW_REJECTED.casefold():
        return Block("rejected", "finding rejected by the reviewer")
    return Block("pending_review", "finding waiting for human review")


def d0_blocks(
    review: str | None, email: str | None, linkedin_status: str | None, *, has_finding: bool
) -> list[Block]:
    """Everything that stops the first touch; an empty list means go.

    The first touch cites a concrete finding about the prospect, so it only goes
    out after a person confirmed that finding. Empty, ``Pending`` or any unknown
    review value blocks. Only ``Connected`` clears LinkedIn.
    """
    blocks: list[Block] = []
    if (finding := _finding_block(review, has_finding)) is not None:
        blocks.append(finding)
    if email is None or not email.strip():
        blocks.append(Block("no_email", "contact has no email"))
    elif not is_named_address(email):
        blocks.append(Block("generic_address", "shared mailbox, not a named person"))
    if linkedin_status != CONNECTED:
        current = linkedin_status or "empty"
        blocks.append(Block("linkedin", f"LinkedIn connection is not '{CONNECTED}' (now: {current})"))
    return blocks
