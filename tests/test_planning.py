from datetime import date

import pytest

from cadence.domain.cadence import EMAIL, LINKEDIN, Touch
from cadence.domain.notes import draft_title
from cadence.planning import plan_day
from tests.factories import deal

TODAY = date(2026, 11, 16)
D0 = date(2026, 11, 2)


def test_a_ready_pre_touch_deal_gets_its_first_touch_on_both_channels() -> None:
    plan = plan_day([deal()], TODAY)

    [first] = plan.first_touch
    assert first.touch is Touch.D0
    assert first.due == TODAY
    assert first.channels == (EMAIL, LINKEDIN)


def test_a_blocked_pre_touch_deal_is_missing_with_every_reason() -> None:
    plan = plan_day([deal(review="Pending", email="info@acme.test")], TODAY)

    assert plan.first_touch == []
    assert [m.code for m in plan.missing] == ["pending_review", "generic_address"]


def test_without_a_person_only_that_reason_is_reported() -> None:
    plan = plan_day([deal(person_id=None, review=None)], TODAY)

    assert [m.code for m in plan.missing] == ["no_person"]


@pytest.mark.parametrize("stage", ["Lost", "Won", "Replied", "Meeting booked", "Opportunity"])
def test_closed_replied_and_inbox_deals_are_skipped_silently(stage: str) -> None:
    plan = plan_day([deal(stage=stage, d0=D0)], TODAY)

    assert (plan.first_touch, plan.follow_ups, plan.missing, plan.lost) == ([], [], [], [])


def test_an_unknown_stage_is_missing_and_never_lost() -> None:
    plan = plan_day([deal(stage="Renamed", d0=date(2026, 1, 1))], TODAY)

    assert plan.lost == []
    assert [m.code for m in plan.missing] == ["unknown_stage"]


def test_a_cadence_stage_without_d0_is_missing() -> None:
    plan = plan_day([deal(stage="Touch 1 sent", d0=None)], TODAY)

    assert [m.code for m in plan.missing] == ["no_d0"]


def test_a_follow_up_is_due_by_email() -> None:
    plan = plan_day([deal(stage="Touch 1 sent", d0=date(2026, 11, 13))], TODAY)

    [follow_up] = plan.follow_ups
    assert follow_up.touch is Touch.EMAIL_2
    assert follow_up.due == date(2026, 11, 16)
    assert follow_up.channels == (EMAIL,)


def test_drafted_follow_ups_are_read_from_note_titles() -> None:
    d0 = date(2026, 11, 9)
    titles = (draft_title(EMAIL, Touch.EMAIL_2, date(2026, 11, 12)),)

    plan = plan_day([deal(stage="Email 2 sent", d0=d0, note_titles=titles)], TODAY)

    [follow_up] = plan.follow_ups
    assert follow_up.touch is Touch.EMAIL_3


def test_the_late_close_needs_a_linkedin_connection() -> None:
    d0 = date(2026, 11, 7)  # D+9 today, nothing drafted
    connected = plan_day([deal(stage="Touch 1 sent", d0=d0)], TODAY)
    pending = plan_day([deal(stage="Touch 1 sent", d0=d0, linkedin_status="Pending")], TODAY)

    assert connected.follow_ups[0].touch is Touch.CLOSE
    assert connected.follow_ups[0].channels == (LINKEDIN,)
    assert [m.code for m in pending.missing] == ["linkedin_close"]


def test_past_d_plus_13_the_deal_is_lost() -> None:
    plan = plan_day([deal(stage="Email 3 sent", d0=D0)], TODAY)

    assert plan.lost == ["d1"]
