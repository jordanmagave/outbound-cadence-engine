import pytest

from cadence.domain.cadence import EMAIL, LINKEDIN
from cadence.domain.copy_gate import LINKEDIN_LIMIT, copy_problems

GOOD_EMAIL = (
    "Subject: A note\n\nHi Maria,\n\nI looked from the outside, without access to your tools.\n\n"
    'If you would rather not hear from me again, reply "stop".'
)


def test_a_clean_email_passes() -> None:
    assert copy_problems(GOOD_EMAIL, EMAIL) == []


def test_an_em_dash_is_flagged() -> None:
    assert any("em dash" in p for p in copy_problems(GOOD_EMAIL + " \u2014 x", EMAIL))


def test_an_en_dash_between_words_is_flagged_but_not_in_a_range() -> None:
    assert any("en dash" in p for p in copy_problems(GOOD_EMAIL + " a \u2013 b", EMAIL))
    assert copy_problems(GOOD_EMAIL + " pages 3\u20135", EMAIL) == []


def test_a_leftover_placeholder_is_flagged() -> None:
    assert "Unfilled placeholder: {company}" in copy_problems(GOOD_EMAIL + " {company}", EMAIL)


def test_a_shared_mailbox_in_the_body_is_flagged() -> None:
    problems = copy_problems(GOOD_EMAIL + " Write to info@acme.test", EMAIL)

    assert "Shared mailbox in the text: info@" in problems


def test_an_email_needs_the_boundary_and_the_opt_out() -> None:
    problems = copy_problems("Subject: x\n\nHi.", EMAIL)

    assert any("boundary" in p for p in problems)
    assert any("opt-out" in p for p in problems)


def test_linkedin_has_a_length_limit_and_no_phrase_rules() -> None:
    assert copy_problems("Hi Maria. Short note.", LINKEDIN) == []
    assert any("Longer than" in p for p in copy_problems("x" * (LINKEDIN_LIMIT + 1), LINKEDIN))


def test_an_unknown_channel_raises() -> None:
    with pytest.raises(ValueError):
        copy_problems("x", "Fax")
