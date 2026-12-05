import os
import tempfile

os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault(
    "DATABASE_URL",
    os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://rezepte:rezepte@localhost:5432/rezepte_test"),
)
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="rezepte-test-")
os.environ["COOKIE_SECURE"] = "false"
os.environ["PUBLIC_BASE_URL"] = "http://testserver"
os.environ["AI_PROVIDER"] = "mock"
os.environ["API_RATE_LIMIT_PER_MINUTE"] = "0"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app import models  # noqa: E402,F401
from app.db import Base, SessionLocal, get_engine  # noqa: E402
from app.importer.provider import set_provider_override  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import User  # noqa: E402
from app.security.passwords import hash_password  # noqa: E402

PASSWORD = "Sehr-sicheres-Passwort-42"


@pytest.fixture(scope="session", autouse=True)
def _schema():
    engine = get_engine()
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield
    Base.metadata.drop_all(engine)


@pytest.fixture(autouse=True)
def _clean_db():
    yield
    set_provider_override(None)
    with get_engine().begin() as conn:
        tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
        conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))


class Client(TestClient):
    """TestClient that echoes the CSRF cookie in the header, like the SPA does."""

    def request(self, method, url, **kwargs):
        if method.upper() not in ("GET", "HEAD", "OPTIONS"):
            if "rs_csrf" not in self.cookies:
                super().request("GET", "/api/health")
            headers = dict(kwargs.pop("headers", None) or {})
            headers.setdefault("X-CSRF-Token", self.cookies.get("rs_csrf", ""))
            kwargs["headers"] = headers
        return super().request(method, url, **kwargs)


@pytest.fixture(scope="session")
def app():
    return create_app(start_worker=False)


@pytest.fixture
def client(app):
    with Client(app) as c:
        yield c


@pytest.fixture
def make_client(app):
    clients = []

    def _make():
        c = Client(app)
        c.__enter__()
        clients.append(c)
        return c

    yield _make
    for c in clients:
        c.__exit__(None, None, None)


def create_user(email: str, role: str = "user", name: str | None = None) -> User:
    with SessionLocal() as db:
        u = User(
            email=email, display_name=name or email.split("@")[0], password_hash=hash_password(PASSWORD), role=role
        )
        db.add(u)
        db.commit()
        db.refresh(u)
        return u


def login(client: TestClient, email: str, password: str = PASSWORD):
    return client.post("/api/auth/login", json={"email": email, "password": password})


@pytest.fixture
def user_client(make_client):
    """Factory: create a user and return a logged-in client for it."""

    def _make(email: str, role: str = "user"):
        u = create_user(email, role)
        c = make_client()
        r = login(c, email)
        assert r.status_code == 200, r.text
        return c, u

    return _make


SAMPLE_RECIPE = {
    "title": "Apfelkuchen",
    "description": "Saftig",
    "servings": "12 Stück",
    "prep_time_minutes": 20,
    "cook_time_minutes": 45,
    "tags": ["Kuchen", "backen"],
    "notes": "",
    "ingredients": [
        {"section": "Teig", "quantity": "250", "unit": "g", "name": "Mehl"},
        {"section": "Belag", "quantity": "4", "unit": "", "name": "Äpfel", "note": "geschält"},
    ],
    "steps": [{"text": "Teig kneten."}, {"text": "Backen."}],
}
