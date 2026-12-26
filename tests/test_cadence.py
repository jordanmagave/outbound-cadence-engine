from datetime import date

import pytest

from cadence.domain.cadence import Touch, d0_blocks, due_touch, is_named_address, scheduled_date

D0 = date(2026, 11, 2)  # a Monday


def due(today: date, drafted: frozenset[Touch] = frozenset(), replied: bool = False) -> Touch | None:
    return due_touch(D0, today, replied, drafted)


@pytest.mark.parametrize(
    ("touch", "expected"),
    [
        (Touch.D0, date(2026, 11, 2)),
        (Touch.EMAIL_2, date(2026, 11, 5)),
        (Touch.EMAIL_3, date(2026, 11, 9)),
        (Touch.CLOSE, date(2026, 11, 10)),
        (Touch.LOST, date(2026, 11, 15)),
    ],
)
def test_scheduled_dates(touch: Touch, expected: date) -> None:
    assert scheduled_date(D0, touch) == expected


def test_nothing_is_due_before_d_plus_3() -> None:
    assert due(date(2026, 11, 4)) is None


def test_email_2_is_due_on_d_plus_3() -> None:
    assert due(date(2026, 11, 5)) is Touch.EMAIL_2


def test_a_touch_that_fell_on_a_weekend_is_still_due_later() -> None:
    assert due(date(2026, 11, 7)) is Touch.EMAIL_2


def test_after_email_2_email_3_is_due_on_d_plus_7() -> None:
    assert due(date(2026, 11, 9), frozenset({Touch.EMAIL_2})) is Touch.EMAIL_3


def test_one_touch_per_call_never_a_burst() -> None:
    """At D+7 with nothing drafted, only Email 2 comes out."""
    assert due(date(2026, 11, 9)) is Touch.EMAIL_2


def test_a_late_deal_closes_on_linkedin_instead_of_two_emails() -> None:
    assert due(date(2026, 11, 10)) is Touch.CLOSE


def test_once_the_close_is_drafted_nothing_else_is_due() -> None:
    assert due(date(2026, 11, 11), frozenset({Touch.CLOSE})) is None


def test_on_time_deal_never_gets_the_close() -> None:
    assert due(date(2026, 11, 10), frozenset({Touch.EMAIL_2, Touch.EMAIL_3})) is None


def test_from_d_plus_13_the_deal_is_lost_on_every_call() -> None:
    assert due(date(2026, 11, 15)) is Touch.LOST
    assert due(date(2026, 12, 1), frozenset({Touch.EMAIL_2, Touch.EMAIL_3})) is Touch.LOST


def test_a_reply_beats_everything() -> None:
    assert due(date(2026, 11, 20), replied=True) is None


def test_without_d0_nothing_is_due() -> None:
    assert due_touch(None, date(2026, 11, 20), False, frozenset()) is None


@pytest.mark.parametrize("email", ["maria@acme.test", "infodesk@acme.test", "Maria.Silva@acme.test"])
def test_named_addresses(email: str) -> None:
    assert is_named_address(email) is True


@pytest.mark.parametrize(
    "email", ["info@acme.test", "CONTACT@acme.test", " sales @acme.test", "no-at-sign", "@acme.test"]
)
def test_shared_or_invalid_addresses(email: str) -> None:
    assert is_named_address(email) is False


def codes(review: str | None, email: str | None, status: str | None, has_finding: bool = True) -> list[str]:
    return [b.code for b in d0_blocks(review, email, status, has_finding=has_finding)]


def test_everything_in_place_means_go() -> None:
    assert codes("Confirmed", "maria@acme.test", "Connected") == []


def test_review_value_is_case_and_space_insensitive() -> None:
    assert codes("  confirmed ", "maria@acme.test", "Connected") == []


@pytest.mark.parametrize("review", [None, "", "Pending", "maybe"])
def test_anything_but_a_confirmation_is_pending(review: str | None) -> None:
    assert codes(review, "maria@acme.test", "Connected") == ["pending_review"]


def test_a_rejected_finding_blocks() -> None:
    assert codes("Rejected", "maria@acme.test", "Connected") == ["rejected"]


def test_without_a_finding_the_review_does_not_matter() -> None:
    assert codes("Confirmed", "maria@acme.test", "Connected", has_finding=False) == ["no_finding"]


def test_missing_and_shared_email() -> None:
    assert codes("Confirmed", None, "Connected") == ["no_email"]
    assert codes("Confirmed", "  ", "Connected") == ["no_email"]
    assert codes("Confirmed", "info@acme.test", "Connected") == ["generic_address"]


@pytest.mark.parametrize("status", [None, "Pending", "Not connected"])
def test_only_connected_clears_linkedin(status: str | None) -> None:
    assert codes("Confirmed", "maria@acme.test", status) == ["linkedin"]


def test_all_blocks_are_reported_together() -> None:
    assert codes(None, None, None, has_finding=False) == ["no_finding", "no_email", "linkedin"]
