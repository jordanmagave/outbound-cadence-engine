import pytest

from cadence.domain.cadence import EMAIL, LINKEDIN, Touch
from cadence.domain.stages import (
    StageKind,
    classify_stage,
    is_pre_touch,
    normalize_stage,
    stage_after_reply,
    stage_after_send,
)


def test_normalization_ignores_case_accents_and_spacing() -> None:
    assert normalize_stage("  Réplied  ") == "replied"
    assert normalize_stage("Email   2 sent!") == "email 2 sent"


@pytest.mark.parametrize(
    ("title", "kind"),
    [
        ("Deal Qualified", StageKind.CADENCE),
        ("email 3 SENT", StageKind.CADENCE),
        ("Meeting booked", StageKind.REPLY),
        ("Opportunity", StageKind.INBOX),
        ("Lost", StageKind.CLOSED),
        ("Won - signed", StageKind.CLOSED),
        ("Renamed in the CRM", StageKind.UNKNOWN),
        ("", StageKind.UNKNOWN),
        (None, StageKind.UNKNOWN),
    ],
)
def test_classification(title: str | None, kind: StageKind) -> None:
    assert classify_stage(title) is kind


def test_pre_touch_stages() -> None:
    assert is_pre_touch("Domain Verified") is True
    assert is_pre_touch("Touch 1 sent") is False


@pytest.mark.parametrize(
    ("channel", "touch", "current", "expected"),
    [
        (EMAIL, Touch.D0, "Deal Qualified", "Touch 1 sent"),
        (LINKEDIN, Touch.D0, "Touch 1 sent", "LinkedIn sent"),
        (EMAIL, Touch.EMAIL_2, "LinkedIn sent", "Email 2 sent"),
        (EMAIL, Touch.EMAIL_3, "Email 2 sent", "Email 3 sent"),
    ],
)
def test_stage_moves_forward_after_a_send(channel: str, touch: Touch, current: str, expected: str) -> None:
    assert stage_after_send(channel, touch, current) == expected


@pytest.mark.parametrize(
    ("channel", "touch", "current"),
    [
        (LINKEDIN, Touch.D0, "Email 2 sent"),  # target behind the current stage
        (EMAIL, Touch.EMAIL_2, "Email 2 sent"),  # same stage
        (EMAIL, Touch.EMAIL_2, "Replied"),  # out of the cadence
        (EMAIL, Touch.EMAIL_2, "Something new"),  # unknown
        (LINKEDIN, Touch.CLOSE, "Email 3 sent"),  # the close has no stage
    ],
)
def test_stage_never_moves_backwards_or_sideways(channel: str, touch: Touch, current: str) -> None:
    assert stage_after_send(channel, touch, current) is None


def test_a_reply_moves_a_cadence_deal_to_replied() -> None:
    assert stage_after_reply("Email 2 sent") == "Replied"


@pytest.mark.parametrize("current", ["Meeting booked", "Lost", "Opportunity", "Unknown", None])
def test_a_reply_never_moves_a_deal_back(current: str | None) -> None:
    assert stage_after_reply(current) is None
