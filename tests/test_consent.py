"""SCG-24/SCG-25 website consent: explicit, persistent and withdrawable."""

from streamlit.testing.v1 import AppTest

from smartcash import auth, config, consent, db


def test_consent_can_be_granted_and_withdrawn(tmp_path):
    conn = db.connect(tmp_path / "consent.db")
    user_id = auth.create_user(conn, "volunteer", "secret123", "secret123")
    assert consent.status(conn, user_id) is None
    consent.grant(conn, user_id)
    assert consent.status(conn, user_id)["policy_version"] == consent.POLICY_VERSION
    consent.withdraw(conn, user_id)
    assert consent.status(conn, user_id) is None
    conn.close()


def test_import_page_is_locked_until_website_consent(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "app.db")
    monkeypatch.setattr(config, "database_url", lambda: None)
    conn = db.connect()
    user_id = auth.create_user(conn, "webvolunteer", "secret123", "secret123")
    app = AppTest.from_file("../app.py", default_timeout=30)
    app.session_state["user"] = {"id": user_id, "username": "webvolunteer"}
    app.session_state["page"] = "Import diary"
    app.run()
    assert not app.exception
    assert any("Permission to participate" in heading.value for heading in app.subheader)
    assert not app.file_uploader

    agreement = next(c for c in app.checkbox if "voluntarily agree" in c.label)
    agreement.check().run()
    next(b for b in app.button if b.label == "Give permission and continue").click().run()
    assert not app.exception
    assert consent.status(db.connect(), user_id) is not None
    assert app.file_uploader
