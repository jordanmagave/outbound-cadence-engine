from datetime import date

import pytest

from cadence.domain.cadence import EMAIL, LINKEDIN, Touch
from cadence.domain.notes import (
    Note,
    SendState,
    current_finding,
    draft_title,
    finding_title,
    send_state,
    sending_title,
    sent_title,
    touch_name,
)

DAY = date(2026, 11, 12)


@pytest.mark.parametrize(
    ("channel", "touch", "name"),
    [
        (EMAIL, Touch.D0, "Email 1"),
        (EMAIL, Touch.EMAIL_2, "Email 2"),
        (EMAIL, Touch.EMAIL_3, "Email 3"),
        (LINKEDIN, Touch.D0, "LinkedIn"),
        (LINKEDIN, Touch.CLOSE, "LinkedIn Close"),
    ],
)
def test_touch_names(channel: str, touch: Touch, name: str) -> None:
    assert touch_name(channel, touch) == name


@pytest.mark.parametrize(
    ("channel", "touch"),
    [(EMAIL, Touch.LOST), (EMAIL, Touch.CLOSE), (LINKEDIN, Touch.EMAIL_2), ("Fax", Touch.D0)],
)
def test_invalid_pairs_raise(channel: str, touch: Touch) -> None:
    with pytest.raises(ValueError):
        touch_name(channel, touch)


def test_titles() -> None:
    assert draft_title(EMAIL, Touch.EMAIL_2, DAY) == "Draft · Email 2 · D+3 · 2026-11-12"
    assert sending_title(LINKEDIN, Touch.D0, DAY) == "Sending · LinkedIn · D+0 · 2026-11-12"
    assert sent_title(EMAIL, Touch.D0, DAY) == "Sent · Email 1 · D+0 · 2026-11-12"


def test_send_state_is_free_without_notes() -> None:
    assert send_state([], EMAIL, Touch.D0) is SendState.FREE


def test_a_reservation_without_confirmation_is_reserved() -> None:
    assert send_state([sending_title(EMAIL, Touch.D0, DAY)], EMAIL, Touch.D0) is SendState.RESERVED


def test_sent_beats_reserved_whatever_the_order_or_date() -> None:
    titles = [sent_title(EMAIL, Touch.D0, date(2026, 11, 13)), sending_title(EMAIL, Touch.D0, DAY)]

    assert send_state(titles, EMAIL, Touch.D0) is SendState.SENT


def test_send_state_is_per_channel_and_touch() -> None:
    titles = [sent_title(EMAIL, Touch.D0, DAY)]

    assert send_state(titles, LINKEDIN, Touch.D0) is SendState.FREE
    assert send_state(titles, EMAIL, Touch.EMAIL_2) is SendState.FREE


CODE = "FORM_NO_SOURCE"
GOOD_BODY = (
    f"Finding: {CODE}\nEvidence: no hidden source field on /admissions\nApproach: Your form loses the source."
)


def finding_note(note_id: str, day: date, body: str = GOOD_BODY) -> Note:
    return Note(note_id, finding_title(CODE, day), body)


def test_reads_the_finding() -> None:
    finding = current_finding([finding_note("n1", DAY)], CODE)

    assert finding is not None
    assert finding.note_id == "n1"
    assert finding.evidence == "no hidden source field on /admissions"
    assert finding.approach == "Your form loses the source."


def test_the_most_recent_finding_wins() -> None:
    notes = [finding_note("new", date(2026, 11, 20)), finding_note("old", DAY)]

    finding = current_finding(notes, CODE)

    assert finding is not None
    assert finding.note_id == "new"


def test_a_malformed_latest_finding_never_falls_back_to_an_older_one() -> None:
    notes = [finding_note("old", DAY), finding_note("new", date(2026, 11, 20), body="Finding: free text")]

    assert current_finding(notes, CODE) is None


def test_ties_go_to_the_later_note() -> None:
    notes = [finding_note("first", DAY), finding_note("second", DAY)]

    finding = current_finding(notes, CODE)

    assert finding is not None
    assert finding.note_id == "second"


@pytest.mark.parametrize(
    "body",
    [
        "Finding: OTHER_CODE\nEvidence: x\nApproach: y",
        f"Finding: {CODE}\nEvidence: \nApproach: y",
        f"Finding: {CODE}\nEvidence: x",
        f"Finding: {CODE}\nEvidence: x\nApproach: y\nExtra: z",
    ],
)
def test_bodies_outside_the_format_are_no_finding(body: str) -> None:
    assert current_finding([finding_note("n1", DAY, body)], CODE) is None


@pytest.mark.parametrize(
    "title", ["Finding · FORM_NO_SOURCE · 2026-13-45", "Finding · FORM_NO_SOURCE · soon", "Note"]
)
def test_titles_outside_the_format_are_ignored(title: str) -> None:
    assert current_finding([Note("n1", title, GOOD_BODY)], CODE) is None


@pytest.mark.parametrize("cited", [None, "", "  "])
def test_without_a_cited_code_there_is_no_finding(cited: str | None) -> None:
    assert current_finding([finding_note("n1", DAY)], cited) is None
