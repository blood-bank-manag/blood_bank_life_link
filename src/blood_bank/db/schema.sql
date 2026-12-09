-- ============================================================
-- schema.sql  |  LifeLink Blood Bank Manager
-- Tables: donors, requests, blood_units
--
-- Dates are stored as YYYY-MM-DD text. SQLite has no dedicated
-- date type; ISO text sorts correctly and works with date().
-- Foreign keys are enabled in db/connection.py on every connection.
-- ============================================================

-- ---------- 1) donors ----------
-- One row per person. Eligibility is not stored: it is derived from
-- birth_date, weight_kg and last_donation by the Donor model.
CREATE TABLE IF NOT EXISTS donors (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT    NOT NULL,
    blood_type    TEXT    NOT NULL
                  CHECK (blood_type IN ('A+','A-','B+','B-','AB+','AB-','O+','O-')),
    birth_date    TEXT    NOT NULL,
    weight_kg     REAL    NOT NULL CHECK (weight_kg > 0),
    phone         TEXT    NOT NULL UNIQUE,
    last_donation TEXT
);

-- ---------- 2) requests ----------
-- issued_count is intentionally not stored here. It is derived from the
-- blood_units linked to the request, so the two cannot drift apart.
CREATE TABLE IF NOT EXISTS requests (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    hospital   TEXT    NOT NULL,
    blood_type TEXT    NOT NULL
               CHECK (blood_type IN ('A+','A-','B+','B-','AB+','AB-','O+','O-')),
    units      INTEGER NOT NULL CHECK (units > 0),
    urgent     INTEGER NOT NULL DEFAULT 0 CHECK (urgent IN (0, 1)),
    status     TEXT    NOT NULL DEFAULT 'pending'
               CHECK (status IN ('pending', 'fulfilled', 'cancelled')),
    created_at TEXT    NOT NULL DEFAULT (date('now'))
);

-- ---------- 3) blood_units ----------
-- Lifecycle: available -> issued (linked to a request) or expired.
-- Expired and issued rows stay in the table for history.
CREATE TABLE IF NOT EXISTS blood_units (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    barcode    TEXT    NOT NULL UNIQUE,
    donor_id   INTEGER NOT NULL,
    blood_type TEXT    NOT NULL
               CHECK (blood_type IN ('A+','A-','B+','B-','AB+','AB-','O+','O-')),
    collected  TEXT    NOT NULL,
    expires    TEXT    NOT NULL CHECK (expires > collected),
    status     TEXT    NOT NULL DEFAULT 'available'
               CHECK (status IN ('available', 'issued', 'expired')),
    request_id INTEGER,
    issued_at  TEXT,
    FOREIGN KEY (donor_id)   REFERENCES donors(id) ON DELETE RESTRICT,
    FOREIGN KEY (request_id) REFERENCES requests(id) ON DELETE SET NULL
);

-- ---------- Indexes ----------
-- Queue ordering: urgent first, then oldest first (R6).
CREATE INDEX IF NOT EXISTS idx_requests_queue
    ON requests (status, urgent, created_at);

-- Valid-stock and expiry queries filter by status and blood type.
CREATE INDEX IF NOT EXISTS idx_units_valid
    ON blood_units (status, blood_type, expires);

CREATE INDEX IF NOT EXISTS idx_units_status
    ON blood_units (status);

CREATE INDEX IF NOT EXISTS idx_units_request
    ON blood_units (request_id);

-- Supports donor deletion checks and per-donor unit counts. SQLite does not
-- create an index automatically for the child side of a foreign key.
CREATE INDEX IF NOT EXISTS idx_units_donor
    ON blood_units (donor_id);
