"""Versioned, voluntary website consent for the spending-diary study (SCG-24).

The full consent form is docs/consent-form.md. Ticking the box in the app = agreeing.
"""

# Change this whenever the consent text changes: everyone is then asked again.
# 2026-12-01: added the deletion date (15 December 2026), 7-day deletion on request, contact.
POLICY_VERSION = "2026-12-01"
DELETION_DATE = "15 December 2026"
CONTACT = "BORN Chansothearith (Telegram @Bornchansothearith)"


def status(conn, user_id):
    """Return active consent to the CURRENT text, or None when absent, withdrawn
    or given to an older version of the text."""
    row = conn.execute(
        "SELECT user_id, policy_version, consented_at FROM diary_consents "
        "WHERE user_id=? AND withdrawn_at IS NULL AND policy_version=?",
        (user_id, POLICY_VERSION),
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
