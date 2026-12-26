from datetime import date

from cadence.domain.cadence import EMAIL, LINKEDIN, Touch
from cadence.domain.notes import draft_title
from cadence.drafting import fill, load_templates, run_day
from cadence.fakes import InMemoryCRM
from cadence.planning import LOST_REASON
from tests.factories import deal

TODAY = date(2026, 11, 16)
NAMES = {"p1": "Maria"}


def test_fill_replaces_every_variable() -> None:
    assert fill("Hi {person} at {company}", {"person": "Maria", "company": "Acme"}) == (
        "Hi Maria at Acme",
        [],
    )


def test_fill_refuses_a_variable_without_data() -> None:
    assert fill("Hi {person}", {"person": ""}) == (None, ["no data for {person}"])


def test_fill_refuses_braces_that_came_inside_a_value() -> None:
    text, reasons = fill("Hi {company}", {"company": "Acme {test}"})

    assert text is None
    assert reasons == ["unfilled placeholder: {test}"]


def test_every_shipped_template_passes_the_copy_gate_once_filled() -> None:
    crm = InMemoryCRM([deal()], NAMES)

    report = run_day(crm, TODAY, apply=False)

    assert report.blocked == []
    assert {i["channel"] for i in report.would_create} == {EMAIL, LINKEDIN}
    assert set(load_templates()) == {
        "email-1.md",
        "linkedin.md",
        "email-2.md",
        "email-3.md",
        "linkedin-close.md",
    }


def test_apply_writes_the_first_touch_drafts_as_notes() -> None:
    crm = InMemoryCRM([deal()], NAMES)

    report = run_day(crm, TODAY, apply=True)

    titles = [title for title, _ in crm.notes["d1"]]
    assert titles == [draft_title(EMAIL, Touch.D0, TODAY), draft_title(LINKEDIN, Touch.D0, TODAY)]
    email_body = crm.notes["d1"][0][1]
    assert email_body.startswith("Subject: A note on how Acme measures its website")
    assert "Hi Maria," in email_body
    assert "Your contact form does not keep where a visit came from." in email_body
    assert len(report.created) == 2
    assert report.exit_code == 0


def test_dry_run_writes_nothing_and_shows_the_body() -> None:
    crm = InMemoryCRM([deal()], NAMES)

    report = run_day(crm, TODAY, apply=False)

    assert crm.notes == {}
    assert report.mode == "DRY_RUN"
    assert "Hi Maria," in report.would_create[0]["body"]


def test_running_twice_never_duplicates_a_draft() -> None:
    crm = InMemoryCRM([deal()], NAMES)
    run_day(crm, TODAY, apply=True)

    second = run_day(crm, TODAY, apply=True)

    assert second.created == []
    assert len(second.already_drafted) == 2
    assert len(crm.notes["d1"]) == 2


def test_a_d0_draft_from_another_day_still_counts() -> None:
    old = draft_title(EMAIL, Touch.D0, date(2026, 11, 10))
    crm = InMemoryCRM([deal(note_titles=(old,))], NAMES)

    report = run_day(crm, TODAY, apply=True)

    assert [i["title"] for i in report.already_drafted] == [old]
    assert [i["channel"] for i in report.created] == [LINKEDIN]


def test_a_person_without_a_first_name_blocks_the_draft() -> None:
    crm = InMemoryCRM([deal()], {})

    report = run_day(crm, TODAY, apply=True)

    assert crm.notes == {}
    assert report.blocked[0]["reasons"] == ["the person has no first name"]


def test_a_company_name_with_an_em_dash_is_blocked_by_the_gate() -> None:
    crm = InMemoryCRM([deal(company="Acme \u2014 Downtown")], NAMES)

    report = run_day(crm, TODAY, apply=True)

    assert crm.notes == {}
    assert any("em dash" in reason for item in report.blocked for reason in item["reasons"])  # type: ignore[attr-defined]


def test_a_follow_up_is_drafted_with_its_scheduled_date_in_the_title() -> None:
    crm = InMemoryCRM([deal(stage="Touch 1 sent", d0=date(2026, 11, 12))], NAMES)

    run_day(crm, TODAY, apply=True)

    assert [title for title, _ in crm.notes["d1"]] == ["Draft · Email 2 · D+3 · 2026-11-15"]


def test_lost_deals_are_closed_with_the_reason() -> None:
    crm = InMemoryCRM([deal(stage="Email 3 sent", d0=date(2026, 11, 2))], NAMES)

    report = run_day(crm, TODAY, apply=True)

    assert report.lost == ["d1"]
    assert crm.lost == {"d1": LOST_REASON}


def test_the_lost_cap_protects_the_pipeline_from_a_bad_date() -> None:
    deals = [deal(id=f"d{i}", stage="Email 3 sent", d0=date(2026, 1, 1)) for i in range(5)]
    crm = InMemoryCRM(deals, NAMES)

    report = run_day(crm, TODAY, apply=True, max_lost=2)

    assert report.lost == ["d0", "d1"]
    assert report.lost_over_cap == ["d2", "d3", "d4"]
    assert report.exit_code == 3


def test_dry_run_never_closes_a_deal() -> None:
    crm = InMemoryCRM([deal(stage="Email 3 sent", d0=date(2026, 11, 2))], NAMES)

    report = run_day(crm, TODAY, apply=False)

    assert report.would_lose == ["d1"]
    assert crm.lost == {}


def test_a_write_failure_is_reported_per_deal_and_sets_the_exit_code() -> None:
    crm = InMemoryCRM([deal(), deal(id="d2")], NAMES)
    crm.fail_writes_for = {"d1"}

    report = run_day(crm, TODAY, apply=True)

    assert {f["deal_id"] for f in report.failed} == {"d1"}
    assert {i["deal_id"] for i in report.created} == {"d2"}
    assert report.exit_code == 2
