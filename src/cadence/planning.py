"""Who is due today: the pure core of the daily run.

Given every deal and a date, sort each deal into exactly one bucket: first
touch today, a follow-up due, lost, or *missing* (something a person has to
fix before the engine can act). Closed deals, replies and the funnel inbox are
skipped. An unknown stage is always *missing*, never lost.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from cadence.domain.cadence import (
    CHANNELS,
    CONNECTED,
    EMAIL,
    LINKEDIN,
    MissingCode,
    Touch,
    d0_blocks,
    due_touch,
    scheduled_date,
)
from cadence.domain.notes import Finding, draft_title
from cadence.domain.stages import StageKind, classify_stage, is_pre_touch

LOST_REASON = "No reply after 13 days"


@dataclass(frozen=True)
class Deal:
    id: str
    company: str
    stage: str
    d0: date | None
    review: str | None
    email: str | None
    linkedin_status: str | None
    note_titles: tuple[str, ...]
    person_id: str | None = None
    finding: Finding | None = None


@dataclass(frozen=True)
class Due:
    deal_id: str
    company: str
    touch: Touch
    due: date
    channels: tuple[str, ...]


@dataclass(frozen=True)
class Missing:
    deal_id: str
    company: str
    reason: str
    code: MissingCode


@dataclass(frozen=True)
class DayPlan:
    first_touch: list[Due]
    follow_ups: list[Due]
    lost: list[str]
    missing: list[Missing]


def _d0_missing(deal: Deal) -> list[Missing]:
    if deal.person_id is None:
        return [Missing(deal.id, deal.company, "no person linked to the deal", "no_person")]
    blocks = d0_blocks(deal.review, deal.email, deal.linkedin_status, has_finding=deal.finding is not None)
    return [Missing(deal.id, deal.company, b.reason, b.code) for b in blocks]


def _drafted(deal: Deal, d0: date) -> frozenset[Touch]:
    titles = set(deal.note_titles)
    done = {
        touch
        for touch in (Touch.EMAIL_2, Touch.EMAIL_3)
        if draft_title(EMAIL, touch, scheduled_date(d0, touch)) in titles
    }
    if draft_title(LINKEDIN, Touch.CLOSE, scheduled_date(d0, Touch.CLOSE)) in titles:
        done.add(Touch.CLOSE)
    return frozenset(done)


def plan_day(deals: list[Deal], today: date) -> DayPlan:
    plan = DayPlan(first_touch=[], follow_ups=[], lost=[], missing=[])
    for deal in deals:
        kind = classify_stage(deal.stage)
        if kind in (StageKind.CLOSED, StageKind.REPLY, StageKind.INBOX):
            continue
        if kind is StageKind.UNKNOWN:
            plan.missing.append(
                Missing(deal.id, deal.company, f"unknown stage: '{deal.stage}'", "unknown_stage")
            )
            continue
        if deal.d0 is None:
            if not is_pre_touch(deal.stage):
                plan.missing.append(Missing(deal.id, deal.company, "no D+0 date", "no_d0"))
            elif missing := _d0_missing(deal):
                plan.missing.extend(missing)
            else:
                plan.first_touch.append(Due(deal.id, deal.company, Touch.D0, today, CHANNELS))
            continue

        touch = due_touch(deal.d0, today, False, _drafted(deal, deal.d0))
        if touch is Touch.LOST:
            plan.lost.append(deal.id)
        elif touch is Touch.CLOSE:
            if deal.linkedin_status == CONNECTED:
                plan.follow_ups.append(
                    Due(deal.id, deal.company, touch, scheduled_date(deal.d0, touch), (LINKEDIN,))
                )
            else:
                plan.missing.append(
                    Missing(deal.id, deal.company, f"LinkedIn close without '{CONNECTED}'", "linkedin_close")
                )
        elif touch is not None:
            plan.follow_ups.append(
                Due(deal.id, deal.company, touch, scheduled_date(deal.d0, touch), (EMAIL,))
            )
    return plan
