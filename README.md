# Outbound Cadence Engine

[![CI](https://github.com/jordanmagave/outbound-cadence-engine/actions/workflows/ci.yml/badge.svg)](https://github.com/jordanmagave/outbound-cadence-engine/actions/workflows/ci.yml)
[![Checked with mypy](https://www.mypy-lang.org/static/mypy_badge.svg)](https://mypy-lang.org/)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![Python 3.13](https://img.shields.io/badge/python-3.13-blue)](https://www.python.org/)

A deterministic engine that runs a multi-channel outbound cadence on top of a
CRM. Every morning it works out which deals are due, drafts the right message
for each one as a note on the deal, closes the ones that went silent, and
reports what a person has to fix. It has no database: the CRM's note titles
are its memory.

**This repository is a public extract of a private production system** that
runs my own consultancy's outbound. The engine is here, typed and tested, with
zero runtime dependencies; the CRM adapter, the sending workers and the
audit tool that produces the findings are not. See [What was left out](#what-was-left-out).

```bash
uv sync
uv run python -m cadence.demo   # one day over four synthetic deals, dry-run
./scripts/check.sh               # ruff -> ruff format -> mypy --strict -> pytest
```

---

## The problem

Cold outreach that works is specific: it cites one concrete, verifiable thing
about the prospect. Here that thing is a *finding* about how the prospect's
website measures leads, produced by a separate audit tool and **confirmed by a
person** before anyone is contacted.

Specific outreach is also easy to get wrong at scale. A follow-up fires twice
after a retry. A deal renamed in the CRM falls out of the cadence silently, or
worse, gets closed as lost. An LLM "improves" a message and claims something
nobody checked. A company name with an em dash produces a sloppy email to a
decision maker. Each of these is a lost deal and a reputational cost.

So the rule was: **the schedule, the gates and the text assembly are code**.
An LLM routine runs the engine on a schedule and summarises its JSON report;
it never writes a message, never writes to the CRM and never sends.

## The cadence

```mermaid
flowchart LR
    Q[Deal qualified<br/>finding confirmed] --> D0[D+0<br/>Email 1 + LinkedIn]
    D0 --> D3[D+3<br/>Email 2]
    D3 --> D7[D+7<br/>Email 3]
    D7 --> L[D+13<br/>Lost: no reply]
    D0 -. running late .-> C[D+8<br/>LinkedIn close]
    C --> L
    D0 & D3 & D7 & C -. reply .-> R[Replied<br/>cadence stops]
```

* **One touch per day, never a burst.** A deal that missed days gets the next
  touch, not three at once.
* **Weekends do not lose a touch.** Due means *on or before today*, so a
  Saturday touch is drafted on Monday.
* **A late deal is closed on LinkedIn** instead of receiving two emails in a
  row, which reads as automation.
* **A reply stops everything**, and a stage never moves backwards.

## Design decisions

**Allow-list for stages.** Every decision about a stage goes through one
function. A stage that is not on the list is *unknown*: it never gets a touch
and is never closed as lost. It shows up in the report instead. Renaming a
stage in the CRM therefore stops the engine for those deals rather than
quietly closing them.

**Idempotency without a database.** Each draft is a note whose title is its
key (`Draft · Email 2 · D+3 · 2026-11-15`). Running the engine twice on the same
day creates nothing the second time. Sending uses a two-phase reservation
(`Sending · ...` then `Sent · ...`), so a crash between the two leaves a
*reserved* touch for a person to check, never a duplicate.

**A gate in front of the first touch.** D+0 needs a published finding, a
human confirmation of it, a named email address (not `info@`) and a LinkedIn
connection. Every blocking reason is reported with a machine code, so the
morning report reads as a to-do list.

**The newest finding rules, even when it is broken.** If the latest finding
note is malformed, the engine does not fall back to an older one. When in
doubt, no outreach.

**A copy gate that reports and never fixes.** Every filled template passes a
check for em dashes, leftover `{placeholders}` (including braces that arrived
inside CRM data), shared mailboxes in the body, the LinkedIn length limit, and
two mandatory phrases in every email: what the sender could *not* see, and how
to opt out.

**Read everything, then write.** A failed read leaves nothing half done. Writes
fail per deal and are reported with an exit code (`2` failed, `3` lost cap
hit), so the scheduler can alert.

**A cap on closing deals.** At most 20 deals go to *Lost* per run. A bad date in
the CRM cannot empty the pipeline in one morning.

**Dry-run by design.** `apply=False` runs the whole day and reports what would
be created and closed, with the full text of every draft.

## Architecture

```
src/cadence/
├── domain/
│   ├── cadence.py    # touches, due dates, the D+0 gate, named addresses
│   ├── stages.py     # stage allow-list, forward-only moves
│   ├── notes.py      # note titles as keys, send reservation, finding parser
│   ├── copy_gate.py  # text checks per channel
│   └── message.py    # split a saved draft into subject and body
├── planning.py       # who is due today: first touch, follow-up, lost, missing
├── drafting.py       # the daily run: idempotency, fill, gate, write, close
├── ports.py          # the CRM Protocol
├── fakes.py          # in-memory CRM
└── templates/        # Email 1-3, LinkedIn, LinkedIn close
```

## Stack

Python 3.13 with the standard library only at runtime. pytest, mypy in strict
mode over source and tests, Ruff (with `T20`, no stray prints), uv, GitHub
Actions. In production also httpx against the Attio REST API, Gmail and
LinkedIn sending workers on GitHub Actions, and a scheduled Claude routine
that reads the JSON report.

## Tests

135 tests, no network. They pin every day of the cadence, every gate reason,
every stage move that must and must not happen, the idempotency of a second
run, the lost cap and the per-deal failure handling.

## What was left out

The production repository also has the Attio adapter, the Gmail and LinkedIn
sending workers with their reservation flow, reply and bounce reconciliation,
daily task planning, the review screen for findings, the Apollo enrichment
command and the CRM migration scripts. The audit tool that produces findings
is a separate project; its detection rules are not public.

Those parts carry CRM field IDs, live credentials flows and my own pipeline
data. The templates here are English rewrites of the production ones; the
deals in the demo are synthetic.
