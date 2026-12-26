"""One day of the cadence over four synthetic deals, in dry-run mode.

uv run python -m cadence.demo
"""

from __future__ import annotations

import json
from datetime import date

from cadence.domain.notes import Finding
from cadence.drafting import run_day
from cadence.fakes import InMemoryCRM
from cadence.planning import Deal

TODAY = date(2026, 11, 16)

_FINDING = Finding(
    note_id="n1",
    code="FORM_NO_SOURCE",
    day=date(2026, 11, 12),
    evidence="the enrollment form on /admissions has no hidden source field",
    approach="Your enrollment form does not keep where a visit came from, so paid leads arrive as direct.",
)


def _deal(deal_id: str, company: str, stage: str, d0: date | None, review: str, *, finding: bool) -> Deal:
    return Deal(
        id=deal_id,
        company=company,
        stage=stage,
        d0=d0,
        review=review,
        email="maria@example.test",
        linkedin_status="Connected",
        note_titles=(),
        person_id="p1",
        finding=_FINDING if finding else None,
    )


def demo_deals() -> list[Deal]:
    return [
        _deal("d1", "Acme School", "Deal Qualified", None, "Confirmed", finding=True),
        _deal("d2", "Beta Clinic", "Deal Qualified", None, "Pending", finding=True),
        _deal("d3", "Gamma Law", "Touch 1 sent", date(2026, 11, 13), "Confirmed", finding=False),
        _deal("d4", "Delta Dental", "Email 3 sent", date(2026, 11, 2), "Confirmed", finding=False),
    ]


def main() -> None:
    report = run_day(InMemoryCRM(demo_deals(), {"p1": "Maria"}), TODAY, apply=False)
    summary = {
        "mode": report.mode,
        "would_create": [f"{i['company']}: {i['title']}" for i in report.would_create],
        "missing": [f"{m.company}: {m.reason}" for m in report.missing],
        "would_lose": report.would_lose,
    }
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    print("\n--- first draft ---\n" + report.would_create[0]["body"])


if __name__ == "__main__":
    main()
