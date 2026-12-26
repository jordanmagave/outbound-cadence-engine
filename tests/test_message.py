import pytest

from cadence.domain.cadence import EMAIL, LINKEDIN
from cadence.domain.message import split_draft


def test_email_splits_subject_and_body() -> None:
    message = split_draft(EMAIL, "Subject: Hello\r\n\r\nBody line\r\n")

    assert message.subject == "Hello"
    assert message.body == "Body line"


def test_linkedin_is_body_only() -> None:
    assert split_draft(LINKEDIN, "  Hi there  ").subject is None


@pytest.mark.parametrize("text", ["No subject\n\nBody", "Subject:   \n\nBody", "Subject: Hi\n\n   "])
def test_malformed_email_drafts_raise_without_echoing_the_text(text: str) -> None:
    with pytest.raises(ValueError) as error:
        split_draft(EMAIL, text)

    assert "Body" not in str(error.value)


def test_unknown_channel_raises() -> None:
    with pytest.raises(ValueError):
        split_draft("Fax", "x")
