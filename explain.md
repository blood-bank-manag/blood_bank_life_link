# LifeLink — Complete Codebase Explanation

LifeLink is a desktop **blood bank management system** built with **Python 3.11+**,
**tkinter**, and **SQLite**. It handles the daily workflow of a small blood bank:
registering donors, recording donations, tracking stock and expiry, creating
hospital requests, matching compatible blood, and issuing units.

This document explains **what every part is for, why it is written that way, and
why each library is used**. It is written for someone who has to change the code
without breaking it.

---

## 1. What problem does the application solve?

The application supports this workflow:

1. **Register a donor** with name, phone, birth date, weight, and blood type.
2. **Record a donation**, which creates a blood unit with a 35-day shelf life.
3. **Track stock** per blood type, including low-stock and expiry warnings.
4. **Create hospital requests** for a blood type and number of units, urgent or normal.
5. **Suggest compatible units** using ABO/RhD compatibility rules.
6. **Issue units**, oldest compatible units first, with partial fulfilment supported.
7. **Export CSV reports** for stock and requests.
8. **Demo the UI without a database** using the in-memory mock services.

The application is intentionally a **single-user desktop app**, not a web service.
That explains many design choices: SQLite instead of a server database, tkinter
instead of a browser UI, and one long-lived process instead of HTTP requests.

---

## 2. Quick start

```bash
# Install the project and development dependencies
uv sync

# Run the desktop application
uv run python -m blood_bank
# or, after installation:
uv run lifelink

# Seed/reset the demo database
uv run python -m blood_bank.db.seed

# Run all tests
uv run pytest

# Run one test
uv run pytest tests/test_services.py -k test_partial_issue_keeps_request_pending

# Lint and format
uv run ruff check src tests
uv run ruff format src tests

# Compile-check every module
uv run python -m compileall -q src
```

On Debian/Ubuntu, tkinter may need a system package:

```bash
sudo apt install python3-tk
```

The application starts in **mock mode** by default. To use SQLite, untick
**Mock Services** in the top bar or use **View → Mock Services**. The real
database is created at the repository root as `blood_bank.db`.

---

## 3. The big picture

### 3.1 Layered architecture

The code is deliberately layered. Each layer has one job and only depends on
layers below it:

```text
ui/          tkinter windows, pages, dialogs
  |
services/    application workflows, transactions, compatibility
  |
db/          SQLite schema, repositories, seed data, CSV reports
  |
models/      domain objects, validation, business rules
  |
core/        enums, constants, message catalogue, ValidationError
```

A more precise dependency view:

```text
core
 ├── models          (imports core)
 ├── db              (imports core + models)
 └── services        (imports core + models + db)
      └── ui         (imports services; app.py also reads PROJECT_ROOT from db)
```

**Why this matters:** business rules can be tested without opening a window or a
database. The UI can be replaced without rewriting the rules. The database can be
replaced with the mock layer without changing the UI. If you add a rule, put it in
the lowest layer that can enforce it.

### 3.2 Two interchangeable runtime modes

`ui/app.py` starts with `self.use_mocks = True`.

| Mode | Implementation | Persistence |
| ---- | -------------- | ----------- |
| Mock | `ui/mock_services.py` | In-memory dictionaries |
| Real | `services/*_service.py` + `db/*_repo.py` | SQLite file `blood_bank.db` |

The pages only call service methods (`list_donors`, `donate`, `get_board`,
`issue`, etc.). The methods the pages use have the same names in both modes and
return the same model objects and result dictionaries. That is why the UI never
needs `if mock: ...` branches. The mock layer is a UI-facing subset, not a
complete duplicate: for example, `MockStockService` does not implement
`export_requests_csv`, which no page calls.

---

## 4. Why these libraries and tools?

### 4.1 Runtime imports

The project has **no third-party runtime dependencies** (`dependencies = []` in
`pyproject.toml`). Everything below comes from the Python standard library.

| Import | Where it is used | Why it is there |
| ------ | ---------------- | --------------- |
| `tkinter`, `tkinter.ttk` | `ui/` | Standard-library desktop GUI. `ttk` provides themed widgets such as `Treeview` and `Combobox`. No extra install, no web server. |
| `tkinter.messagebox` | `ui/` | Standard info/warning/error dialogs and yes/no confirmation. |
| `tkinter.simpledialog` | `ui/donors_page.py`, `ui/stock_page.py` | Small prompts for phone updates, donor IDs, dates, and barcodes. |
| `tkinter.filedialog` | `ui/stock_page.py` | “Save as” dialog for CSV export. |
| `sqlite3` | `db/` | Embedded SQL database. Single file, transactions, foreign keys, no server setup. |
| `sqlite3.Row` | `db/connection.py` | Lets rows be accessed by column name (`row["name"]`) before converting to a dict. |
| `enum.StrEnum` | `core/` | String-backed enums for blood types, statuses, roles, and message templates. See §4.3. |
| `enum.IntEnum` | `core/constants.py` | Numeric business limits (`Rules`) that behave like `int` while keeping names. |
| `datetime.date`, `datetime.datetime`, `datetime.timedelta` | core, models, db, services, ui | Date parsing, age calculation, 90-day interval, 35-day expiry, “days left”. |
| `pathlib.Path` | `db/connection.py`, `db/reports.py`, `db/seed.py`, `services/stock_service.py`, `ui/app.py` | Cross-platform file paths; create parent directories; check existence. |
| `csv` | `db/reports.py`, `ui/mock_services.py` | Correct CSV quoting and line endings. |
| `re` | `models/donor.py`, `models/blood_unit.py` | Phone and barcode pattern validation. |
| `math.isfinite` | `models/donor.py` | Rejects `NaN` and infinity for weight, not just negative numbers. |
| `os` | `ui/stock_page.py`, `ui/mock_services.py` | Create export folders and open CSV files (`os.startfile` on Windows). |
| `subprocess` | `ui/stock_page.py` | Open the exported CSV on Linux with `xdg-open`. |
| `calendar` | `ui/date_input.py` | Month names and the number of days in a month. |
| `contextlib.contextmanager` | `db/connection.py` | Turns `connection_scope` into a `with` block. |
| `collections.abc.Iterator` | `db/connection.py` | Type hint for the context manager’s yielded connection. |
| `collections.abc.Callable` | `ui/feedback.py` | Type hint for the action passed to `run_action`. |
| `typing.Any` | models, db, services | Flexible dictionary values (database rows, result dictionaries). |
| `from __future__ import annotations` | `tests/conftest.py` | Postpones annotation evaluation; not required by the application code. |
| `sqlite3.IntegrityError` | `db/*_repo.py` | Catch constraint failures such as duplicate phone or barcode. |
| `tkinter.TclError` | `ui/theme.py` | Fall back if the `clam` ttk theme is unavailable. |
| `calendar.IllegalMonthError` | `ui/date_input.py` | Defensive fallback when rebuilding the day list. |

### 4.2 Development tools

| Tool | Why it is used |
| ---- | -------------- |
| `uv` | Creates the virtual environment, installs dependencies, and runs commands. `uv.lock` makes installs reproducible. |
| `uv_build` | Build backend declared in `pyproject.toml`; produces the package and console scripts. |
| `pytest` | Test runner with fixtures and simple assertions. |
| `ruff` | Fast linting and formatting, configured in `pyproject.toml`. |
| `pyproject.toml` | Single source of project metadata, scripts, pytest config, and Ruff config. |
| `LICENSE` | MIT license for the project. |

### 4.3 Why `StrEnum` specifically

`StrEnum` is used for:

- `BloodType` (`A+`, `A-`, …)
- `RequestStatus` (`pending`, `fulfilled`, `cancelled`)
- `BloodUnitStatus` (`available`, `expired`, `issued`)
- `UserRole` (`lab technician`, …)
- `MessageTemplate` and its three subclasses

A `StrEnum` member **is a string**, but it is also a named enum member:

```python
class BloodType(StrEnum):
    A_POSITIVE = "A+"

BloodType.A_POSITIVE == "A+"     # True
str(BloodType.A_POSITIVE)        # "A+"
BloodType("A+")                  # BloodType.A_POSITIVE
BloodType("C+")                  # ValueError
```

Why this is useful here:

1. **No magic strings.** Code says `RequestStatus.PENDING`, not `"pending"`.
   A typo becomes an `AttributeError` instead of a silent bug.
2. **String compatibility.** SQLite stores text, tkinter displays text, and
   f-strings expect text. `StrEnum` works with all of them without conversion.
3. **Runtime validation.** `BloodType("A+")` returns the member; an unknown
   value raises `ValueError`. `validate_blood_type` wraps that into the app’s
   `ValidationError`.
4. **Iteration order.** The order of members is the order used for UI
   comboboxes and stock maps. `BLOOD_TYPE_VALUES` is built from that order.
5. **Readable `str()`.** A regular `Enum` would stringify as
   `BloodType.A_POSITIVE`; `StrEnum` stringifies as `A+`, which is what the UI
   and database need.
6. **Message catalogue.** `ErrorMessage.FIELD_REQUIRED` is both a stable name
   and a format string. `str(template)` gives the raw text; `.render(**values)`
   fills placeholders. Severity classes (`ErrorMessage`, `WarningMessage`,
   `InfoMessage`) group messages by how the UI should display them.

Why not plain strings? Plain strings allow typos, cannot be iterated as a
controlled list, and have no central definition. Why not a regular `Enum`? Its
`str()` output is not the database/UI value. Why not `Literal[...]`? Literals are
only a type-checking aid; they do not give runtime validation or iteration.

### 4.4 Why `IntEnum` for `Rules`

`Rules` holds numeric limits:

```python
class Rules(IntEnum):
    MINIMUM_TIME_INTERVAL_BETWEEN_DONATIONS_IN_DAYS = 90  # R1
    LESS_AGE_IN_YEARS = 18                                # R4
    MAX_AGE_IN_YEARS = 65                                 # R4
    BLOOD_SHELF_LIFE_IN_DAYS = 35                         # R2
    LESS_DONOR_WEIGHT_IN_KG = 50                          # R4
    LOW_STOCK_THRESHOLD = 5                               # R8
    EXPIRATION_WARNING_PERIOD_IN_DAYS = 3
```

`IntEnum` members can be compared and used in arithmetic directly:

```python
if count <= Rules.LOW_STOCK_THRESHOLD:
    ...
```

Plain integers would work, but names make the rule searchable and prevent
“what does 35 mean?” mistakes. `StrEnum` would be wrong here because these are
numbers, not labels.

### 4.5 Why no ORM, web framework, or external GUI toolkit?

- **No ORM:** the schema is small, the queries are explicit, and SQLite is
  built in. Raw SQL keeps the dependency count at zero and makes the queries
  easy to inspect. The repository layer isolates SQL from the rest of the app.
- **No web framework:** this is a desktop application. Adding a server would
  add deployment, authentication, and networking concerns that the project
  does not need.
- **No external GUI toolkit:** tkinter ships with Python. It is sufficient for
  forms, tables, dialogs, and a sidebar. The trade-off is a simpler, less
  modern look than Qt or a web UI.

---

## 5. Repository map

### Root files

| Path | Purpose |
| ---- | ------- |
| `README.md` | User-facing overview, features, commands, layout, business rules. |
| `pyproject.toml` | Package metadata, scripts, pytest config, Ruff config. |
| `uv.lock` | Locked dependency versions for `uv`. |
| `AGENTS.md` | Short instructions for coding agents working in this repo. |
| `explain.md` | This document. |
| `LICENSE` | MIT license. |
| `.gitignore` | Standard Python ignores (caches, virtualenvs, build output) plus `*.db`; CSV `exports/` is not ignored. |

### `src/blood_bank/`

| Path | Purpose |
| ---- | ------- |
| `__init__.py` | Package docstring and `__version__ = "1.0.0"`. |
| `__main__.py` | Entry point: create `tk.Tk()`, build `LifeLinkApp`, run `mainloop()`. |
| `core/` | Shared vocabulary: enums, rules, messages, `ValidationError`, parsing helpers. |
| `models/` | `Donor`, `BloodUnit`, `Request`: fields, validation, derived state. |
| `db/` | SQLite connection, schema, repositories, seed data, CSV reports. |
| `services/` | Application workflows: donations, stock, matching, compatibility. |
| `ui/` | tkinter application, theme, dialogs, pages, mock services. |

### `core/`

| File | Purpose |
| ---- | ------- |
| `__init__.py` | Public API; import from `blood_bank.core`, not submodules. |
| `constants.py` | `BloodType`, `Rules`, statuses, roles, hospital names, blood-type strings, `parse_date`, `validate_blood_type`, `age_on`. |
| `exceptions.py` | The single expected-failure exception: `ValidationError`. |
| `messages.py` | Central catalogue of error/warning/info message templates and render helpers. |

### `models/`

| File | Purpose |
| ---- | ------- |
| `__init__.py` | Public API; exports `Donor`, `BloodUnit`, `Request`. |
| `_validation.py` | Private shared checks for IDs, enums, non-empty text, booleans and missing row keys. |
| `donor.py` | Donor fields, phone/name/weight/date validation, R1/R4 eligibility, serialization. |
| `blood_unit.py` | Unit fields, barcode/expiry validation, R2 shelf life, expiry helpers, serialization. |
| `request.py` | Request fields, status lifecycle, R6 urgency flag, remaining/complete state, form validation, serialization. |

### `db/`

| File | Purpose |
| ---- | ------- |
| `__init__.py` | Exports connection helpers and path constants. |
| `connection.py` | DB path resolution, connections, schema initialization, transaction scope, row-to-dict helpers. |
| `schema.sql` | Tables, constraints, foreign keys, indexes. |
| `donors_repo.py` | CRUD/search/eligibility queries for donors. |
| `units_repo.py` | Insert/read/stock/expiry/issue queries for blood units. |
| `requests_repo.py` | Request CRUD, queue ordering, derived issued count, atomic issuing. |
| `reports.py` | CSV export for stock and requests. |
| `seed.py` | Destructive demo dataset for the app and tests. |

### `services/`

| File | Purpose |
| ---- | ------- |
| `__init__.py` | Public API; exports the three services and compatibility helpers. |
| `_transaction.py` | Private commit/rollback context manager for service writes. |
| `compatibility.py` | ABO/RhD compatibility table and `can_receive` / `compatible_donor_types`. |
| `donation_service.py` | Donor registration, maintenance, eligibility checks, donation workflow. |
| `stock_service.py` | Stock board, low-stock alerts, expiry warnings, cleanup, CSV export. |
| `matching_service.py` | Request creation/queue/cancel, matching, suggestions, issuing, partial fulfilment. |

### `ui/`

| File | Purpose |
| ---- | ------- |
| `__init__.py` | Exports `LifeLinkApp`. |
| `app.py` | Main window, sidebar, top bar, menu, page registry, service wiring, mock/real switch. |
| `theme.py` | Palette, fonts, ttk styles, reusable widget helpers. |
| `feedback.py` | Message dialogs and the generic `run_action` helper. |
| `date_input.py` | Day/month/year picker with live age feedback for the registration form. |
| `dashboard_page.py` | Read-only counters, blood-group overview, low-stock and expiry cards. |
| `register_page.py` | Donor registration form. |
| `donors_page.py` | Donor table, search, eligibility, donation, phone update, delete. |
| `stock_page.py` | Stock cards, unit table, add unit, remove expired, CSV export. |
| `requests_page.py` | Request form, request table, suggestions, issue, cancel. |
| `mock_services.py` | In-memory repositories and services used by mock mode and parity tests. |

### `tests/`

| File | Purpose |
| ---- | ------- |
| `conftest.py` | Temp seeded DB, connection fixture, service fixtures. |
| `test_core_and_models.py` | Parsing, enums, rules, messages, donor/unit models. |
| `test_db.py` | Connection ownership, repository invariants and report connection handling. |
| `test_services.py` | Compatibility, donations, stock/expiry, requests/matching/partial issuing/cancel. |
| `test_mock_services.py` | Mock service parity with the real workflow. |

---

## 6. The `core` package — the vocabulary of the app

`core` is the bottom layer. It imports nothing from the application, so every
other layer can depend on it safely.

### 6.1 `core/constants.py`

#### `BloodType`

Eight ABO/RhD values: `A+`, `A-`, `B+`, `B-`, `AB+`, `AB-`, `O+`, `O-`.
It is a `StrEnum`, so values can be stored in SQLite and shown in tkinter
without conversion. `validate_blood_type` turns user input into this enum.

#### `Rules`

The medical/operational numbers. Comments map each value to the requirement it
implements (`R1`, `R2`, `R4`, `R8`). If a rule changes, this is the first place
to look.

#### `RequestStatus` and `BloodUnitStatus`

Lifecycle states:

- Request: `pending` → `fulfilled`, or `pending` → `cancelled`.
- Unit: `available` → `issued` or `expired`.

These are `StrEnum`s because they are stored as text in SQLite and displayed in
the UI. The model setters validate them, so an unknown status cannot silently
enter the system.

#### `UserRole`

The three roles from the project plan: lab technician, donor coordinator,
hospital nurse. **They are not enforced yet.** The current UI has no login or
permission checks; the enum is reserved for future role-based access.

#### `HOSPITALS`

A tuple of hospital names from the project plan. The demo seed uses a subset
(General, City, Children’s). The request form currently accepts free text, so
this constant is available for future dropdowns but is not used by the UI.

#### `BLOOD_TYPE_VALUES` and `BLOOD_TYPES`

`BLOOD_TYPE_VALUES` is the canonical ordered tuple of the eight blood-type
strings. It is used for:

- UI combobox values (`ui/theme.py`),
- zero-filled stock maps (`db/units_repo.py`).

`BLOOD_TYPES` is a backwards-compatible alias kept for existing UI and test
imports. New code should prefer `BLOOD_TYPE_VALUES`.

#### `parse_date(value)`

Accepts a `date`, a `datetime`, or a `YYYY-MM-DD` string (surrounding whitespace
is ignored). Returns a `date`. Invalid text raises `ValidationError` with
`field="date"`.

Why not just use `date.fromisoformat`? The current implementation is explicit
about the accepted format and consistently raises the app’s `ValidationError`
instead of a bare `ValueError`.

#### `validate_blood_type(value)`

Accepts a `BloodType` or a string, strips whitespace, uppercases it, and returns
the matching `BloodType`. Unknown values raise `ValidationError` with
`field="blood_type"`.

#### `age_on(birth_date, on_date)`

Calculates age in whole calendar years by comparing `(month, day)`. This avoids
the rounding errors that come from dividing elapsed days by 365.

### 6.2 `core/exceptions.py`

`ValidationError` is the **single expected-failure exception** for the whole app.
It carries:

- a user-facing message (`str(error)`), and
- an optional `field` name for the offending input.

The UI catches this one type and shows a dialog. Unexpected exceptions are caught
separately by defensive UI guards and shown as “Unexpected error” messages. Having
one expected exception type keeps error handling consistent across layers.

### 6.3 `core/messages.py`

All user-facing wording lives here, grouped by severity:

- `ErrorMessage` — shown as an error dialog.
- `WarningMessage` — shown as a warning dialog.
- `InfoMessage` — shown as an info dialog.

`MessageTemplate` is a `StrEnum` with a `render(**values)` method that uses
`str.format`. Examples:

```python
error_message(ErrorMessage.FIELD_REQUIRED, field="name")  # "name is required"
info_message(InfoMessage.DONOR_REGISTERED, donor_id=7)    # "Donor registered (ID 7)"
```

Why centralize messages? The UI, services, and tests all use the same wording,
so a message change happens in one place. It also makes the specification’s exact
text easy to verify.

A few catalogue entries are currently unused by the app
(`PHONE_TOO_SHORT`); they are kept as part of the message vocabulary for future
use.

### 6.4 `core/__init__.py`

This is the **public API** of the core package. It re-exports the useful names and
defines `__all__`. Application code should import from the package root:

```python
from blood_bank.core import BloodType, Rules, ValidationError, parse_date
```

The submodule layout (`constants`, `exceptions`, `messages`) is an implementation
detail. Keeping imports pointed at the package root means the internals can be
reorganized without touching every layer.

### 6.5 Why these core choices?

- **One vocabulary:** blood types, statuses, rules, and messages are defined once.
- **No magic strings:** enums and message templates replace scattered literals.
- **Validation at the boundary:** parsing and blood-type validation raise the
  same `ValidationError` the UI already handles.
- **Testability:** core has no UI or database imports, so it can be tested in
  isolation.

---

## 7. Domain models

Models own the **invariants**: a donor must have a valid phone, a unit must
expire after collection, a request cannot ask for zero units. The database and
services reuse these checks instead of duplicating them.

Shared low-level checks (positive IDs, enum parsing, non-empty text, booleans
and required row keys) live in `models/_validation.py`. It is a private helper
module; import the public models from `blood_bank.models`.

### 7.1 `models/donor.py`

`Donor` stores:

- `id`, `name`, `blood_type`, `birth_date`, `weight_kg`, `phone`,
- optional `last_donation`.

Validation happens in property setters, so every assignment is checked, not just
the constructor:

- `id`: positive integer, not a bool.
- `name`: non-empty; letters, spaces, hyphens, apostrophes, or dots only.
- `blood_type`: via `validate_blood_type`.
- `birth_date`: must be in the past.
- `weight_kg`: finite, positive number.
- `phone`: at least nine digits (`^\d{9,}$`).
- `last_donation`: optional; must not be in the future.

Eligibility methods:

- `age(on_date)` — calendar age.
- `days_since_last_donation(on_date)` — `None` if never donated.
- `ineligibility_reasons(on_date)` — R1 first, then one combined R4 message for
  age/weight.
- `is_eligible`, `check_can_donate`, `validate_can_donate` — convenience wrappers.

`validate_registration(...)` builds a temporary donor to reuse field validation,
then additionally enforces **18–65 years old** and **at least 50 kg** (R4).
Registration does not check the 90-day interval because a new donor has no
previous donation.

`from_dict` / `to_dict` convert between model objects and database rows. Dates
become ISO strings and `BloodType` becomes its string value.

### 7.2 `models/blood_unit.py`

`BloodUnit` stores:

- `id`, `barcode`, `donor_id`, `blood_type`, `collected`, `expires`,
- `status` (`available`, `issued`, `expired`),
- optional `request_id` and `donor_name`.

Validation:

- `barcode`: `U-` followed by at least three digits (`U-001`, `U-1000`).
- `collected`: not in the future.
- `expires`: must be after `collected`.
- `status`: one of `BloodUnitStatus`.
- `request_id`: optional positive integer.

Expiry helpers:

- `days_left(today)` — can be negative.
- `is_expired(today)` — true when `today > expires`; a unit is still valid **on**
  its expiry date.
- `is_expiring_soon(today, days)` — true when `0 <= days_left <= days`.
- `update_status(today)` — changes `available` to `expired` when past expiry.

Factories:

- `make_barcode(number)` — formats `U-XXX`.
- `new(...)` — creates an available unit with `collected + 35 days` (R2).

`from_dict` loads a row and calls `update_status()`, so an expired unit is marked
expired in memory even if the database still says `available`.

**Date invariant:** both the `collected` and `expires` setters enforce
`expires > collected`. The constructor assigns `collected` first, so the normal
path checks the invariant when `expires` is set; re-assigning either date later
is checked too.

### 7.3 `models/request.py`

`Request` stores:

- `id`, `hospital`, `blood_type`, `units`, `urgent`,
- `status` (`pending`, `fulfilled`, `cancelled`),
- `created_at`, `issued_count`.

Validation:

- `id`: positive integer.
- `hospital`: non-empty.
- `units`: 1–`MAX_UNITS` (20).
- `urgent`: boolean.
- `status`: one of `RequestStatus`.
- `issued_count`: 0–`units`.
- `created_at`: parsed date; strings longer than 10 characters are truncated to
  the date part.

Derived state:

- `remaining = units - issued_count`
- `is_complete = remaining <= 0`
- `is_pending = status == RequestStatus.PENDING`

`validate_fields(...)` returns a list of human-readable errors for the request
form. It is used by the repository before inserting a request, and by the mock
repository. Boolean unit counts are rejected rather than treated as `1`/`0`.
`MAX_UNITS = 20` is an application-level cap; it is not in the README
business-rules table.

`from_dict` / `to_dict` convert to and from database rows. `to_dict` includes
`remaining` for convenience.

### 7.4 Why models validate

The same rules are needed by:

- the real repositories before inserting rows,
- the mock services,
- the UI before showing an error,
- the tests.

Putting validation in the model avoids four copies of the same checks. Property
setters mean even later updates (for example, changing a phone number) are
validated.

---

## 8. The database layer

### 8.1 `db/connection.py`

#### Database path

```python
PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DB_PATH = PROJECT_ROOT / "blood_bank.db"
DB_PATH = DEFAULT_DB_PATH
```

From `src/blood_bank/db/connection.py`, `parents[3]` is the repository root. The
default database is therefore `<repo>/blood_bank.db`.

`set_db_path(path)` changes the module-level `DB_PATH`. Tests use it to point at
a temporary file. This is a global setting; it is fine for a single-user desktop
app but is not thread-safe.

#### `get_connection(path=None)`

Opens SQLite with:

- `row_factory = sqlite3.Row` (column access by name),
- `PRAGMA foreign_keys = ON` (SQLite disables foreign keys on every new
  connection by default).

No `check_same_thread=False` is used, so a connection belongs to the thread that
opened it. The UI is single-threaded, so that is fine.

#### `init_db()`

Reads `schema.sql`, executes it, and commits through `connection_scope()`. The
schema uses `CREATE TABLE IF NOT EXISTS` and `CREATE INDEX IF NOT EXISTS`, so
calling it repeatedly is safe. It does **not** migrate existing tables if their
columns change.

#### `connection_scope(conn=None)`

The key transaction helper:

- If a connection is passed in, it yields that connection and returns. The caller
  owns commit/rollback.
- If no connection is passed, it opens one, commits on success, rolls back on
  exception, and always closes it.

This lets repositories be used either standalone (own transaction) or inside a
service workflow (shared transaction).

#### Row helpers

`row_to_dict` and `rows_to_dicts` convert `sqlite3.Row` objects into plain
dictionaries, which are easier for services to consume. They preserve `None`
and use `dict[str, Any]` annotations so callers know the values are row-shaped
data, not model objects.

### 8.2 `db/schema.sql`

Three tables:

```text
donors 1 --- * blood_units * --- 0..1 requests
```

#### `donors`

- `id` primary key.
- `name`, `birth_date`, `weight_kg`, `phone`.
- `blood_type` checked against the eight valid values.
- `weight_kg > 0`.
- `phone` unique.
- `last_donation` nullable.

#### `requests`

- `id` primary key.
- `hospital`, `blood_type`, `units`.
- `urgent` is `0` or `1`.
- `status` is `pending`, `fulfilled`, or `cancelled`; defaults to `pending`.
- `created_at` defaults to SQLite `date('now')`.
- `units > 0`.

#### `blood_units`

- `id` primary key.
- `barcode` unique.
- `donor_id` foreign key to `donors`, `ON DELETE RESTRICT`.
- `blood_type` checked.
- `collected`, `expires`; `expires > collected`.
- `status` is `available`, `issued`, or `expired`; defaults to `available`.
- `request_id` foreign key to `requests`, `ON DELETE SET NULL`.
- `issued_at` set when issued.

Foreign keys matter:

- A donor with units cannot be deleted (`RESTRICT`), which protects history.
- If a request were deleted, issued units would keep their row but lose the
  request link (`SET NULL`).

Dates are stored as `YYYY-MM-DD` text. SQLite has no dedicated date type; ISO
text sorts correctly and works with SQLite’s `date()` functions.

Indexes:

- `idx_requests_queue` on `(status, urgent, created_at)` — supports the urgent-first
  queue.
- `idx_units_valid` on `(status, blood_type, expires)` — supports valid-stock
  queries.
- `idx_units_status`, `idx_units_request` — support status and request lookups.
- `idx_units_donor` on `(donor_id)` — supports donor deletion checks and
  per-donor unit counts. SQLite does not index the child side of a foreign key
  automatically.

### 8.3 Repositories

Repositories speak **dictionaries**, not model objects. Services convert rows
into models. This keeps SQL concerns out of the domain models and keeps the
repositories reusable.

All repositories accept an optional `conn` and use `connection_scope`. When a
service passes its connection, the service commits or rolls back.

#### `db/donors_repo.py`

- `add_donor` — validates via `Donor.validate_registration`, normalizes the
  blood type to canonical uppercase text, inserts, and catches duplicate-phone
  `IntegrityError`.
- `get_donor`, `list_donors`, `search_donors` (name/phone `LIKE`, optional blood
  type), `count_donors`.
- `eligible_donors` — donors whose `last_donation` is `NULL` or at least 90 days
  ago. Age/weight are checked later when a donation is actually recorded.
- `update_donor` — dynamic SQL for supplied fields; validates the phone pattern,
  positive/finite weight, minimum weight (R4), and birth date in the past. It
  relies on the unique `phone` constraint instead of a separate check-then-write
  query, so a duplicate is reported by the same `IntegrityError` path as
  `add_donor`.
- `update_last_donation` — used by the donation workflow.
- `delete_donor` — refuses if units exist, and also catches `IntegrityError`.

#### `db/units_repo.py`

- `insert_unit` — defaults `collected` to today and `expires` to `collected + 35`;
  normalizes the blood type, verifies the donor exists **and** that the unit
  type matches the donor record, generates a barcode if none is supplied,
  validates via `BloodUnit`, inserts, and catches duplicate barcodes.
- `next_unit_number` — scans all barcodes, parses the numeric suffix, and returns
  the highest + 1. Malformed barcodes are ignored. It is not a SQL `MAX`, but the
  dataset is small. A private `_next_unit_number(connection)` variant lets
  `insert_unit` reuse the transaction it already has instead of opening a nested
  connection scope.
- `get_unit`, `get_unit_by_barcode`, `list_units`.
- `valid_units` — `status = 'available'` and `expires >= today`, optional blood
  type, ordered by `collected ASC, id ASC` (oldest first).
- `stock_by_type` — counts valid units grouped by type, with all eight types
  zero-filled.
- `expiring_soon` — available units with `expires` between today and
  `today + days`.
- `mark_expired` — changes available units with `expires < today` to `expired`.
- `mark_issued` — changes one available unit to `issued` with a request ID and
  `issued_at`.

`requests_repo.issue_units` performs its own issuing update inside a single
transaction so it can update the request status atomically; it does not call
`mark_issued`.

#### `db/requests_repo.py`

- `_REQUEST_SELECT` derives `issued_count` with a subquery:

  ```sql
  (SELECT COUNT(*) FROM blood_units
   WHERE request_id = r.id AND status = 'issued') AS issued_count
  ```

  This avoids storing the same count twice. The units table is the source of
  truth, so the request row cannot drift.

- `create_request` — validates via `Request.validate_fields`, normalizes the
  blood type, inserts a pending request.
- `get_request`, `list_requests` — urgent first, then oldest first (R6).
- `issued_count`, `pending_count`.
- `update_status`, `cancel_request` — cancellation only changes the request
  status; already-issued units stay issued. `cancel_request` now refuses a
  missing, fulfilled or already-cancelled request instead of silently doing
  nothing.
- `issue_units` — inside one transaction:
  1. read the requested unit count and current status; refuse anything that is
     not pending,
  2. update each still-available unit to `issued`,
  3. count the total issued for the request,
  4. set `fulfilled` if the total reaches the target, otherwise keep `pending`.

  The status guard is important: without it, issuing against a cancelled or
  fulfilled request could revive it.

### 8.4 `db/reports.py`

- `export_stock_csv` — writes valid stock rows with barcode, type, donor name,
  collection/expiry dates, days left, and status.
- `export_requests_csv` — writes the request queue with needed/issued/remaining
  counts and a yes/no urgent flag.

Both functions accept an optional `conn`. The stock service passes its own
connection so the export reads the same database as the rest of the service;
when `conn` is omitted, the repositories open their own connection.

CSV details:

- `utf-8-sig` adds a BOM so Excel on Windows reads non-ASCII names correctly.
- `newline=""` lets the `csv` module handle line endings correctly.
- Parent directories are created automatically.

`export_requests_csv` currently ignores its `today` argument (`del today`); it is
reserved for future date-filtered reports.

### 8.5 `db/seed.py`

The seed is **destructive**: `reset_db()` deletes the current database file and
recreates the schema. `seed_demo_data()` then opens one connection through
`connection_scope()`, inserts everything, and commits once:

- **8 donors** — Karim, Sara, Nile, Mona, Omar, Hana, Yara, Ziad.
- **35 units** across six blood types.
- **3 requests** demonstrating partial, pending, and fulfilled states.

Intentional demo details:

- **Hana A-** is inserted directly with 48 kg. Registration would reject her
  under R4, but the demo needs an underweight donor to show the rejection when
  someone tries to donate.
- **U-028** is forced to expire in two days so the expiry-warning card has data.
- **General Hospital** has an urgent 3 A+ units request, 2 issued → stays pending.
- **Children’s Hospital** has 2 A+ units requested and issued → fulfilled.
- **City Hospital** has a normal (non-urgent) O- request.

The seed creates units with collection dates spread into the past. Some are
already past expiry; they remain `available` in the table but are excluded by
`valid_units`/`stock_by_type` and can be marked expired by “Remove Expired”.
That is why the seeded stock counts are lower than the 35 inserted units.

The seed is used by the app (first real-mode run or **File → Seed Demo Data**)
and by the tests (via `tests/conftest.py`). The helper functions
`seed_donors`, `seed_units` and `seed_requests` accept the shared connection so
the whole dataset is one transaction. `seed_requests` calls the repository
directly; the old `_create` wrapper that returned unused message data has been
removed.

### 8.6 Transaction ownership

This is the most important database convention to understand:

- A repository function with `conn=None` owns its transaction: commit on success,
  rollback on failure, close.
- A repository function with `conn=<connection>` does **not** commit or close.
  The caller owns the transaction.

Services pass their `self.conn` to repositories so a workflow can span multiple
writes. For example, recording a donation inserts a unit **and** updates the
donor’s `last_donation`; both must succeed or neither should.

```python
try:
    unit_id = units_repo.insert_unit(..., conn=self.conn)
    donors_repo.update_last_donation(..., self.conn)
    self.conn.commit()
except Exception:
    self.conn.rollback()
    raise
```

The service layer wraps that pattern in `services/_transaction.py`, but the
database rule is the same: repositories never commit a caller-owned connection.

State guards are also part of the contract. `cancel_request` and `issue_units`
raise `ValidationError` when a request is missing or not pending, even if a
service already checked; this protects direct repository callers and closes the
gap between a check and the write.

---

## 9. The service layer

Services orchestrate repositories and models. They own commits, build user-facing
messages, and return dictionaries that the UI can display.

Write methods use the private `_transaction.transaction` context manager:

```python
from ._transaction import transaction

with transaction(self.conn):
    repository_write(..., conn=self.conn)
```

It commits on success, rolls back on any exception, and re-raises the original
error. Repositories never commit when they receive a caller-owned connection.

### 9.1 `services/compatibility.py`

`COMPATIBILITY` maps a recipient blood type to compatible donor types in
**preference order**:

```python
"O-":  ["O-"],
"O+":  ["O+", "O-"],
"A-":  ["A-", "O-"],
"A+":  ["A+", "A-", "O+", "O-"],
...
"AB+": ["AB+", "AB-", "A+", "A-", "B+", "B-", "O+", "O-"],
```

The order matters:

- the recipient’s own type comes first,
- safer alternatives follow,
- **O- is last** because it is the universal donor type and should be conserved
  for emergencies.

`compatible_donor_types(recipient)` validates the recipient and returns a copy of
the list. `can_receive(recipient, donor)` validates the donor and checks
membership.

This is a simplified ABO/RhD model; it does not model other antigens or clinical
cross-matching. It is appropriate for the project’s educational scope, not for
real medical decision-making.

### 9.2 `services/donation_service.py`

`DonationService` handles donor coordinator tasks.

Reads:

- `list_donors`, `search_donors`, `get_donor`, `eligible_donors`.

Registration/maintenance:

- `register_donor` — repository validation, commit, return `(id, message)`.
- `update_donor` — checks the donor exists, updates allowed fields, commits.
- `delete_donor` — checks existence, repository refuses if units exist, commits.

All three wrap their write in `transaction`, so a failed insert/update/delete is
rolled back rather than leaving a partial change.

Eligibility:

- `check_eligibility(donor_id, today=None)` — loads the donor once and returns a
  dictionary with `eligible`, `donor`, `days_since_last_donation`,
  `last_donation`, `reasons`, and a user-facing `message`.
- `_eligibility_for(donor, check_date)` is the shared private implementation.
  `donate` uses it with the donor it already loaded, avoiding a duplicate read.

Donation:

- `donate(donor_id, blood_type, today=None, barcode=None)`:
  1. parse the donation date; reject future dates;
  2. load the donor and verify the blood type matches;
  3. check R1/R4 eligibility with the loaded donor;
  4. if ineligible, return `{"eligible": False, ...}` with reasons — this is a
     normal outcome, not an exception;
  5. otherwise insert the unit and update `last_donation` in one transaction;
  6. read the inserted unit inside the transaction, so a missing row rolls the
     whole donation back;
  7. commit, then return the barcode, expiry, message, and any low-stock
     warning.

Why return a dict for ineligibility? The UI wants to show the reasons without
treating it as an unexpected error. Why raise for a wrong blood type or a future
date? Those indicate a caller/data problem, not a normal donor outcome.

### 9.3 `services/stock_service.py`

`StockService` handles laboratory technician tasks.

- `valid_units(today, blood_type)` — model objects, oldest first.
- `stock_by_type(today)` — counts for all eight types.
- `low_stock_alerts(threshold=5, today)` — types at or below the threshold (R8).
- `expiry_warnings(days=3, today)` — units expiring soon.
- `get_board(today)` — one call returning stock, units, low-stock, expiring, and
  a list of warning messages. The stock page and dashboard use this. It fetches
  the stock counts once and reuses them for the low-stock filter.
- `remove_expired(today)` — marks expired units and commits atomically. **It
  marks them expired; it does not delete rows.** The name/message say “removed”
  in the sense of removed from available stock.
- `export_csv(path=None, today)` — writes the stock CSV; default path is
  `exports/stock_YYYY-MM-DD.csv`.
- `export_requests_csv(path=None, today)` — writes the request CSV; default path
  is `exports/requests_YYYY-MM-DD.csv`. `today` currently only selects the
  default filename; the report exports the whole queue. It uses the
  “Requests exported” message template.

Both export methods pass `self.conn` to `db/reports.py`, so they read the same
database as the service instead of relying on the global connection path.

### 9.4 `services/matching_service.py`

`MatchingService` handles hospital nurse tasks.

Compatibility wrappers:

- `compatible_donor_types`, `can_receive` — delegate to `compatibility.py`.

Request queue:

- `create_request(hospital, blood_type, units, urgent=False)` — validates, commits
  atomically, and returns `(id, message, warnings)`; urgent requests get a
  “Marked urgent” note.
- `list_requests(status=None)` — urgent first, then oldest first (R6).
- `get_request` — raises `ValidationError` if missing.
- `cancel(request_id)` — only pending requests; issued units stay issued. The
  status update is transactional and the result uses the `REQUEST_CANCELLED`
  template.

Matching:

- `find_matches(blood_type, today)` — walks the compatibility list in preference
  order. For each compatible donor type, it asks the repository for valid units
  (oldest first within that type). Exact type appears before alternatives; O- is
  last.
- `suggest(request_id, today)` — proposes up to `remaining` units, adds notes for
  compatible-but-not-exact types, and warns when fewer than needed are available.
  `_suggest_for(request, due_date)` is the shared private implementation, so
  `issue` can reuse the request it already loaded.
- `issue(request_id, today)`:
  1. ensure the request is pending;
  2. get the suggestion;
  3. if no units, return `{"success": False, ...}`;
  4. issue the proposed units and reload the request inside one transaction;
  5. if no unit was actually issued (units disappeared between suggestion and
     issuing), return `{"success": False, ...}`;
  6. return success, counts, status, message, and warnings;
  7. if partially fulfilled, the request stays `pending` and a warning is added;
  8. if fulfilled, the message uses `REQUEST_FULFILLED` plus
     `OLDEST_UNIT_ISSUED`.

**FEFO nuance:** the implementation is not a single global “oldest unit across
all compatible types” sort. It is **compatibility preference first**, then
oldest-first **within each compatible type**. That is intentional: the exact
blood type is preferred before alternatives, and O- is conserved.

### 9.5 Why services return dictionaries

The UI needs more than a model object:

- a user-facing message,
- warnings (low stock, partial issue, expiry),
- success/failure flags,
- counts and status.

Returning a dictionary keeps the UI simple and avoids putting dialog text in
models or repositories. Expected outcomes (ineligible donor, no compatible
units, partial issue) are represented as data; unexpected failures raise
`ValidationError` or another exception.

---

## 10. The UI layer

### 10.1 `ui/app.py`

`LifeLinkApp` is the main window and composition root.

Startup sequence:

1. Create the root window (`1200x750`, minimum `1080x700`).
2. Window controls use the **native main-window properties**, not custom
   buttons: the operating system's title bar provides the classic
   minimize / maximize / close buttons. The window is resizable
   (`root.resizable(True, True)`, minimum `1080x700`) so maximize works, and
   every page fills the window with ``fill="both", expand=True`` so content
   auto-resizes to the available area (including full-screen).
3. True **full-screen** uses the ``-fullscreen`` window attribute, toggled
   with **F11** (also **View → Full Screen**) and exited with **Escape**.
4. Set `db_path = <repo>/blood_bank.db`.
5. Start with `use_mocks = True`.
6. `_init_services()` creates either mock or real services.
7. Configure the ttk theme.
8. Build the sidebar, top bar, content area, and pages.
9. Create the menu.
10. Show the dashboard, refresh all pages, update the mode label.

Real mode:

```python
needs_seed = not db_path.exists() or db_path.stat().st_size == 0
if needs_seed:
    seed_demo_data(db_path)
else:
    init_db()
conn = get_connection()
self.donation_svc = DonationService(conn)
self.stock_svc = StockService(conn)
self.matching_svc = MatchingService(conn)
```

Mock mode creates the three mock services and wires them to **shared repositories**:

```python
donation = MockDonationService()
self.stock_svc = MockStockService(donation.units_repo)
self.matching_svc = MockMatchingService(
    donation.units_repo,
    donation.requests_repo,
)
```

Sharing repositories is what makes a mock donation immediately visible on the
stock and request pages.

Navigation:

- `show_page(name)` hides all pages, shows the selected one, highlights the nav
  button, updates the window title, and calls the page’s `refresh()`.
- `refresh_all()` refreshes every page after a data-changing action.

Mode switching:

- The top-bar checkbox and **View → Mock Services** both call `toggle_mocks`.
- If switching to real mode fails (for example, a corrupt database), the app
  falls back to mock mode and shows an error.

Demo seeding:

- **File → Seed Demo Data** calls `seed_demo_data(self.db_path)`.
- In real mode it reinitializes services and refreshes.
- In mock mode it still writes the real database file, but the visible mock data
  is not replaced; the mock services keep their in-memory state.

### 10.2 `ui/theme.py`

Centralizes the modern visual design (flat slate surfaces, brand-red accents,
white cards with hairline borders and soft simulated shadows):

- the colour palette (`BG`, `SURFACE`/`WHITE`, `RED`, `DARK_RED`, `TEXT`,
  `MUTED`, `GREEN`, `AMBER`, `BLUE`, `BORDER`, `SOFT_RED`, `SHADOW`) plus the
  dark sidebar tokens (`SIDEBAR`, `SIDEBAR_HOVER`, `SIDEBAR_TEXT`,
  `SIDEBAR_MUTED`),
- the font family (`Segoe UI`; tkinter substitutes if unavailable),
- `BLOOD_TYPES = list(BLOOD_TYPE_VALUES)` for comboboxes,
- ttk style configuration (`clam` theme, combobox padding, slate Treeview
  headings with a soft-red selection, styled scrollbars),
- reusable widgets: `page_title`, `card` (border + offset shadow),
  `primary_button` / `secondary_button` (flat, with hover feedback),
  `form_label`, `form_entry` (hairline border, red focus ring),
  `blood_combobox`, and `create_scrollable_treeview` (auto-stretching,
  non-manually-resizable columns plus a vertical scrollbar).

Why centralize? Every page gets consistent spacing, colours, and widget behaviour.
Changing the palette or font happens in one file.

### 10.3 `ui/feedback.py`

Thin wrappers around `tkinter.messagebox`:

- `show_info`, `show_warning`, `show_error`.

`run_action(action, refresh=None)` is a generic helper that:

- catches `ValidationError` and shows the message,
- catches unexpected exceptions and shows a generic error,
- displays `message` and `warnings` from a returned dictionary,
- optionally calls a refresh function.

It is currently available but not used by the pages; the pages generally call
services directly and use the individual `show_*` functions. It is a useful
pattern for reducing repeated try/except code in future.

### 10.4 `ui/date_input.py`

A custom `DateInput` widget with three comboboxes: day, month, year.

Why not a single text field? Users should not have to remember `YYYY-MM-DD`.
The widget also prevents impossible dates:

- `_refresh_days()` limits the day list to the selected month’s length using
  `calendar.monthrange`.
- `_update_hint()` shows the computed age and whether it fits the donor rules
  (18–65), with red/green feedback.
- `get_date()` returns `None` when all fields are empty, raises `ValueError` for
  partial/invalid input, and validates the year range (1900–current year).
- `get_iso()` returns `YYYY-MM-DD` or an empty string.
- `clear()` resets the fields and hint.

`first_year`/`last_year` control the year dropdown; by default it runs from the
current year back 100 years.

### 10.5 Pages

| Page | What it does | Service calls |
| ---- | ------------ | ------------- |
| `DashboardPage` | Read-only counters, blood-group overview, low-stock/expiry cards. | `donation_svc.list_donors`, `matching_svc.list_requests`, `stock_svc.stock_by_type`, `low_stock_alerts`, `expiry_warnings` |
| `RegisterPage` | Donor registration form with `DateInput`. | `donation_svc.register_donor` |
| `DonorsPage` | Searchable donor table; check eligibility, record donation, update phone, delete. | `donation_svc.list_donors`, `search_donors`, `check_eligibility`, `donate`, `update_donor`, `delete_donor` |
| `StockPage` | Stock cards, unit table, add unit, remove expired, export CSV. | `stock_svc.get_board`, `remove_expired`, `export_csv`; `donation_svc.get_donor`, `donate` |
| `RequestsPage` | Request form, request table, suggestion table, create/suggest/issue/cancel. | `matching_svc.list_requests`, `create_request`, `suggest`, `issue`, `cancel` |

UI conventions:

- Pages subclass `tk.Frame` and receive the app instance.
- `refresh()` reloads page data; `app.refresh_all()` refreshes every page after a
  change.
- Window controls are the **native main-window properties**: the OS title bar
  supplies minimize / maximize / close (the window is resizable, minimum
  `1080x700`), pages fill the available area with
  ``fill="both", expand=True`` so content auto-resizes, and true full-screen
  uses the ``-fullscreen`` attribute (F11 toggles, Escape exits; also
  **View → Full Screen**). No custom window-control buttons are drawn.
- Treeview columns use ``stretch=True`` so they auto-size to share available
  space, and manual column-divider resizing is disabled
  (``configure_treeview_columns`` in ``ui/theme.py``); tables are built with
  ``create_scrollable_treeview`` so they always include a vertical scrollbar.
  Table values are strings; services/repositories accept numeric strings
  because SQLite applies numeric affinity.
- Visual style is modern and flat: dark slate sidebar with a brand-red active
  nav pill and accent bar, white top bar with a mode status pill, shadowed
  white cards, accent-striped stat/stock cards, and a dark dashboard hero.
  All colours and widget behaviour live in ``ui/theme.py``; pages only compose
  the shared helpers.
- Expected errors are shown with `show_error(str(exc))`; unexpected errors are
  caught by defensive guards so the window does not crash.
- The UI is single-threaded. Long operations block the window; the dataset is
  small enough that this is acceptable.

### 10.6 `ui/mock_services.py`

This file mirrors the real architecture in memory:

- `MockDonorsRepo`, `MockUnitsRepo`, `MockRequestsRepo` — dictionary-backed
  repositories.
- `MockDonationService`, `MockStockService`, `MockMatchingService` — services
  with the same UI-facing methods and return shapes as the real services.

Why it exists:

- Instant demo with no database setup.
- UI previews and screenshots.
- Parity tests (`tests/test_mock_services.py`) verify that mock behaviour follows
  the same rules.

Differences from real mode:

- Data lives in dictionaries, not SQLite; there are no transactions.
- `TODAY = date.today()` is captured at import time.
- Mock dataset is smaller: 2 donors, 4 units, 2 requests.
- Mock `export_csv` writes with `csv`/`os` directly.
- Mock issuing increments `request.issued_count` directly; the real repository
  derives the count from units.
- Mock services cover the UI-facing subset; for example, `MockStockService`
  does not implement `export_requests_csv`.

The shared repositories are important: `MockDonationService`, `MockStockService`,
and `MockMatchingService` must receive the same `units_repo`/`requests_repo`
instances so a donation appears in stock and matching immediately.

### 10.7 Why tkinter?

- It is in the standard library; no extra dependency.
- It is enough for forms, tables, dialogs, and a sidebar.
- It works on Windows, macOS, and Linux (with `python3-tk` on Debian/Ubuntu).
- The trade-off is a simpler visual style and a single-threaded event loop. For a
  small desktop CRUD app, that is a reasonable trade.

---

## 11. End-to-end workflows

### 11.1 Startup

```text
python -m blood_bank
  -> __main__.main()
  -> tk.Tk()
  -> LifeLinkApp(root)
     -> use_mocks = True
     -> create mock services (shared repos)
     -> configure theme
     -> build sidebar/topbar/pages
     -> show dashboard
     -> refresh all pages
     -> root.mainloop()
```

### 11.2 Switch to real SQLite

```text
User unticks "Mock Services"
  -> app.toggle_mocks()
  -> use_mocks = False
  -> _init_services()
     -> set_db_path(<repo>/blood_bank.db)
     -> if missing/empty: seed_demo_data()
        else: init_db()
     -> get_connection()
     -> DonationService(conn), StockService(conn), MatchingService(conn)
  -> refresh_all()
```

If anything fails, the app restores mock mode and shows an error.

### 11.3 Register a donor

```text
RegisterPage.register()
  -> read name/phone/weight/blood type/date
  -> validate form basics (name, numeric weight, date selected)
  -> donation_svc.register_donor(...)
     -> donors_repo.add_donor(...)
        -> Donor.validate_registration(...)
        -> INSERT INTO donors
        -> commit
  -> show info dialog
  -> reset form
  -> app.refresh_all()
  -> app.show_page("donors")
```

### 11.4 Record a donation

```text
DonorsPage.record_donation()
  -> donation_svc.donate(donor_id, blood_type)
     -> parse date; reject future
     -> get donor; verify blood type
     -> check R1/R4 eligibility
     -> if ineligible: return {"eligible": False, "reasons": [...]}
     -> insert blood unit (expiry = collected + 35)
     -> update donor.last_donation
     -> commit (or rollback)
     -> return barcode, expiry, message, warnings
  -> show info + warnings
  -> app.refresh_all()
```

### 11.5 Stock and expiry

```text
StockPage.refresh()
  -> stock_svc.get_board()
     -> stock_by_type()          # valid counts for all eight types
     -> low_stock_alerts()       # <= 5
     -> expiry_warnings()        # <= 3 days
     -> valid_units()            # oldest first
  -> update cards, alerts, table
```

“Remove Expired” calls `stock_svc.remove_expired()`, which runs:

```sql
UPDATE blood_units
SET status = 'expired'
WHERE status = 'available' AND expires < today
```

It marks rows; it does not delete them.

### 11.6 Create and fulfil a request

```text
RequestsPage.create_request()
  -> matching_svc.create_request(hospital, blood_type, units, urgent)
     -> requests_repo.create_request(...)
        -> Request.validate_fields(...)
        -> INSERT INTO requests (status='pending')
        -> commit
     -> return (id, message, warnings)

RequestsPage.suggest_units()
  -> matching_svc.suggest(request_id)
     -> find_matches(request.blood_type)
        -> for each compatible donor type in preference order:
             valid_units(...)  # oldest first within type
     -> propose up to request.remaining
     -> notes/warnings if insufficient or compatible-but-not-exact

RequestsPage.issue_units()
  -> matching_svc.issue(request_id)
     -> ensure pending
     -> suggest()
     -> requests_repo.issue_units(...)
        -> UPDATE blood_units SET status='issued', request_id=?, issued_at=date('now')
           WHERE id=? AND status='available'
        -> recount issued units
        -> set request status fulfilled if total >= requested, else pending
        -> commit
     -> return success/counts/status/message/warnings
```

Partial fulfilment: if only some units are available, they are issued, the
request stays `pending`, and the UI shows “Issued X of Y units. Request stays
pending.”

Cancellation: only pending requests can be cancelled. Units already issued stay
issued; they are not returned to stock.

### 11.7 Seed demo data

```text
File → Seed Demo Data
  -> seed_demo_data(<repo>/blood_bank.db)
     -> reset_db(): delete file, init schema
     -> seed_donors(): 8 donors (Hana inserted directly at 48 kg)
     -> seed_units(): 35 units, U-028 near expiry
     -> seed_requests(): partial/pending/fulfilled examples
     -> commit
  -> if real mode: reinitialize services
  -> refresh_all()
```

In mock mode, this seeds the real file but does not replace the visible mock data.

---

## 12. Business rules

| Rule | Meaning | Where it lives |
| ---- | ------- | -------------- |
| **R1** | A donor may donate again only after 90 days. | `Rules.MINIMUM_TIME_INTERVAL_BETWEEN_DONATIONS_IN_DAYS`; `Donor.ineligibility_reasons`; `donors_repo.eligible_donors`. |
| **R2** | Blood units expire 35 days after collection. | `Rules.BLOOD_SHELF_LIFE_IN_DAYS`; `BloodUnit.new`; `units_repo.insert_unit`; `db/seed.py`. |
| **R3** | ABO/RhD compatibility determines which units may be issued. | `services/compatibility.py`; `MatchingService.find_matches` / `suggest` / `issue`. |
| **R4** | Donors must be 18–65 years old and weigh at least 50 kg. | `Rules.LESS_AGE_IN_YEARS`, `MAX_AGE_IN_YEARS`, `LESS_DONOR_WEIGHT_IN_KG`; `Donor.validate_registration`, `Donor.ineligibility_reasons`. |
| **R5** | Oldest compatible units are issued first (FEFO). | `units_repo.valid_units` orders by `collected ASC, id ASC`; `MatchingService.find_matches` walks compatibility preference order. |
| **R6** | Urgent requests are prioritised in the queue. | `requests_repo.list_requests` orders by `urgent DESC, created_at ASC, id ASC`. |
| **R8** | Stock at or below 5 units raises a low-stock alert. | `Rules.LOW_STOCK_THRESHOLD`; `StockService.low_stock_alerts`; dashboard/stock UI. |

The README uses R1–R6 and R8; there is no R7 in the current documentation or
code. `R5` is implemented as **preference order first, oldest-first within each
compatible type**, not as one global oldest-first sort.

Additional behaviour:

- **Partial fulfilment** — issue available units, keep the request pending.
- **Cancellation** — only pending requests; issued units stay issued.
- **Expiry** — a unit is valid on its expiry date; it expires the next day.
- **Low stock** — `<= 5` (not `< 5`).
- **Expiry warning** — units with 0–3 days left, inclusive.

---

## 13. Data model

```text
donors
  id (PK)
  name
  blood_type
  birth_date
  weight_kg
  phone (unique)
  last_donation
       |
       | 1-to-many (RESTRICT)
       v
blood_units
  id (PK)
  barcode (unique)
  donor_id (FK -> donors.id)
  blood_type
  collected
  expires
  status (available | issued | expired)
  request_id (FK -> requests.id, nullable, SET NULL)
  issued_at
       ^
       | 0..1-to-many
       |
requests
  id (PK)
  hospital
  blood_type
  units
  urgent
  status (pending | fulfilled | cancelled)
  created_at
```

`requests.issued_count` is **not stored** in the schema. It is derived by counting
`blood_units` with `status = 'issued'` and the matching `request_id`. This is a
deliberate normalization choice: units are the source of truth, so the count
cannot drift.

---

## 14. Testing

### 14.1 Fixtures

`tests/conftest.py`:

- `db_path` — creates a temporary database under `tmp_path`, points the global
  DB path at it, and seeds the demo data.
- `conn` — opens a connection to that database and closes it after the test.
- `donation`, `stock`, `matching` — service instances sharing the connection.

Because the DB is temporary, tests never touch the real `blood_bank.db`.

### 14.2 Test files

- `tests/test_core_and_models.py` — date parsing, blood-type validation, rule
  values, message rendering, donor eligibility, unit expiry, invalid input.
- `tests/test_services.py` — compatibility table, donor registration/donation,
  stock counts, expiry cleanup, stock/request CSV export, request ordering,
  suggestion, full/partial issuing, the no-units-issued guard, cancellation,
  validation errors.
- `tests/test_mock_services.py` — mock dataset counts, mock eligibility, shared
  state between mock donation/stock/matching, mock CSV export, mock expiry
  cleanup.

### 14.3 Why tests use `today` parameters

Many service methods accept `today=None`. Passing a fixed date makes time-based
rules deterministic:

```python
stock.remove_expired(today=future_date)
donation.donate(1, "O-", today=date.today())
```

Without this, tests would depend on the real clock and could fail around
midnight or on different dates.

### 14.4 What is not tested

There are no automated UI tests (tkinter windows are not created in tests).
The UI is verified indirectly by importing the package and by manual use. If you
change a page, run the app and exercise the flow.

---

## 15. Design principles and patterns

1. **Layered architecture** — dependencies point downward; business rules stay
   out of the UI and SQL.
2. **Repository pattern** — SQL lives in `db/*_repo.py`; repositories return
   dictionaries; services convert to models.
3. **Service layer** — workflows and transaction boundaries live in
   `services/*_service.py`, not in widgets or repositories.
4. **Rich domain models** — `Donor`, `BloodUnit`, and `Request` validate their own
   fields and expose derived state.
5. **Single expected exception** — `ValidationError` for user/data errors; the UI
   handles it in one place.
6. **Central message catalogue** — wording lives in `core/messages.py`, grouped by
   severity.
7. **Mock/real parity** — both service implementations expose the same UI-facing
   methods and return shapes, so the UI is mode-agnostic.
8. **Dependency injection** — services accept an optional connection; repositories
   accept an optional connection. Tests inject a temporary DB; the app injects a
   long-lived connection.
9. **Time injection** — service methods accept `today` for deterministic tests.
10. **Explicit SQL** — no ORM; queries are readable and the schema is visible in
    `db/schema.sql`.
11. **Immutable constants** — blood types and hospital names are tuples; enum
    members are constants.
12. **Public package APIs** — `__init__.py` files define `__all__`; import from
    package roots rather than internal modules.

---

## 16. Gotchas, limitations, and things an agent might miss

- **The app starts in mock mode.** If you expect to see SQLite data on launch,
  you need to switch to real mode. `use_mocks = True` in `ui/app.py`.
- **Seeding is destructive.** `seed_demo_data()` deletes and recreates the
  database. Do not run it against data you want to keep.
- **Seeding in mock mode writes the real DB but does not change the visible mock
  data.** The mock services keep their in-memory state.
- **`DB_PATH` is global.** `set_db_path()` mutates module state; tests rely on it.
  It is not thread-safe.
- **Real service connections are long-lived.** `DonationService(conn)` etc. keep
  the connection open; there is no explicit `close()` in the service. The app is
  single-window and single-threaded.
- **`remove_expired` marks rows, not deletes them.** The message says “removed”,
  but the row remains with `status = 'expired'`.
- **Expiry is inclusive.** A unit with `expires == today` is valid. It becomes
  expired when `expires < today`.
- **FEFO is per compatible type.** `find_matches` walks compatibility preference
  order and orders by collection date within each type. It is not a global
  oldest-first sort across all compatible types.
- **Partial-issue wording differs.** `suggest` reports the remaining need;
  `issue`’s partial warning uses the total requested units. Check which number a
  message is using before changing it.
- **`issued_at` uses SQLite `date('now')`,** not the injected `today` argument.
  Tests that pass a historical date may still see today’s `issued_at`.
- **`Request.MAX_UNITS = 20`** is an application cap not listed in the README’s
  business-rules table.
- **`HOSPITALS`, `UserRole`, `run_action`, and `PHONE_TOO_SHORT` are currently
  unused.** They are reserved vocabulary or helpers; do not assume they are
  wired into the UI.
- **`BLOOD_TYPES` is a compatibility alias** for `BLOOD_TYPE_VALUES`. New code
  should prefer `BLOOD_TYPE_VALUES`.
- **`next_unit_number` scans all barcodes** instead of using SQL `MAX`. Fine for
  the small dataset; consider a query if the table grows. Malformed barcodes are
  ignored so one bad row cannot break the sequence.
- **Repository writes normalize blood types.** `add_donor`, `insert_unit` and
  `create_request` store the canonical uppercase value from `validate_blood_type`,
  so `"o-"` becomes `"O-"` before it reaches SQLite’s `CHECK` constraint.
- **`insert_unit` enforces donor/unit blood-type consistency.** It checks the
  donor row before inserting; a mismatch raises `ValidationError` instead of
  relying on the service caller.
- **Request state changes are guarded at the repository level.**
  `cancel_request` and `issue_units` refuse a missing, fulfilled or cancelled
  request. The service also checks, but the repository guard protects direct
  callers and races.
- **`export_requests_csv` ignores its `today` argument** for filtering; the date
  only selects the default filename. It exports the whole queue and uses the
  `REQUESTS_EXPORTED` message.
- **Schema changes need a migration or a reseed.** `init_db()` uses
  `CREATE TABLE IF NOT EXISTS`; it will not add columns to an existing table.
  New indexes are safe because they use `CREATE INDEX IF NOT EXISTS`; the
  `idx_units_donor` index was added for donor deletion/count queries.
- **SQLite foreign keys are off by default.** `get_connection()` enables them per
  connection; do not remove that pragma.
- **`BloodUnit` date invariant is enforced by both setters.** The constructor
  assigns `collected` before `expires`; re-assigning either date later is also
  checked.
- **`BloodUnit.from_dict` auto-marks expired units in memory** but does not write
  the status back to the database.
- **Donor names allow Unicode letters but not digits.** Phone numbers must be at
  least nine digits with no spaces or `+`.
- **The UI is single-threaded and blocking.** Long operations freeze the window;
  the current dataset is small.
- **No authentication or role enforcement.** `UserRole` exists but no login or
  permission checks are implemented.
- **Not a medical device.** The compatibility table is a simplified educational
  ABO/RhD model, not clinical cross-matching.
- **README gap:** the README business-rules table lists R1–R6 and R8, with no R7.
  The code follows the same numbering.
- **`README` project layout omits `ui/date_input.py`.** The file exists and is used
  by the registration form.

---

## 17. Reading guide

If you are new to the codebase, read in this order:

1. `core/constants.py` — learn the vocabulary and rules.
2. `models/donor.py`, `models/blood_unit.py`, `models/request.py` — learn the
   invariants.
3. `db/schema.sql` and `db/connection.py` — learn the storage model and
   transaction convention.
4. `db/*_repo.py` — see the actual queries.
5. `services/*_service.py` — see the workflows.
6. `ui/app.py` and one page (for example `ui/register_page.py`) — see how the UI
   wires to services.
7. `ui/mock_services.py` — see the in-memory mirror.
8. `tests/` — see the expected behavior.

Common change recipes:

- **Change a business limit** (for example, 90 days): update `core/constants.py`,
  then search for the rule in models/services/tests and update the tests.
- **Change a message**: edit `core/messages.py`; do not hardcode a new string in a
  page or service.
- **Add a request field**: update `models/request.py`, `db/schema.sql`,
  `db/requests_repo.py`, `services/matching_service.py`, the UI, and tests. Because
  there are no migrations, delete/reseed the demo DB or add a migration.
- **Add a page**: create `ui/<name>_page.py` with a `tk.Frame` subclass and
  `refresh()`, then register it in `ui/app.py` (`_build_layout`, nav, menu).
- **Add a service method**: put the workflow in `services/`, call repositories
  with the shared `self.conn`, wrap writes in `_transaction.transaction`, return
  a result dictionary, and add a test. Mirror the method in
  `ui/mock_services.py` if the UI should work in mock mode.

---

## 18. Glossary

| Term | Meaning |
| ---- | ------- |
| **ABO/RhD** | The blood-group system used for compatibility (`A`, `B`, `AB`, `O` with `+`/`-` RhD). |
| **Compatibility** | Which donor blood types a recipient can receive. |
| **FEFO** | First Expired, First Out — issue the oldest compatible units first. |
| **Repository** | A module that owns SQL for one table/area and returns dictionaries. |
| **Service** | A module that orchestrates a workflow, owns transactions, and returns UI-friendly results. |
| **Model** | A domain object (`Donor`, `BloodUnit`, `Request`) that validates its fields. |
| **Mock mode** | In-memory services used for demos and UI previews. |
| **Real mode** | SQLite-backed services. |
| **Seed** | The demo dataset inserted by `db/seed.py`. |
| **Transaction** | A group of writes that must all succeed or all roll back. |
| **Foreign key** | A database constraint linking a row to another table. |
| **Check constraint** | A database rule such as `units > 0` or a valid blood type. |
| **`StrEnum`** | A string-backed enum whose members are real strings. |
| **`IntEnum`** | A numeric enum whose members behave like integers. |
| **`ValidationError`** | The app’s single expected-failure exception, with an optional field name. |
| **Partial fulfilment** | Issuing fewer units than requested; the request stays pending. |
| **Low stock** | Stock at or below 5 units for a blood type. |
| **Expiry warning** | A unit expiring within 3 days (inclusive). |
