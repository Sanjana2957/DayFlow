from copy import deepcopy
from typing import Any, Dict, List

import pytest
from bson import ObjectId
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.database.collections import CATEGORIES_COLLECTION, USER_PREFERENCES_COLLECTION, USERS_COLLECTION
from app.database.mongodb import mongodb_manager
from app.dependencies import get_db
from app.main import app


class FakeInsertOneResult:
    def __init__(self, inserted_id: Any) -> None:
        self.inserted_id = inserted_id


class FakeCollection:
    """Minimal in-memory PyMongo-like collection for isolated Phase 2 tests."""

    def __init__(self) -> None:
        self._docs: List[Dict[str, Any]] = []

    def _matches(self, doc: Dict[str, Any], query: Dict[str, Any]) -> bool:
        return all(doc.get(k) == v for k, v in query.items())

    def find_one(self, query: Dict[str, Any]) -> Dict[str, Any] | None:
        for doc in self._docs:
            if self._matches(doc, query):
                return deepcopy(doc)
        return None

    def insert_one(self, doc: Dict[str, Any]) -> FakeInsertOneResult:
        new_doc = deepcopy(doc)
        if "_id" not in new_doc:
            new_doc["_id"] = ObjectId()
        self._docs.append(new_doc)
        return FakeInsertOneResult(new_doc["_id"])

    def insert_many(self, docs: List[Dict[str, Any]]) -> List[Any]:
        ids = []
        for doc in docs:
            ids.append(self.insert_one(doc).inserted_id)
        return ids

    def update_one(self, query: Dict[str, Any], update: Dict[str, Any]) -> None:
        for doc in self._docs:
            if self._matches(doc, query):
                if "$set" in update:
                    doc.update(deepcopy(update["$set"]))
                return

    def count_documents(self, query: Dict[str, Any]) -> int:
        return sum(1 for doc in self._docs if self._matches(doc, query))


class FakeDatabase:
    def __init__(self) -> None:
        self.name = "test_ai_daily_planner"
        self._collections: Dict[str, FakeCollection] = {}

    def __getitem__(self, name: str) -> FakeCollection:
        if name not in self._collections:
            self._collections[name] = FakeCollection()
        return self._collections[name]


@pytest.fixture
def fake_db() -> FakeDatabase:
    return FakeDatabase()


@pytest.fixture
def test_settings() -> Settings:
    return Settings(
        ENVIRONMENT="test",
        JWT_SECRET_KEY="test-secret-key-for-phase-2-unit-tests-only",
        JWT_ALGORITHM="HS256",
        ACCESS_TOKEN_EXPIRE_MINUTES=30,
        DEFAULT_TIMEZONE="UTC",
    )


@pytest.fixture
def client(fake_db: FakeDatabase, test_settings: Settings) -> TestClient:
    app.dependency_overrides[get_db] = lambda: fake_db
    app.dependency_overrides[get_settings] = lambda: test_settings
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


VALID_USER_A = {
    "full_name": "Alice Tester",
    "email": "alice@example.com",
    "password": "StrongPassword!1",
    "confirm_password": "StrongPassword!1",
    "persona": "student",
}

VALID_USER_B = {
    "full_name": "Bob Tester",
    "email": "bob@example.com",
    "password": "AnotherPassword!2",
    "confirm_password": "AnotherPassword!2",
    "persona": "working_professional",
}


def test_register_hashes_password_and_seeds_defaults(
    client: TestClient, fake_db: FakeDatabase
) -> None:
    resp = client.post("/api/auth/register", json=VALID_USER_A)
    assert resp.status_code == 201
    data = resp.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"
    assert data["user"]["email"] == "alice@example.com"
    assert "password_hash" not in data["user"]
    assert "password" not in data["user"]

    stored = fake_db[USERS_COLLECTION].find_one({"email": "alice@example.com"})
    assert stored is not None
    assert stored["password_hash"] != VALID_USER_A["password"]
    assert stored["password_hash"].startswith("$2")

    assert fake_db[USER_PREFERENCES_COLLECTION].count_documents({"user_id": stored["_id"]}) == 1
    assert fake_db[CATEGORIES_COLLECTION].count_documents({"user_id": stored["_id"]}) == 5


def test_register_validation_errors(client: TestClient) -> None:
    # Weak password
    bad_pw = dict(VALID_USER_A, password="weak", confirm_password="weak")
    assert client.post("/api/auth/register", json=bad_pw).status_code == 422

    # Mismatched confirm_password
    mismatch = dict(VALID_USER_A, confirm_password="DifferentPassword!1")
    assert client.post("/api/auth/register", json=mismatch).status_code == 422

    # Invalid email
    bad_email = dict(VALID_USER_A, email="not-an-email")
    assert client.post("/api/auth/register", json=bad_email).status_code == 422


@pytest.mark.parametrize(
    "persona",
    ["student", "working_professional", "freelancer", "entrepreneur", "self_employed", "other"],
)
def test_registration_persists_supported_personas(client: TestClient, persona: str) -> None:
    response = client.post(
        "/api/auth/register",
        json=dict(VALID_USER_A, email=f"{persona}@example.com", persona=persona),
    )
    assert response.status_code == 201
    assert response.json()["user"]["persona"] == persona


def test_registration_defaults_legacy_profiles_to_other_and_normalizes_old_value(
    client: TestClient,
) -> None:
    payload = dict(VALID_USER_A, email="safe-default@example.com")
    payload.pop("persona")
    defaulted = client.post("/api/auth/register", json=payload)
    assert defaulted.status_code == 201
    assert defaulted.json()["user"]["persona"] == "other"

    legacy = client.post(
        "/api/auth/register",
        json=dict(VALID_USER_A, email="legacy-persona@example.com", persona="professional"),
    )
    assert legacy.status_code == 201
    assert legacy.json()["user"]["persona"] == "working_professional"


def test_register_duplicate_email_rejected(client: TestClient) -> None:
    assert client.post("/api/auth/register", json=VALID_USER_A).status_code == 201
    dup = client.post("/api/auth/register", json=VALID_USER_A)
    assert dup.status_code == 409
    assert dup.json()["error_code"] == "conflict"


def test_login_and_auth_me(client: TestClient) -> None:
    client.post("/api/auth/register", json=VALID_USER_A)

    bad = client.post(
        "/api/auth/login",
        json={"email": "alice@example.com", "password": "WrongPassword!9"},
    )
    assert bad.status_code == 401

    ok = client.post(
        "/api/auth/login",
        json={"email": "alice@example.com", "password": "StrongPassword!1"},
    )
    assert ok.status_code == 200
    token = ok.json()["access_token"]

    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "alice@example.com"

    assert client.get("/api/auth/me").status_code == 401
    assert (
        client.get("/api/auth/me", headers={"Authorization": "Bearer invalid.token.here"}).status_code
        == 401
    )


def test_user_profile_and_preferences_isolation(client: TestClient) -> None:
    reg_a = client.post("/api/auth/register", json=VALID_USER_A).json()
    reg_b = client.post("/api/auth/register", json=VALID_USER_B).json()
    headers_a = {"Authorization": f"Bearer {reg_a['access_token']}"}
    headers_b = {"Authorization": f"Bearer {reg_b['access_token']}"}

    # Update Alice profile
    upd = client.put(
        "/api/users/me",
        json={"full_name": "Alice Updated", "timezone": "Asia/Kolkata"},
        headers=headers_a,
    )
    assert upd.status_code == 200
    assert upd.json()["full_name"] == "Alice Updated"
    assert upd.json()["timezone"] == "Asia/Kolkata"

    # Bob's profile stays untouched
    bob_profile = client.get("/api/users/me", headers=headers_b)
    assert bob_profile.status_code == 200
    assert bob_profile.json()["full_name"] == "Bob Tester"
    assert bob_profile.json()["timezone"] == "UTC"

    # Update Alice preferences
    pref_upd = client.put(
        "/api/users/me/preferences",
        json={
            "wake_up_time": "06:30",
            "sleep_time": "22:30",
            "daily_work_hours": 7.5,
            "preferred_break_duration_minutes": 20,
            "preferred_categories": ["Academic", "Health", "Personal"],
        },
        headers=headers_a,
    )
    assert pref_upd.status_code == 200
    assert pref_upd.json()["wake_up_time"] == "06:30"
    assert pref_upd.json()["daily_work_hours"] == 7.5
    assert pref_upd.json()["preferred_categories"] == ["Academic", "Health", "Personal"]

    # Bob's preferences retain defaults
    bob_prefs = client.get("/api/users/me/preferences", headers=headers_b)
    assert bob_prefs.status_code == 200
    assert bob_prefs.json()["wake_up_time"] == "07:00"
    assert bob_prefs.json()["daily_work_hours"] == 8.0

    # Invalid timezone rejected
    bad_tz = client.put(
        "/api/users/me/preferences",
        json={"timezone": "Mars/Olympus_Mons"},
        headers=headers_a,
    )
    assert bad_tz.status_code == 422

def test_health_and_metrics_endpoints(client: TestClient, monkeypatch) -> None:
    health = client.get("/health")
    assert health.status_code == 503
    body = health.json()
    assert body["status"] == "degraded"
    assert body["database"]["status"] == "disconnected"

    monkeypatch.setattr(
        mongodb_manager,
        "ping",
        lambda: {"status": "connected", "database": "test_ai_daily_planner"},
    )
    healthy = client.get("/health")
    assert healthy.status_code == 200
    assert healthy.json()["status"] == "healthy"
    assert healthy.json()["database"]["status"] == "connected"

    metrics = client.get("/metrics")
    assert metrics.status_code == 200
    assert "planner_http_requests_total" in metrics.text


def test_returns_503_when_database_unavailable() -> None:
    with TestClient(app) as unconfigured_client:
        assert mongodb_manager.connected is False
        resp = unconfigured_client.post("/api/auth/login", json={
            "email": "alice@example.com",
            "password": "StrongPassword!1",
        })
        assert resp.status_code == 503
        assert resp.json()["error_code"] == "database_unavailable"
