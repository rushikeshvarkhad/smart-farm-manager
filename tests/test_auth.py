import datetime as dt
import pytest

from database import db
from modules import auth


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    """Fresh temporary database for every test (real farm.db is untouched)."""
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    db.init_db()


def test_password_hash_and_verify():
    stored = auth.hash_password("secret-pass-1")
    assert "secret-pass-1" not in stored
    assert auth.verify_password("secret-pass-1", stored)
    assert not auth.verify_password("wrong-pass", stored)
    assert not auth.verify_password("x", "garbage")


def test_same_password_gives_different_hashes():
    assert auth.hash_password("secret-pass-1") != auth.hash_password("secret-pass-1")


def test_create_user_validation():
    with pytest.raises(ValueError):
        auth.create_user("ab", "longenough1")
    with pytest.raises(ValueError):
        auth.create_user("farmer", "short")


def test_duplicate_username_rejected():
    auth.create_user("farmer", "longenough1")
    with pytest.raises(ValueError):
        auth.create_user("Farmer", "anotherpass1")


def test_first_user_only_once():
    assert auth.user_count() == 0
    auth.create_first_user("farmer", "longenough1")
    assert auth.user_count() == 1
    with pytest.raises(ValueError):
        auth.create_first_user("someone", "longenough2")


def test_authenticate():
    auth.create_user("farmer", "longenough1")
    assert auth.authenticate("FARMER", "longenough1")["username"] == "farmer"
    assert auth.authenticate("farmer", "wrongpass1") is None
    assert auth.authenticate("nobody", "longenough1") is None


def test_session_login_and_logout():
    uid = auth.create_user("farmer", "longenough1")
    token = auth.create_session(uid)
    assert auth.get_user_by_token(token)["username"] == "farmer"
    auth.delete_session(token)
    assert auth.get_user_by_token(token) is None


def test_invalid_and_expired_token():
    uid = auth.create_user("farmer", "longenough1")
    token = auth.create_session(uid)
    assert auth.get_user_by_token("not-a-real-token") is None
    assert auth.get_user_by_token(None) is None
    future = dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=auth.SESSION_DAYS + 1)
    assert auth.get_user_by_token(token, now=future) is None


def test_reset_password_logs_out_everywhere():
    uid = auth.create_user("farmer", "longenough1")
    token = auth.create_session(uid)
    auth.reset_password("farmer", "newpassword9")
    assert auth.get_user_by_token(token) is None
    assert auth.authenticate("farmer", "longenough1") is None
    assert auth.authenticate("farmer", "newpassword9") is not None