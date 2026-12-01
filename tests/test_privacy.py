"""SCG-68 Keep data private."""
import subprocess
from pathlib import Path

from smartcash import config

ROOT = Path(__file__).resolve().parents[1]


def is_ignored(path):
    r = subprocess.run(["git", "check-ignore", "-q", "--no-index", path], cwd=ROOT)
    return r.returncode == 0


def test_gitignore_blocks_private_files():
    for p in ["data/real/diary.csv", "data/synthetic/new.csv", "data/smartcash.db",
              ".env", ".streamlit/secrets.toml"]:
        assert is_ignored(p), f"{p} should be ignored by git"


def test_secret_comes_from_environment(monkeypatch):
    monkeypatch.setenv("SMARTCASH_TEST_SECRET", "from-env")
    assert config.get_secret("SMARTCASH_TEST_SECRET") == "from-env"


def test_missing_secret_returns_default(monkeypatch):
    monkeypatch.delenv("SMARTCASH_TEST_SECRET", raising=False)
    assert config.get_secret("SMARTCASH_TEST_SECRET", "none") == "none"


def test_removed_private_files_are_gone_and_blocked():
    """SCG-68: the local DB password note and the Jira export (team names + ids) were removed."""
    tracked = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True,
                             text=True).stdout.splitlines()
    for p in ["databse.txt", "data/Jira.csv"]:
        assert p not in tracked, f"{p} must not be in the repo"
        assert is_ignored(p), f"{p} must be blocked by .gitignore"
    assert is_ignored("data/Jira_export.csv") and is_ignored("database.txt")


def test_public_files_are_still_allowed():
    for p in ["data/exchange_rates.csv", "docs/consent-form.md", "README.md"]:
        assert not is_ignored(p), f"{p} must stay in the repo"
