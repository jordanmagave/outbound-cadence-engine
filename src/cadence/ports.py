"""The CRM contract. In production the adapter targets Attio's REST API."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from cadence.planning import Deal


class CRMError(Exception):
    """Any failure talking to the CRM. Messages never carry personal data."""


@runtime_checkable
class CRM(Protocol):
    def list_deals(self) -> list[Deal]: ...

    def first_name(self, person_id: str) -> str | None: ...

    def create_note(self, deal_id: str, title: str, body: str) -> None: ...

    def mark_lost(self, deal_id: str, reason: str) -> None: ...
