import pytest

from server import auth, cv, db
from server.errors import InputError


@pytest.fixture
def tmpdb(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "multi.db"))
    db.init_db()


def test_user_signup_and_login(tmpdb):
    user = db.create_user("Ada@Example.com", "secret123", "Ada Lovelace")
    assert user["username"] == "ada@example.com"
    assert user["display_name"] == "Ada Lovelace"

    with pytest.raises(InputError):
        db.create_user("ada@example.com", "anotherpass")

    authed = db.authenticate_user("ADA@example.com", "secret123")
    assert authed["id"] == user["id"]

    with pytest.raises(InputError):
        db.authenticate_user("ada@example.com", "wrongpass")


def test_opportunities_isolated_per_user(tmpdb):
    u1 = str(db.create_user("alice", "pass123")["id"])
    u2 = str(db.create_user("bob", "pass123")["id"])

    id1 = db.insert_opportunity("ML Fellowship", "OpenAI", "fellowship", "2026-10-01", "", "", user_id=u1)
    id2 = db.insert_opportunity("ML Fellowship", "OpenAI", "fellowship", "2026-10-01", "", "", user_id=u2)
    assert id1 != id2

    db.set_status(id1, "applied", user_id=u1)
    assert db.status_counts(user_id=u1)["applied"] == 1
    assert db.status_counts(user_id=u2)["saved"] == 1
    assert db.status_counts(user_id=u2)["applied"] == 0

    with pytest.raises(InputError):
        db.get_opportunity(id1, user_id=u2)
    with pytest.raises(InputError):
        db.set_status(id1, "interview", user_id=u2)


def test_cv_and_chat_isolated_per_user(tmpdb):
    u1 = str(db.create_user("alice", "pass123")["id"])
    u2 = str(db.create_user("bob", "pass123")["id"])

    db.save_user_cv(u1, "alice_cv.md", "Python, PyTorch, SQL")
    name, text = cv.read_cv_text(user_id=u1)
    assert name == "alice_cv.md"
    assert "PyTorch" in text

    with pytest.raises(InputError):
        cv.read_cv_text(user_id=u2)

    s1 = db.create_chat_session(u1, "Alice search")
    db.add_chat_message(s1, u1, "user", "Find ML internships")
    db.add_chat_message(s1, u1, "assistant", "Here are 3 ML internships.")

    assert len(db.list_chat_sessions(u1)) == 1
    assert len(db.list_chat_sessions(u2)) == 0
    assert len(db.get_chat_messages(s1, u1)) == 2
    assert len(db.get_chat_messages(s1, u2)) == 0


def test_user_id_header_validation():
    assert auth.parse_user_id_header("42") == "42"
    assert auth.parse_user_id_header("user_abc-1") == "user_abc-1"
    assert auth.parse_user_id_header("../admin") == "default"
    assert auth.parse_user_id_header("") == "default"
