-- SCG-158 (migration 009): first-time setup choices per user. Only ADDS a table.
CREATE TABLE user_settings (
    user_id              BIGINT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    default_currency     TEXT NOT NULL DEFAULT 'USD' CHECK (default_currency IN ('USD', 'KHR')),
    favourite_categories TEXT NOT NULL DEFAULT '',     -- "Food & drinks|Transport"
    setup_done           SMALLINT NOT NULL DEFAULT 0 CHECK (setup_done IN (0, 1))
);
