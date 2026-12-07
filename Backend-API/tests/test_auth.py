"""Auth endpoint tests using TestClient."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.db.base import Base
from app.db.session import get_db
import app.db.models  # noqa


@pytest.fixture(scope="function")
def client():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    TestSession = sessionmaker(bind=engine)

    def override_db():
        db = TestSession()
        try:
            yield db
        finally:
            db.close()

    from app.main import app
    app.dependency_overrides[get_db] = override_db
    # These route tests use only the isolated database and skip external startup jobs.
    client = TestClient(app)
    try:
        yield client
    finally:
        client.close()
        app.dependency_overrides.pop(get_db)
        engine.dispose()


def test_signup(client):
    r = client.post("/api/auth/signUp", json={
        "username": "Alice", "email": "alice@test.com", "password": "password123"
    })
    assert r.status_code == 200
    body = r.json()
    assert body["success"] is True
    assert body["user"]["email"] == "alice@test.com"
    assert "token" in body


def test_signup_duplicate(client):
    client.post("/api/auth/signUp", json={
        "username": "Bob", "email": "bob@test.com", "password": "password123"
    })
    r = client.post("/api/auth/signUp", json={
        "username": "Bob2", "email": "bob@test.com", "password": "password123"
    })
    assert r.status_code == 400


def test_login_success(client):
    client.post("/api/auth/signUp", json={
        "username": "Carol", "email": "carol@test.com", "password": "mypassword1"
    })
    r = client.post("/api/auth/login", json={
        "email": "carol@test.com", "password": "mypassword1"
    })
    assert r.status_code == 200
    assert r.json()["success"] is True


def test_login_wrong_password(client):
    client.post("/api/auth/signUp", json={
        "username": "Carol", "email": "carol@test.com", "password": "mypassword1"
    })
    r = client.post("/api/auth/login", json={
        "email": "carol@test.com", "password": "wrongpassword"
    })
    assert r.status_code == 400


def test_login_unknown_email(client):
    r = client.post("/api/auth/login", json={
        "email": "nobody@test.com", "password": "password123"
    })
    assert r.status_code == 400
    # Must NOT reveal whether email exists
    assert "Invalid" in r.json().get("detail", "")


def test_verify_no_token(client):
    r = client.get("/api/auth/verify")
    assert r.status_code == 401


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert "status" in r.json()


def test_short_password_rejected(client):
    r = client.post("/api/auth/signUp", json={
        "username": "Short", "email": "short@test.com", "password": "abc"
    })
    assert r.status_code == 422
