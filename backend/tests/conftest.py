import os
import sys
import tempfile
from pathlib import Path

# Must be set before config is imported. Empty strings also stop a local .env leaking in.
os.environ.update(
    APP_ENV="test",
    DATABASE_URL="sqlite:///" + (Path(tempfile.mkdtemp()) / "test.db").as_posix(),
    SECRET_KEY="test-secret-key-that-is-long-enough-000",
    GROQ_API_KEY="",
    SIGNUP_CODE="",
    CORS_ALLOWED_ORIGINS="",
)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
from fastapi.testclient import TestClient

from db import Base, engine
from main import app
from security import limiter

WEB = {"X-Safeguard-Client": "web"}
PASSWORD = "correct horse 9"


@pytest.fixture(autouse=True)
def clean_state():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    limiter.reset()


@pytest.fixture
def anon():
    return TestClient(app)


@pytest.fixture
def make_user():
    def make(email="ada@example.com"):
        client = TestClient(app, headers=WEB)
        response = client.post("/api/auth/signup", json={"email": email, "password": PASSWORD})
        assert response.status_code == 201, response.text
        client.recovery_code = response.json()["recovery_code"]
        return client

    return make


@pytest.fixture
def web(make_user):
    return make_user()


@pytest.fixture
def api(web):
    """A client that authenticates like a customer's app, with an API key only."""
    secret = web.post("/api/keys", json={"name": "test"}).json()["secret"]
    return TestClient(app, headers={"Authorization": f"Bearer {secret}"})
