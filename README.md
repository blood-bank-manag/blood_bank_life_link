# LifeLink — Blood Bank Manager

A desktop blood bank management system built with **Python**, **tkinter** and
**SQLite**. It covers the full daily workflow of a blood bank: registering
donors, recording donations, tracking stock and expiry dates, creating hospital
requests and issuing compatible units.

The application ships with two interchangeable service layers:

- **Mock services** — in-memory data for instant demos and UI previews.
- **Real services** — SQLite-backed persistence with a seeded demo dataset.

Switch between them at any time from the **View → Mock Services** menu or the
checkbox in the top bar.

---

## Features

- **Dashboard** — live counters for donors, available units, pending requests
  and expiring units, plus blood-group overview and alert cards.
- **Donor management** — registration with friendly day/month/year date
  pickers and a live age check, search, eligibility checks, donation
  recording, phone updates and safe deletion.
- **Stock management** — per-blood-type stock board, low-stock alerts, expiry
  warnings, expired-unit cleanup and CSV export.
- **Hospital requests** — request queue with urgency priority, compatible-unit
  suggestions, oldest-unit-first issuing and partial fulfilment.
- **Business rules** — 90-day donation interval, 18–65 age range, minimum
  50 kg weight, 35-day shelf life, ABO/RhD compatibility, low-stock threshold
  and expiry warnings.

---

## Requirements

- Python **3.11+**
- [uv](https://docs.astral.sh/uv/) for dependency and environment management
- tkinter (usually included with Python; on Debian/Ubuntu install
  `python3-tk`)

---

## Quick start

```bash
# Install the project and its development dependencies
uv sync

# Run the desktop application
uv run python -m blood_bank

# or, after installation, use the console script
uv run lifelink
```

### Seed the demo database

The real service layer seeds the demo dataset automatically when the database
is missing. You can also reseed at any time:

```bash
uv run python -m blood_bank.db.seed
```

or use **File → Seed Demo Data** inside the application.

### Run the tests

```bash
uv run pytest
```

---

## Project layout

The code is organised in ordered layers. Each layer only imports from the
layers below it, which keeps the business rules independent of the UI and the
database.

```text
src/blood_bank/
├── __init__.py
├── __main__.py              # application entry point
├── core/                    # shared foundations
│   ├── constants.py         # enums, rules, parsing helpers
│   ├── exceptions.py        # ValidationError
│   └── messages.py          # centralised user-facing messages
├── db/                      # SQLite persistence
│   ├── connection.py        # connections, schema setup, transactions
│   ├── schema.sql           # tables and indexes
│   ├── donors_repo.py       # donor queries
│   ├── units_repo.py        # blood-unit queries
│   ├── requests_repo.py     # request queries and issuing
│   ├── reports.py           # CSV reports
│   └── seed.py              # demo dataset
├── models/                  # domain models
│   ├── _validation.py       # shared field-validation helpers
│   ├── donor.py             # donor fields and eligibility rules
│   ├── blood_unit.py        # unit fields and expiry rules
│   └── request.py           # request fields and state
├── services/                # application services
│   ├── _transaction.py      # commit/rollback boundary for writes
│   ├── compatibility.py     # ABO/RhD compatibility table
│   ├── donation_service.py  # registration and donations
│   ├── stock_service.py     # stock board, alerts, CSV
│   └── matching_service.py  # requests, matching, issuing
└── ui/                      # tkinter presentation
    ├── app.py               # main window and navigation
    ├── theme.py             # palette, fonts, widget helpers
    ├── feedback.py          # dialogs and error handling
    ├── mock_services.py     # in-memory service implementations
    ├── dashboard_page.py
    ├── register_page.py
    ├── donors_page.py
    ├── stock_page.py
    └── requests_page.py
```

## Database conventions

Repositories accept an optional `conn`. When it is omitted, the repository owns
the transaction (commit on success, rollback on failure, close). When it is
supplied, the caller owns commit/rollback, which lets a service group several
writes atomically. `explain.md` §8 documents the full contract, the schema, and
the seed dataset.

---

## Business rules

| Rule | Description |
| ---- | ----------- |
| R1 | A donor may donate again only after 90 days. |
| R2 | Blood units expire 35 days after collection. |
| R3 | ABO/RhD compatibility determines which units may be issued. |
| R4 | Donors must be 18–65 years old and weigh at least 50 kg. |
| R5 | Oldest compatible units are issued first (FEFO). |
| R6 | Urgent requests are prioritised in the queue. |
| R8 | Stock at or below 5 units raises a low-stock alert. |

Partial fulfilment is supported: when fewer compatible units exist than a
request needs, the available units are issued and the request stays pending.
Cancelling a request never returns already-issued units to stock.

---

## Development

```bash
# Format and lint
uv run ruff check src tests
uv run ruff format src tests

# Compile-check every module
uv run python -m compileall -q src
```
