-- SCG-24/SCG-25: website consent for participating in the spending-diary study.

CREATE TABLE diary_consents (
    user_id        BIGINT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    policy_version TEXT NOT NULL,
    consented_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    withdrawn_at   TIMESTAMPTZ
);
