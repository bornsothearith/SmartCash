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


def _open_import_page(tmp_path, monkeypatch, name):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "app.db")
    conn = db.connect()
    user_id = auth.create_user(conn, name, "secret123", "secret123")
    app = AppTest.from_file("../app.py", default_timeout=30)
    app.session_state["user"] = {"id": user_id, "username": name}
    app.session_state["page"] = "Import diary"
    return app, user_id


def test_withdrawing_in_the_app_locks_uploads_again(tmp_path, monkeypatch):
    app, user_id = _open_import_page(tmp_path, monkeypatch, "withdrawer")
    consent.grant(db.connect(), user_id)
    app.run()
    assert app.file_uploader                                  # upload open after consent

    next(c for c in app.checkbox if "withdraw my study permission" in c.label).check().run()
    next(b for b in app.button if b.label == "Withdraw permission").click().run()
    assert not app.exception
    assert consent.status(db.connect(), user_id) is None      # saved as withdrawn
    assert not app.file_uploader                              # upload locked again
    assert any("Permission to participate" in h.value for h in app.subheader)


def test_consent_notice_shows_deletion_date_and_contact(tmp_path, monkeypatch):
    app, _ = _open_import_page(tmp_path, monkeypatch, "reader")
    app.run()
    notice = " ".join(i.value for i in app.info)
    assert "15 December 2026" in notice and "within 7 days" in notice
    assert "@Bornchansothearith" in notice


def test_consent_saves_version_and_time(tmp_path):
    conn = db.connect(tmp_path / "saved.db")
    user_id = auth.create_user(conn, "timed", "secret123", "secret123")
    consent.grant(conn, user_id)
    saved = consent.status(conn, user_id)
    assert saved["policy_version"] == consent.POLICY_VERSION == "2026-12-01"
    assert saved["consented_at"]                              # time is stored


def test_consent_to_an_older_text_must_be_given_again(tmp_path):
    conn = db.connect(tmp_path / "old.db")
    user_id = auth.create_user(conn, "oldtext", "secret123", "secret123")
    consent.grant(conn, user_id, policy_version="2026-11-29")    # before the deletion date was added
    assert consent.status(conn, user_id) is None
    consent.grant(conn, user_id)
    assert consent.status(conn, user_id) is not None


def test_consent_form_document_has_the_required_parts():
    from pathlib import Path
    text = (Path(__file__).parents[1] / "docs" / "consent-form.md").read_text(encoding="utf-8")
    for must in ["Why we collect", "What we collect", "quit at any time",
                 "15 December 2026", "within 7 days", "@Bornchansothearith",
                 consent.POLICY_VERSION, "ticking the box"]:
        assert must in text, must
