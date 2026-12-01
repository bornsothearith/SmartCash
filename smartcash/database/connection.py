"""Database connection: PostgreSQL when DATABASE_URL is set, else local SQLite.

- PostgreSQL (SCG-35): hosted database, data survives app restarts. Tables come
  from migrations/*.sql (see smartcash/database/postgres.py).
- SQLite: local file data/smartcash.db for development and tests
  (never on GitHub). Tables are created below.
"""
import sqlite3

from smartcash import config, rates

TABLES = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,              -- scrypt hash, never the password
    failed_logins INTEGER NOT NULL DEFAULT 0,
    locked_until TEXT,                        -- set after too many wrong passwords
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    tx_date TEXT NOT NULL,
    tx_type TEXT NOT NULL CHECK (tx_type IN ('expense', 'income')),
    amount REAL NOT NULL CHECK (amount > 0),
    currency TEXT NOT NULL CHECK (currency IN ('USD', 'KHR')),
    category TEXT NOT NULL,
    payment_method TEXT NOT NULL,
    note TEXT DEFAULT '',
    is_demo INTEGER DEFAULT 0,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS exchange_rates (
    rate_date TEXT PRIMARY KEY,
    khr_per_usd REAL NOT NULL CHECK (khr_per_usd > 0),
    source TEXT NOT NULL,
    is_filled INTEGER NOT NULL DEFAULT 0 CHECK (is_filled IN (0, 1))
);
"""

IMPORT_TABLES = """
CREATE TABLE IF NOT EXISTS diary_raw (
    id TEXT PRIMARY KEY,
    batch_id TEXT NOT NULL,
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    row_number INTEGER NOT NULL,
    payload TEXT NOT NULL,
    status TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT ''
);
"""

IMPORT_KEYS = """
CREATE TABLE IF NOT EXISTS diary_import_keys (
    fingerprint TEXT PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE
);
"""

CONSENT_TABLE = """
CREATE TABLE IF NOT EXISTS diary_consents (
    user_id BIGINT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    policy_version TEXT NOT NULL,
    consented_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    withdrawn_at TEXT
);
"""

BUDGETS_TABLE = """
CREATE TABLE IF NOT EXISTS budgets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    month TEXT NOT NULL,                      -- e.g. 2026-11 (SCG-56)
    category TEXT NOT NULL,
    limit_usd REAL NOT NULL CHECK (limit_usd > 0),
    UNIQUE (user_id, month, category)
);
"""

USER_SETTINGS_TABLE = """
CREATE TABLE IF NOT EXISTS user_settings (
    user_id BIGINT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,   -- SCG-158 (009)
    default_currency TEXT NOT NULL DEFAULT 'USD' CHECK (default_currency IN ('USD', 'KHR')),
    favourite_categories TEXT NOT NULL DEFAULT '',
    setup_done INTEGER NOT NULL DEFAULT 0 CHECK (setup_done IN (0, 1))
);
"""

DELETION_LOG_TABLE = """
CREATE TABLE IF NOT EXISTS deletion_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,      -- SCG-159 (same as migrations/010_deletion_log.sql)
    reference TEXT NOT NULL UNIQUE,
    deleted_at TEXT NOT NULL,
    rows_deleted TEXT NOT NULL,
    verified_zero INTEGER NOT NULL CHECK (verified_zero IN (0, 1))
);
"""

RECURRING_TABLES = """
CREATE TABLE IF NOT EXISTS recurring_rules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,      -- SCG-79 (same as migrations/011_recurring.sql)
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    tx_type TEXT NOT NULL CHECK (tx_type IN ('expense', 'income')),
    amount REAL NOT NULL CHECK (amount > 0),
    currency TEXT NOT NULL CHECK (currency IN ('USD', 'KHR')),
    category TEXT NOT NULL,
    payment_method TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    change_amount REAL NOT NULL DEFAULT 0,
    change_currency TEXT,
    frequency TEXT NOT NULL CHECK (frequency IN ('weekly', 'monthly')),
    start_date TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1))
);
CREATE TABLE IF NOT EXISTS recurring_runs (
    rule_id BIGINT NOT NULL REFERENCES recurring_rules(id) ON DELETE CASCADE,
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    due_date TEXT NOT NULL,
    PRIMARY KEY (rule_id, due_date)
);
"""

TRANSFERS_TABLE = """
CREATE TABLE IF NOT EXISTS transfers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    tx_date TEXT NOT NULL,                    -- SCG-160 (same as migrations/008_transfers.sql)
    amount REAL NOT NULL CHECK (amount > 0),
    currency TEXT NOT NULL CHECK (currency IN ('USD', 'KHR')),
    from_account TEXT NOT NULL,
    to_account TEXT NOT NULL CHECK (to_account <> from_account),
    note TEXT NOT NULL DEFAULT '',
    is_demo INTEGER NOT NULL DEFAULT 0 CHECK (is_demo IN (0, 1)),
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
"""


GOALS_TABLE = """
CREATE TABLE IF NOT EXISTS savings_goals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name TEXT NOT NULL CHECK (length(name) BETWEEN 1 AND 60),   -- SCG-76
    target_usd REAL NOT NULL CHECK (target_usd > 0),
    saved_usd REAL NOT NULL DEFAULT 0 CHECK (saved_usd >= 0),
    target_date TEXT NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
"""


# SCG-42 summary views (same columns as migrations/006_summary_views.sql).
# Dropped and made again on every connect, so a changed definition always applies.
SUMMARY_VIEWS = """
DROP VIEW IF EXISTS monthly_totals;
DROP VIEW IF EXISTS weekly_totals;
DROP VIEW IF EXISTS transactions_usd;
CREATE VIEW transactions_usd AS
SELECT t.id, t.user_id, t.tx_date, t.tx_type, t.category,
       (CASE WHEN t.currency = 'USD' THEN t.amount ELSE t.amount / t.khr_rate END)
     - (CASE WHEN t.change_amount = 0 THEN 0
             WHEN t.change_currency = 'USD' THEN t.change_amount
             ELSE t.change_amount / t.khr_rate END) AS usd
FROM (SELECT tr.*,
             COALESCE((SELECT e.khr_per_usd FROM exchange_rates e
                       WHERE e.rate_date <= tr.tx_date
                       ORDER BY e.rate_date DESC LIMIT 1), 4100.0) AS khr_rate
      FROM transactions tr) t;
CREATE VIEW weekly_totals AS
SELECT user_id,
       date(tx_date, '-' || ((CAST(strftime('%w', tx_date) AS INTEGER) + 6) % 7) || ' days')
           AS week_start,
       tx_type, category,
       ROUND(SUM(usd), 2) AS total_usd,
       COUNT(*) AS tx_count
FROM transactions_usd
GROUP BY user_id, week_start, tx_type, category;
CREATE VIEW monthly_totals AS
SELECT user_id, strftime('%Y-%m', tx_date) AS month, tx_type, category,
       ROUND(SUM(usd), 2) AS total_usd,
       COUNT(*) AS tx_count
FROM transactions_usd
GROUP BY user_id, month, tx_type, category;
"""


def _add_user_id_to_old_table(conn):
    """Databases made in Sprint 1 have no user_id column. Add it.

    Old rows keep user_id = NULL, so no user can see them.
    """
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(transactions)")}
    if "user_id" not in cols:
        conn.execute("ALTER TABLE transactions ADD COLUMN user_id INTEGER REFERENCES users(id)")


def _add_change_columns(conn):
    """SCG-157: change received back (amount + currency) on each transaction."""
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(transactions)")}
    if "change_amount" not in cols:
        conn.execute("ALTER TABLE transactions ADD COLUMN change_amount REAL NOT NULL "
                     "DEFAULT 0 CHECK (change_amount >= 0)")
    if "change_currency" not in cols:
        conn.execute("ALTER TABLE transactions ADD COLUMN change_currency TEXT "
                     "CHECK (change_currency IN ('USD', 'KHR'))")


def _migrate_exchange_rates(conn):
    """Add exchange-rate columns introduced after the first database version."""
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(exchange_rates)")}
    if "source" not in columns:
        conn.execute(
            "ALTER TABLE exchange_rates ADD COLUMN source TEXT NOT NULL DEFAULT 'legacy'"
        )
    if "is_filled" not in columns:
        conn.execute(
            "ALTER TABLE exchange_rates ADD COLUMN is_filled INTEGER NOT NULL DEFAULT 0"
        )


_pg_ready = set()   # database URLs already migrated + rates synced in this process


def connect_postgres(url):
    """Open PostgreSQL. The first time per URL (per app process): run migrations
    and copy the exchange rates. Later calls just open a connection."""
    from smartcash.database.postgres import PostgresConnection, migrate
    conn = PostgresConnection(url)
    if url not in _pg_ready:
        migrate(conn)
        if config.RATES_CSV.exists():
            rates.sync_rates(conn)
        _pg_ready.add(url)
    return conn


def connect(path=None):
    """path given -> that SQLite file (tests). Else PostgreSQL if DATABASE_URL is set,
    else the local SQLite file."""
    if path is None and config.database_url():
        return connect_postgres(config.database_url())
    # timeout=30: wait up to 30 s for another writer instead of failing with "database is locked"
    conn = sqlite3.connect(path or config.DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(TABLES)
    conn.executescript(IMPORT_TABLES)
    conn.executescript(IMPORT_KEYS)
    conn.executescript(CONSENT_TABLE)
    conn.executescript(BUDGETS_TABLE)
    conn.executescript(GOALS_TABLE)
    conn.executescript(TRANSFERS_TABLE)
    conn.executescript(USER_SETTINGS_TABLE)
    conn.executescript(DELETION_LOG_TABLE)
    conn.executescript(RECURRING_TABLES)
    _add_user_id_to_old_table(conn)
    _add_change_columns(conn)
    _migrate_exchange_rates(conn)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_tx_user_date ON transactions (user_id, tx_date)")
    conn.executescript(SUMMARY_VIEWS)        # after the change columns exist
    conn.commit()
    if config.RATES_CSV.exists():
        rates.sync_rates(conn)
    return conn
