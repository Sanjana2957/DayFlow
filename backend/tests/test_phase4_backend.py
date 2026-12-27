from copy import deepcopy
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

import pytest
from bson import ObjectId
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.dependencies import get_db
from app.main import app


class FakeInsertOneResult:
    def __init__(self, inserted_id: Any) -> None:
        self.inserted_id = inserted_id


class FakeCollection:
    def __init__(self) -> None:
        self._docs: List[Dict[str, Any]] = []

    def _matches(self, doc: Dict[str, Any], query: Dict[str, Any]) -> bool:
        return all(doc.get(k) == v for k, v in query.items())

    def find_one(self, query: Dict[str, Any]) -> Dict[str, Any] | None:
        for doc in self._docs:
            if self._matches(doc, query):
                return deepcopy(doc)
        return None

    def find(self, query: Dict[str, Any]) -> List[Dict[str, Any]]:
        return [deepcopy(doc) for doc in self._docs if self._matches(doc, query)]

    def insert_one(self, doc: Dict[str, Any]) -> FakeInsertOneResult:
        new_doc = deepcopy(doc)
        if "_id" not in new_doc:
            new_doc["_id"] = ObjectId()
        self._docs.append(new_doc)
        return FakeInsertOneResult(new_doc["_id"])

    def insert_many(self, docs: List[Dict[str, Any]]) -> List[Any]:
        return [self.insert_one(doc).inserted_id for doc in docs]

    def update_one(self, query: Dict[str, Any], update: Dict[str, Any]) -> None:
        for doc in self._docs:
            if self._matches(doc, query):
                if "$set" in update:
                    doc.update(deepcopy(update["$set"]))
                return

    def delete_one(self, query: Dict[str, Any]) -> None:
        for idx, doc in enumerate(self._docs):
            if self._matches(doc, query):
                del self._docs[idx]
                return


class FakeDatabase:
    def __init__(self) -> None:
        self.name = "test_phase4_db"
        self._collections: Dict[str, FakeCollection] = {}

    def __getitem__(self, name: str) -> FakeCollection:
        if name not in self._collections:
            self._collections[name] = FakeCollection()
        return self._collections[name]


@pytest.fixture
def client() -> TestClient:
    fake_db = FakeDatabase()
    settings = Settings(
        ENVIRONMENT="test",
        JWT_SECRET_KEY="test-phase4-secret-key-for-unit-tests-only",
        JWT_ALGORITHM="HS256",
        ACCESS_TOKEN_EXPIRE_MINUTES=60,
    )
    app.dependency_overrides[get_db] = lambda: fake_db
    app.dependency_overrides[get_settings] = lambda: settings
    with TestClient(app) as tc:
        yield tc
    app.dependency_overrides.clear()


def _register_and_headers(client: TestClient, name: str, email: str) -> Dict[str, str]:
    resp = client.post(
        "/api/auth/register",
        json={
            "full_name": name,
            "email": email,
            "password": "StrongPassword!1",
            "confirm_password": "StrongPassword!1",
        },
    )
    assert resp.status_code == 201
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_task_crud_complete_postpone_filter_and_sort(client: TestClient) -> None:
    headers = _register_and_headers(client, "Alice", "alice@example.com")
    tomorrow = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    next_week = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()

    # Create
    c1 = client.post(
        "/api/tasks",
        json={
            "title": "Finish Algorithms Assignment",
            "description": "Dynamic programming problems",
            "category": "Academic",
            "priority": "Critical",
            "deadline": tomorrow,
            "estimated_duration_minutes": 120,
        },
        headers=headers,
    )
    assert c1.status_code == 201
    t1 = c1.json()
    assert t1["priority"] == "Critical"
    assert t1["status"] == "Pending"

    c2 = client.post(
        "/api/tasks",
        json={
            "title": "Evening Run",
            "category": "Health",
            "priority": "Low",
            "estimated_duration_minutes": 45,
        },
        headers=headers,
    )
    assert c2.status_code == 201
    t2 = c2.json()

    # Retrieve + Filter + Search
    all_tasks = client.get("/api/tasks", headers=headers).json()
    assert len(all_tasks) == 2

    acad = client.get("/api/tasks?category=Academic", headers=headers).json()
    assert len(acad) == 1
    assert acad[0]["title"] == "Finish Algorithms Assignment"

    searched = client.get("/api/tasks?search=algorithms", headers=headers).json()
    assert len(searched) == 1

    by_priority = client.get("/api/tasks?sort_by=priority&sort_order=desc", headers=headers).json()
    assert by_priority[0]["priority"] == "Critical"

    # Update via PUT & PATCH
    upd = client.patch(
        f"/api/tasks/{t1['id']}",
        json={"status": "In Progress", "estimated_duration_minutes": 90},
        headers=headers,
    )
    assert upd.status_code == 200
    assert upd.json()["status"] == "In Progress"
    assert upd.json()["estimated_duration_minutes"] == 90

    # Postpone
    postp = client.patch(
        f"/api/tasks/{t1['id']}/postpone",
        json={"new_deadline": next_week, "reason": "Need more prep"},
        headers=headers,
    )
    assert postp.status_code == 200
    assert postp.json()["status"] == "Postponed"
    assert postp.json()["postpone_count"] == 1

    # Complete
    comp = client.patch(f"/api/tasks/{t2['id']}/complete", headers=headers)
    assert comp.status_code == 200
    assert comp.json()["status"] == "Completed"
    assert comp.json()["completed_at"] is not None

    # Stats
    stats = client.get("/api/tasks/stats", headers=headers).json()
    assert stats["total"] == 2
    assert stats["completed"] == 1
    assert stats["postponed"] == 1
    assert stats["completion_rate"] == 50.0

    # Delete
    del_resp = client.delete(f"/api/tasks/{t2['id']}", headers=headers)
    assert del_resp.status_code == 204
    assert client.get(f"/api/tasks/{t2['id']}", headers=headers).status_code == 404


def test_task_validation_and_overdue_detection(client: TestClient) -> None:
    headers = _register_and_headers(client, "Alice", "alice2@example.com")

    # Invalid start_time > deadline
    now = datetime.now(timezone.utc)
    bad_range = client.post(
        "/api/tasks",
        json={
            "title": "Invalid Range Task",
            "start_time": (now + timedelta(days=2)).isoformat(),
            "deadline": (now + timedelta(days=1)).isoformat(),
        },
        headers=headers,
    )
    assert bad_range.status_code == 422

    # Invalid ObjectId
    assert client.get("/api/tasks/not-a-valid-id", headers=headers).status_code == 400

    # Past deadline uncompleted => Overdue
    past = (now - timedelta(hours=3)).isoformat()
    overdue_resp = client.post(
        "/api/tasks",
        json={"title": "Missed Deadline", "deadline": past},
        headers=headers,
    )
    assert overdue_resp.status_code == 201
    assert overdue_resp.json()["status"] == "Overdue"


def test_categories_idempotency_custom_crud_and_stats(client: TestClient) -> None:
    headers = _register_and_headers(client, "Alice", "alice3@example.com")

    cats1 = client.get("/api/categories", headers=headers).json()
    cats2 = client.get("/api/categories", headers=headers).json()
    assert len(cats1) == 5
    assert len(cats2) == 5  # no duplicates

    # Add custom category
    created = client.post(
        "/api/categories",
        json={"name": "Finance", "color": "#14B8A6"},
        headers=headers,
    )
    assert created.status_code == 201
    cat_id = created.json()["id"]

    # Duplicate custom category rejected
    dup = client.post(
        "/api/categories",
        json={"name": "finance", "color": "#14B8A6"},
        headers=headers,
    )
    assert dup.status_code == 409

    # Cannot delete default category
    default_id = next(c["id"] for c in cats1 if c["is_default"])
    assert client.delete(f"/api/categories/{default_id}", headers=headers).status_code == 400

    # Create task and check stats
    client.post(
        "/api/tasks",
        json={"title": "Budget review", "category": "Finance"},
        headers=headers,
    )
    stats = client.get("/api/categories/stats", headers=headers).json()["items"]
    fin_stat = next(s for s in stats if s["category"] == "Finance")
    assert fin_stat["total"] == 1

    # Delete custom category
    assert client.delete(f"/api/categories/{cat_id}", headers=headers).status_code == 204


def test_goals_and_routines_crud_and_validation(client: TestClient) -> None:
    headers = _register_and_headers(client, "Alice", "alice4@example.com")

    # Goal invalid dates
    bad_goal = client.post(
        "/api/goals",
        json={
            "title": "Bad Dates Goal",
            "start_date": "2026-12-20",
            "target_date": "2026-12-10",
        },
        headers=headers,
    )
    assert bad_goal.status_code == 422

    # Valid goal CRUD + auto-complete at 100%
    g = client.post(
        "/api/goals",
        json={
            "title": "Complete ML Course",
            "category": "Academic",
            "start_date": "2026-12-01",
            "target_date": "2027-02-01",
            "progress_percentage": 40,
        },
        headers=headers,
    )
    assert g.status_code == 201
    gid = g.json()["id"]

    upd_g = client.put(
        f"/api/goals/{gid}",
        json={"progress_percentage": 100},
        headers=headers,
    )
    assert upd_g.status_code == 200
    assert upd_g.json()["status"] == "Completed"
    assert client.delete(f"/api/goals/{gid}", headers=headers).status_code == 204

    # Routine invalid time range (end <= start)
    bad_routine = client.post(
        "/api/routines",
        json={
            "name": "Invalid Routine",
            "start_time": "10:00",
            "end_time": "09:00",
            "recurrence_days": ["Mon"],
        },
        headers=headers,
    )
    assert bad_routine.status_code == 422

    # Valid routine CRUD
    r = client.post(
        "/api/routines",
        json={
            "name": "Morning Exercise",
            "start_time": "06:30",
            "end_time": "07:15",
            "recurrence_days": ["Mon", "Wed", "Fri"],
            "category": "Health",
        },
        headers=headers,
    )
    assert r.status_code == 201
    rid = r.json()["id"]

    upd_r = client.put(f"/api/routines/{rid}", json={"is_active": False}, headers=headers)
    assert upd_r.status_code == 200
    assert upd_r.json()["is_active"] is False

    # Re-enable the routine but keep routines out of task-only calendar events.
    client.put(f"/api/routines/{rid}", json={"is_active": True}, headers=headers)
    cal = client.get("/api/calendar?start=2026-12-21&end=2026-12-27", headers=headers)
    assert cal.status_code == 200
    events = cal.json()["events"]
    assert all(e["extendedProps"]["eventType"] != "routine" for e in events)

    assert client.delete(f"/api/routines/{rid}", headers=headers).status_code == 204


def test_strict_user_data_isolation(client: TestClient) -> None:
    alice = _register_and_headers(client, "Alice", "iso_alice@example.com")
    bob = _register_and_headers(client, "Bob", "iso_bob@example.com")

    task = client.post("/api/tasks", json={"title": "Alice Secret Task"}, headers=alice).json()
    goal = client.post(
        "/api/goals",
        json={"title": "Alice Goal", "start_date": "2026-12-01", "target_date": "2027-01-01"},
        headers=alice,
    ).json()
    routine = client.post(
        "/api/routines",
        json={"name": "Alice Routine", "start_time": "07:00", "end_time": "08:00", "recurrence_days": ["Mon"]},
        headers=alice,
    ).json()

    # Bob cannot read, update, or delete Alice's records
    assert client.get("/api/tasks", headers=bob).json() == []
    assert client.get(f"/api/tasks/{task['id']}", headers=bob).status_code == 404
    assert client.put(f"/api/tasks/{task['id']}", json={"title": "Hacked"}, headers=bob).status_code == 404
    assert client.delete(f"/api/tasks/{task['id']}", headers=bob).status_code == 404

    assert client.get(f"/api/goals/{goal['id']}", headers=bob).status_code == 404
    assert client.delete(f"/api/goals/{goal['id']}", headers=bob).status_code == 404

    assert client.get(f"/api/routines/{routine['id']}", headers=bob).status_code == 404
    assert client.delete(f"/api/routines/{routine['id']}", headers=bob).status_code == 404
