"""Versioned, voluntary website consent for the spending-diary study."""

POLICY_VERSION = "2026-11-29"


def status(conn, user_id):
    """Return active consent, or None when consent is absent or withdrawn."""
    row = conn.execute(
        "SELECT user_id, policy_version, consented_at FROM diary_consents "
        "WHERE user_id=? AND withdrawn_at IS NULL",
        (user_id,),
    ).fetchone()
    return dict(row) if row else None


def grant(conn, user_id, policy_version=POLICY_VERSION):
    """Record explicit consent, replacing an earlier withdrawn decision."""
    conn.execute(
        "INSERT INTO diary_consents (user_id, policy_version, consented_at, withdrawn_at) "
        "VALUES (?, ?, CURRENT_TIMESTAMP, NULL) "
        "ON CONFLICT (user_id) DO UPDATE SET policy_version=excluded.policy_version, "
        "consented_at=CURRENT_TIMESTAMP, withdrawn_at=NULL",
        (user_id, policy_version),
    )
    conn.commit()


def withdraw(conn, user_id):
    """Withdraw consent so the website blocks future diary uploads."""
    conn.execute(
        "UPDATE diary_consents SET withdrawn_at=CURRENT_TIMESTAMP WHERE user_id=?",
        (user_id,),
    )
    conn.commit()
