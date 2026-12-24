import datetime as dt
import pytest

from database import db
from modules import auth, farm


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    """Fresh temporary database folder for every test (real farm.db is untouched)."""
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    db.set_user_db(None)
    db.init_db()
    yield
    db.set_user_db(None)


def make_owner():
    return auth.create_user("owner1", "longenough1")


def test_invite_signup_works_only_once():
    owner = make_owner()
    code = auth.create_invite(owner)
    friend = auth.create_user_with_invite("friend1", "friendpass1", code)
    assert auth.authenticate("friend1", "friendpass1")["id"] == friend
    with pytest.raises(ValueError):
        auth.create_user_with_invite("friend2", "friendpass2", code)   # code already used


def test_wrong_and_expired_invite_rejected():
    owner = make_owner()
    with pytest.raises(ValueError):
        auth.create_user_with_invite("friend1", "friendpass1", "WRONGCODE1")
    old = dt.datetime(2020, 1, 1, tzinfo=dt.timezone.utc)
    expired = auth.create_invite(owner, now=old)
    with pytest.raises(ValueError):
        auth.create_user_with_invite("friend1", "friendpass1", expired)
    assert auth.user_count() == 1


def test_duplicate_username_keeps_code_unused():
    owner = make_owner()
    code = auth.create_invite(owner)
    with pytest.raises(ValueError):
        auth.create_user_with_invite("owner1", "friendpass1", code)   # name taken
    # the code was not burned, so a different username still works
    assert auth.create_user_with_invite("friend1", "friendpass1", code) > 0


def test_owner_keeps_main_db_and_friend_gets_own_file():
    owner = make_owner()
    friend = auth.create_user("friend1", "friendpass1")
    assert auth.is_owner(owner) and not auth.is_owner(friend)
    assert auth.user_db_path(owner) == db.DB_PATH
    fpath = auth.user_db_path(friend)
    assert fpath != db.DB_PATH
    assert fpath.name == f"user_{friend}.db"


def test_data_is_separate_per_user():
    owner = make_owner()
    friend = auth.create_user("friend1", "friendpass1")

    db.set_user_db(auth.user_db_path(owner))
    db.init_db()
    farm.add_farm("Owner Farm", "X", 1.0)

    db.set_user_db(auth.user_db_path(friend))
    db.init_db()
    assert farm.list_farms() == []                 # friend sees nothing of the owner
    farm.add_farm("Friend Farm", "Y", 2.0)

    db.set_user_db(auth.user_db_path(owner))
    assert [f["name"] for f in farm.list_farms()] == ["Owner Farm"]


def test_delete_user_removes_data_and_owner_is_protected():
    owner = make_owner()
    friend = auth.create_user("friend1", "friendpass1")
    path = auth.user_db_path(friend)
    db.set_user_db(path)
    db.init_db()
    assert path.exists()

    db.set_user_db(None)
    token = auth.create_session(friend)
    auth.delete_user(friend)
    assert not path.exists()
    assert auth.authenticate("friend1", "friendpass1") is None
    assert auth.get_user_by_token(token) is None
    with pytest.raises(ValueError):
        auth.delete_user(owner)


def test_list_users():
    make_owner()
    auth.create_user("friend1", "friendpass1")
    assert [u["username"] for u in auth.list_users()] == ["owner1", "friend1"]