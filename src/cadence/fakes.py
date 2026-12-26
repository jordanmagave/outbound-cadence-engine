"""In-memory CRM for the tests and the demo."""

from __future__ import annotations

import dataclasses

from cadence.planning import Deal
from cadence.ports import CRMError


class InMemoryCRM:
    def __init__(self, deals: list[Deal], first_names: dict[str, str] | None = None) -> None:
        self.deals = {d.id: d for d in deals}
        self.first_names = first_names or {}
        self.notes: dict[str, list[tuple[str, str]]] = {}
        self.lost: dict[str, str] = {}
        self.fail_writes_for: set[str] = set()

    def list_deals(self) -> list[Deal]:
        return list(self.deals.values())

    def first_name(self, person_id: str) -> str | None:
        return self.first_names.get(person_id)

    def create_note(self, deal_id: str, title: str, body: str) -> None:
        if deal_id in self.fail_writes_for:
            raise CRMError("write rejected")
        self.notes.setdefault(deal_id, []).append((title, body))
        deal = self.deals[deal_id]
        self.deals[deal_id] = dataclasses.replace(deal, note_titles=(*deal.note_titles, title))

    def mark_lost(self, deal_id: str, reason: str) -> None:
        if deal_id in self.fail_writes_for:
            raise CRMError("write rejected")
        self.lost[deal_id] = reason
        self.deals[deal_id] = dataclasses.replace(self.deals[deal_id], stage="Lost")
