from __future__ import annotations

import dataclasses
from datetime import date

from cadence.domain.notes import Finding
from cadence.planning import Deal

FINDING = Finding(
    note_id="n1",
    code="FORM_NO_SOURCE",
    day=date(2026, 11, 10),
    evidence="the form on /contact has no hidden source field",
    approach="Your contact form does not keep where a visit came from.",
)


def deal(**override: object) -> Deal:
    base = Deal(
        id="d1",
        company="Acme",
        stage="Deal Qualified",
        d0=None,
        review="Confirmed",
        email="maria@acme.test",
        linkedin_status="Connected",
        note_titles=(),
        person_id="p1",
        finding=FINDING,
    )
    return dataclasses.replace(base, **override)  # type: ignore[arg-type]
