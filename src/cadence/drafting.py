"""The daily run: write the drafts that are due as notes, close what is lost.

This is the whole job, and it is code, not a model. An LLM-driven routine on a
schedule only calls :func:`run_day` and turns its JSON into a short report: it
never composes text, never writes a note and never moves a deal. Sending is a
separate process with its own credentials.

Order of operations, deliberately:

1. read everything first, so a read failure leaves nothing half written;
2. per draft: idempotency check by note title, fill the template, pass the
   copy gate, and only then write;
3. close lost deals, capped per run, so a bad date in the CRM cannot close
   the whole pipeline in one morning.

In dry-run mode nothing is written and the report says what *would* happen.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from importlib import resources

from cadence.domain.cadence import EMAIL, LINKEDIN, Touch
from cadence.domain.copy_gate import copy_problems
from cadence.domain.notes import draft_title
from cadence.planning import LOST_REASON, Deal, Due, Missing, plan_day
from cadence.ports import CRM, CRMError

TEMPLATES: dict[tuple[Touch, str], str] = {
    (Touch.D0, EMAIL): "email-1.md",
    (Touch.D0, LINKEDIN): "linkedin.md",
    (Touch.EMAIL_2, EMAIL): "email-2.md",
    (Touch.EMAIL_3, EMAIL): "email-3.md",
    (Touch.CLOSE, LINKEDIN): "linkedin-close.md",
}
DEFAULT_MAX_LOST = 20

_VARIABLE = re.compile(r"\{(\w+)\}")
_BRACES = re.compile(r"\{[^}]*\}")


def load_templates() -> dict[str, str]:
    folder = resources.files("cadence") / "templates"
    return {name: (folder / name).read_text(encoding="utf-8") for name in TEMPLATES.values()}


def fill(template: str, values: Mapping[str, str | None]) -> tuple[str | None, list[str]]:
    """Replace every ``{name}`` in one pass.

    Returns the text, or ``None`` with the reasons: a variable without data, or
    any ``{...}`` left over, including one that came inside a CRM value.
    """
    used = sorted(set(_VARIABLE.findall(template)))
    missing = [f"no data for {{{name}}}" for name in used if not values.get(name)]
    if missing:
        return None, missing
    text = _VARIABLE.sub(lambda m: values.get(m.group(1)) or m.group(0), template)
    leftovers = sorted(set(_BRACES.findall(text)))
    if leftovers:
        return None, [f"unfilled placeholder: {name}" for name in leftovers]
    return text, []


@dataclass(frozen=True)
class DraftRequest:
    deal: Deal
    touch: Touch
    channel: str
    title: str
    d0_prefix: str | None
    """For D+0 any existing draft of that channel counts, whatever its date."""


def requests_for(due: Due, deal: Deal, today: date) -> list[DraftRequest]:
    requests = []
    for channel in due.channels:
        if due.touch is Touch.D0:
            title = draft_title(channel, Touch.D0, today)
            requests.append(DraftRequest(deal, Touch.D0, channel, title, title.rsplit(" · ", 1)[0]))
        else:
            requests.append(
                DraftRequest(deal, due.touch, channel, draft_title(channel, due.touch, due.due), None)
            )
    return requests


def existing_draft(request: DraftRequest, titles: Sequence[str]) -> str | None:
    """The title of a note that already covers the request, or ``None``.

    Follow-ups match the exact title. D+0 matches any draft of the channel on
    any date, because the D+0 date is only set when a person actually sends.
    """
    if request.d0_prefix is None:
        return request.title if request.title in titles else None
    return next((t for t in titles if t.startswith(request.d0_prefix)), None)


def compose(
    request: DraftRequest, first_name: str | None, templates: Mapping[str, str]
) -> tuple[str | None, list[str]]:
    reasons = []
    if request.deal.person_id is None:
        reasons.append("no person linked to the deal")
    elif first_name is None:
        reasons.append("the person has no first name")
    if request.touch is Touch.D0 and request.deal.finding is None:
        reasons.append("no confirmed finding to cite")
    if reasons:
        return None, reasons
    finding = request.deal.finding
    values = {
        "company": request.deal.company or None,
        "person": first_name,
        "evidence": finding.evidence if finding else None,
        "approach": finding.approach if finding else None,
    }
    text, reasons = fill(templates[TEMPLATES[(request.touch, request.channel)]], values)
    if text is None:
        return None, reasons
    if problems := copy_problems(text, request.channel):
        return None, problems
    return text, []


@dataclass
class DayReport:
    mode: str
    today: date
    created: list[dict[str, str]] = field(default_factory=list)
    would_create: list[dict[str, str]] = field(default_factory=list)
    already_drafted: list[dict[str, str]] = field(default_factory=list)
    blocked: list[dict[str, object]] = field(default_factory=list)
    lost: list[str] = field(default_factory=list)
    would_lose: list[str] = field(default_factory=list)
    lost_over_cap: list[str] = field(default_factory=list)
    failed: list[dict[str, str]] = field(default_factory=list)
    missing: list[Missing] = field(default_factory=list)

    @property
    def exit_code(self) -> int:
        """0 ok, 2 a write failed, 3 the lost cap was hit (and nothing failed)."""
        if self.failed:
            return 2
        return 3 if self.lost_over_cap else 0


def _item(request: DraftRequest, title: str | None = None) -> dict[str, str]:
    return {
        "deal_id": request.deal.id,
        "company": request.deal.company,
        "touch": request.touch.value,
        "channel": request.channel,
        "title": title or request.title,
    }


def run_day(
    crm: CRM,
    today: date,
    *,
    apply: bool,
    templates: Mapping[str, str] | None = None,
    max_lost: int = DEFAULT_MAX_LOST,
) -> DayReport:
    """Plan and, unless dry-run, write. Raises :class:`CRMError` only on read."""
    deals = crm.list_deals()
    by_id = {d.id: d for d in deals}
    plan = plan_day(deals, today)
    requests = [
        r
        for due in (*plan.first_touch, *plan.follow_ups)
        for r in requests_for(due, by_id[due.deal_id], today)
    ]
    names = {d.id: crm.first_name(d.person_id) if d.person_id else None for d in {r.deal for r in requests}}
    texts = templates if templates is not None else load_templates()

    report = DayReport(mode="APPLY" if apply else "DRY_RUN", today=today, missing=plan.missing)
    titles = {d.id: list(d.note_titles) for d in deals}
    for request in requests:
        if (existing := existing_draft(request, titles[request.deal.id])) is not None:
            report.already_drafted.append(_item(request, existing))
            continue
        body, reasons = compose(request, names[request.deal.id], texts)
        if body is None:
            report.blocked.append(_item(request) | {"reasons": reasons})
            continue
        if not apply:
            report.would_create.append(_item(request) | {"body": body})
            continue
        try:
            crm.create_note(request.deal.id, request.title, body)
        except CRMError as error:
            report.failed.append({"deal_id": request.deal.id, "error": str(error)})
            continue
        titles[request.deal.id].append(request.title)
        report.created.append(_item(request))

    within, over = plan.lost[:max_lost], plan.lost[max_lost:]
    report.lost_over_cap = over
    for deal_id in within:
        if not apply:
            report.would_lose.append(deal_id)
            continue
        try:
            crm.mark_lost(deal_id, LOST_REASON)
        except CRMError as error:
            report.failed.append({"deal_id": deal_id, "error": str(error)})
            continue
        report.lost.append(deal_id)
    return report
