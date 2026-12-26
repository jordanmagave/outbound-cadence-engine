"""Split a saved draft into subject and body.

Email: first line ``Subject: ...``, a blank line, the body. LinkedIn: body only.
Error messages carry the reason only, never the text (it may contain a name).
"""

from __future__ import annotations

from dataclasses import dataclass

from cadence.domain.cadence import EMAIL, LINKEDIN

_SUBJECT = "Subject:"


@dataclass(frozen=True)
class Message:
    subject: str | None
    body: str


def split_draft(channel: str, text: str) -> Message:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    if channel == LINKEDIN:
        return Message(subject=None, body=normalized.strip())
    if channel != EMAIL:
        raise ValueError("unknown channel")
    first, _, rest = normalized.lstrip().partition("\n")
    if not first.startswith(_SUBJECT):
        raise ValueError("email draft without a subject line")
    subject = first[len(_SUBJECT) :].strip()
    if not subject:
        raise ValueError("empty email subject")
    body = rest.strip()
    if not body:
        raise ValueError("empty email body")
    return Message(subject=subject, body=body)
