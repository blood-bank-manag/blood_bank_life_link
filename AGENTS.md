# AGENTS.md (LifeLink / blood_bank)

## Project snapshot
- Python 3.11+ desktop app (`tkinter` + SQLite). Package is `src/blood_bank` (not `blood_bank_life_link`).
- Dependency/runtime manager: `uv` (`pyproject.toml`, `uv.lock`). Install dev env with `uv sync`.
- No CI/workflow or existing agent-rule files were found; `README.md` and `pyproject.toml` are the main executable/prose sources.

## Commands (use these)
- Run app: `uv run python -m blood_bank` (or `uv run lifelink` / `uv run blood-bank`).
- Seed/reset demo DB: `uv run python -m blood_bank.db.seed` (also UI: File → Seed Demo Data).
- Tests: `uv run pytest` (configured with `testpaths=tests`, `pythonpath=src`).
- Single test: `uv run pytest tests/test_donation.py -k test_name` (or a specific file/test node).
- Lint/format: `uv run ruff check src tests` and `uv run ruff format src tests`.
- Quick compile check: `uv run python -m compileall -q src`.
- Ruff is configured in `pyproject.toml` (`line-length=100`, `target-version=py311`, rules `E,F,I,UP,B`, `E501` ignored).

## Architecture / boundaries (read before editing)
- Layering is strict and matters: `core/` (constants/messages/exceptions) -> `models/` + `db/` -> `services/` -> `ui/`. Keep business rules out of UI/widgets.
- Entry point: `src/blood_bank/__main__.py` -> `ui.app.LifeLinkApp`.
- Real persistence: SQLite schema in `db/schema.sql`; connection helpers in `db/connection.py`.
  - Default DB path is repo-root `blood_bank.db` (`PROJECT_ROOT = parents[3]` from `db/connection.py`).
  - `get_connection()` enables `PRAGMA foreign_keys = ON` per connection.
  - Repos accept optional `conn` and use `connection_scope`: if `conn` is passed, caller owns commit/rollback; if not, repo scopes its own transaction.
- Real services (`services/*_service.py`) own commit/rollback and orchestrate multi-step workflows (e.g., donation inserts unit + updates donor last_donation atomically).
- UI can switch Mock vs Real services at runtime (`ui/app.py` toggle / menu). Mock services in `ui/mock_services.py` must mirror real service method names/return shapes and use model objects.
- UI pages live in `ui/*_page.py`; shared styling in `ui/theme.py`, dialogs/errors in `ui/feedback.py`. App calls `refresh()` on pages; after data changes use the app refresh flow.

## Domain/testing gotchas
- Business rules are encoded in `core/constants.py` and enforced in models/services/repos (R1 90-day interval, R2 35-day shelf life, R4 age 18-65/>=50kg, R5 oldest-first FEFO, R6 urgent-first queue, R8 low-stock threshold 5).
- User-facing text is centralized in `core/messages.py`; prefer existing templates/messages and `ValidationError` over ad-hoc strings.
- Seed data (`db/seed.py`) is intentionally crafted for demos: Hana A- is inserted directly (48kg) to exercise R4 rejection; U-028 is forced near-expiry; requests demonstrate partial/pending/fulfilled cases. Don’t “fix” these unless the demo/tests are updated deliberately.
- Tests use `tests/conftest.py` fixtures that point DB to a temp path (`set_db_path`) and seed demo data; service fixtures receive that connection. When changing behavior, update/add tests under `tests/`.
- `reports.export_*` writes CSV files (default `exports/`); keep paths/return values consistent with service/UI expectations.
