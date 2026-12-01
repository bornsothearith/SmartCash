# SmartCash database (current tables)

The tables that exist **today** in the hosted PostgreSQL database (SCG-35).
They are created by the files in `migrations/` (001 core tables, 002 diary import,
003 diary consent, 004 budgets, 005 change received on a payment, 006 summary views, 007 savings goals, 008 transfers (SCG-160)).
Local development uses the same tables in SQLite (`data/smartcash.db`).
We grow this diagram when a new migration adds a table.

```mermaid
erDiagram
    users ||--o{ transactions : "owns"
    users ||--o{ diary_raw : "uploaded"
    users ||--o{ diary_import_keys : "owns"
    users ||--o{ budgets : "sets"
    users ||--o{ savings_goals : "saves for"
    users ||--o{ transfers : "moves money"
    transactions }o..|| exchange_rates : "tx_date = rate_date"

    users {
        BIGINT id PK
        TEXT username "unique, ignoring upper/lower case"
        TEXT password_hash "scrypt + salt, never the password"
        INTEGER failed_logins "wrong tries in a row"
        TIMESTAMP locked_until "locked 5 min after 5 wrong tries"
        TIMESTAMPTZ created_at
    }
    transactions {
        BIGINT id PK
        BIGINT user_id FK "owner, deleted with the user"
        DATE tx_date "not in the future"
        TEXT tx_type "expense or income"
        NUMERIC amount "14,2 - more than 0, whole number for KHR"
        TEXT currency "USD or KHR"
        TEXT category
        TEXT payment_method
        TEXT note "optional, max 200"
        SMALLINT is_demo "1 = fake demo row"
        TIMESTAMPTZ created_at
        NUMERIC change_amount "change received back, 0 = none (SCG-157)"
        TEXT change_currency "USD or KHR; spent = paid - change in USD"
    }
    exchange_rates {
        DATE rate_date PK "every day, no gaps"
        NUMERIC khr_per_usd "10,2 - KHR for 1 USD"
        TEXT source "NBC official exchange rate"
        SMALLINT is_filled "1 = copied from an earlier day"
    }
    diary_raw {
        TEXT id PK "uuid"
        TEXT batch_id "one upload"
        BIGINT user_id FK
        INTEGER row_number
        TEXT payload "original CSV row as JSON"
        TEXT status "imported, duplicate or rejected"
        TEXT reason "why it was rejected"
    }
    diary_import_keys {
        TEXT fingerprint PK "sha256 of user + transaction fields"
        BIGINT user_id FK
    }
    budgets {
        BIGINT id PK
        BIGINT user_id FK
        TEXT month "YYYY-MM; one budget per user, month and category"
        TEXT category "a spending category"
        NUMERIC limit_usd "14,2 - more than 0; free plan: up to 3 a month"
    }
    savings_goals {
        BIGINT id PK
        BIGINT user_id FK
        TEXT name "1-60 characters, e.g. New laptop (SCG-76, Premium)"
        NUMERIC target_usd "14,2 - more than 0"
        NUMERIC saved_usd "14,2 - put aside so far, 0 or more"
        DATE target_date
        TIMESTAMPTZ created_at
    }
    transfers {
        BIGINT id PK
        BIGINT user_id FK
        DATE tx_date
        NUMERIC amount "14,2 - more than 0"
        TEXT currency "USD or KHR"
        TEXT from_account "Cash, Mobile banking / QR, Card, Other"
        TEXT to_account "must differ from from_account"
        TEXT note
        SMALLINT is_demo "1 = fake demo row"
    }
```

**Summary views (SCG-42)**

Views are saved queries, not tables: they hold no data of their own and always show the
current transactions. The database adds up the totals, so dashboards read a few rows
instead of every transaction (`smartcash/summaries.py` reads them).

| View | One row per | Columns |
|---|---|---|
| `transactions_usd` | transaction | id, user_id, tx_date, tx_type, category, usd (paid - change, NBC rate of that day) |
| `weekly_totals` | user, week (starts Monday), type, category | user_id, week_start, tx_type, category, total_usd, tx_count |
| `monthly_totals` | user, month (`YYYY-MM`), type, category | user_id, month, tx_type, category, total_usd, tx_count |

**Notes**
- Every table with user data has `user_id`; deleting a user deletes their rows (`ON DELETE CASCADE`).
- The rate link is by date only. It is not a foreign key.
- `schema_migrations` (not drawn) lists which migration files already ran.
- No table has real names, emails, phone numbers or account numbers (SCG-68).
