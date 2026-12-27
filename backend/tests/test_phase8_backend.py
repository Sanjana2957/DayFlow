from copy import deepcopy
from typing import Any, Dict, List

import pytest
from bson import ObjectId
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.database.collections import (
    GOALS_COLLECTION,
    GOAL_MILESTONES_COLLECTION,
    ROUTINES_COLLECTION,
    STUDY_EXAMS_COLLECTION,
    STUDY_TOPICS_COLLECTION,
    TASKS_COLLECTION,
)
from app.dependencies import get_db
from app.main import app


class InsertResult:
    def __init__(self, inserted_id: Any) -> None:
        self.inserted_id = inserted_id


class FakeCollection:
    def __init__(self) -> None:
        self.docs: List[Dict[str, Any]] = []

    def _matches(self, doc: Dict[str, Any], query: Dict[str, Any]) -> bool:
        for key, value in query.items():
            if key.endswith("_id") and isinstance(value, ObjectId):
                if doc.get(key) != value:
                    return False
            elif key not in doc or doc[key] != value:
                return False
        return True

    def find_one(self, query: Dict[str, Any]) -> Dict[str, Any] | None:
        for doc in self.docs:
            if self._matches(doc, query):
                return deepcopy(doc)
        return None

    def find(self, query: Dict[str, Any]) -> List[Dict[str, Any]]:
        return [deepcopy(doc) for doc in self.docs if self._matches(doc, query)]

    def insert_one(self, doc: Dict[str, Any]) -> InsertResult:
        new_doc = deepcopy(doc)
        new_doc.setdefault("_id", ObjectId())
        self.docs.append(new_doc)
        return InsertResult(new_doc["_id"])

    def insert_many(self, docs: List[Dict[str, Any]]) -> Any:
        ids = []
        for doc in docs:
            ids.append(self.insert_one(doc).inserted_id)
        return type("InsertManyResult", (), {"inserted_ids": ids})()

    def update_one(self, query: Dict[str, Any], update: Dict[str, Any]) -> None:
        for doc in self.docs:
            if self._matches(doc, query):
                doc.update(deepcopy(update.get("$set", {})))
                return

    def delete_one(self, query: Dict[str, Any]) -> None:
        for index, doc in enumerate(self.docs):
            if self._matches(doc, query):
                del self.docs[index]
                return

    def delete_many(self, query: Dict[str, Any]) -> None:
        self.docs[:] = [doc for doc in self.docs if not self._matches(doc, query)]


class FakeDatabase:
    def __init__(self) -> None:
        self.name = "test_phase8_db"
        self.collections: Dict[str, FakeCollection] = {}

    def __getitem__(self, name: str) -> FakeCollection:
        if name not in self.collections:
            self.collections[name] = FakeCollection()
        return self.collections[name]


@pytest.fixture
def client() -> TestClient:
    db = FakeDatabase()
    settings = Settings(
        ENVIRONMENT="test",
        JWT_SECRET_KEY="test-phase8-secret-key-for-unit-tests-only",
        JWT_ALGORITHM="HS256",
        ACCESS_TOKEN_EXPIRE_MINUTES=60,
    )
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_settings] = lambda: settings
    with TestClient(app) as tc:
        yield tc
    app.dependency_overrides.clear()


def auth_headers(client: TestClient, email: str, persona: str = "student") -> Dict[str, str]:
    response = client.post("/api/auth/register", json={
        "full_name": "Phase 8 User",
        "email": email,
        "password": "StrongPassword!1",
        "confirm_password": "StrongPassword!1",
        "persona": persona,
    })
    assert response.status_code == 201
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_subject_topic_exam_revision_preview_apply_and_analytics(client: TestClient) -> None:
    headers = auth_headers(client, "phase8@example.com")

    subject = client.post("/api/study/subjects", headers=headers, json={
        "name": "Mathematics", "difficulty": "Hard", "confidence": 40, "priority": "High"
    })
    assert subject.status_code == 201
    subject_id = subject.json()["id"]

    topic = client.post("/api/study/topics", headers=headers, json={
        "subject_id": subject_id,
        "chapter": "Calculus",
        "title": "Differentiation",
        "difficulty": "Hard",
        "priority": "High",
        "estimated_duration_minutes": 60,
        "target_date": "2027-01-10",
        "progress": 20,
        "confidence": 35,
    })
    assert topic.status_code == 201
    topic_id = topic.json()["id"]

    exam = client.post("/api/study/examinations", headers=headers, json={
        "title": "Final Exam",
        "exam_date": "2027-01-10",
        "subject_ids": [subject_id],
    })
    assert exam.status_code == 201

    preview = client.post("/api/study/schedule/preview", headers=headers, json={
        "start_date": "2026-12-24",
        "end_date": "2026-12-25",
        "exam_id": exam.json()["id"],
        "max_minutes_per_day": 180,
    })
    assert preview.status_code == 200
    preview_data = preview.json()
    assert preview_data["preview_token"]
    assert preview_data["summary"]["scheduled_items"] >= 0

    applied = client.post("/api/study/schedule/apply", headers=headers, json={
        "preview_token": preview_data["preview_token"],
        "items": [],
    })
    assert applied.status_code == 200
    assert applied.json()["applied"] is True

    revision = client.post("/api/study/revisions", headers=headers, json={
        "topic_id": topic_id,
        "scheduled_date": "2026-12-27",
        "interval_days": 3,
        "confidence": 35,
        "understanding": 40,
    })
    assert revision.status_code == 201

    analytics = client.get("/api/study/analytics", headers=headers)
    assert analytics.status_code == 200
    data = analytics.json()
    assert data["topics_remaining"] == 1
    assert data["syllabus_completion_percentage"] == 20
    assert data["revision_completion"]["remaining"] >= 1


def test_study_and_milestone_records_are_user_isolated(client: TestClient) -> None:
    alice = auth_headers(client, "alice-phase8@example.com")
    bob = auth_headers(client, "bob-phase8@example.com")

    subject = client.post("/api/study/subjects", headers=alice, json={"name": "Physics"})
    assert subject.status_code == 201
    subject_id = subject.json()["id"]

    assert client.get("/api/study/subjects", headers=bob).json() == []
    assert client.get(f"/api/study/subjects/{subject_id}", headers=bob).status_code == 404

    goal = client.post("/api/goals", headers=alice, json={
        "title": "Run a 10K",
        "category": "Health",
        "start_date": "2026-12-24",
        "target_date": "2027-03-24",
    })
    assert goal.status_code == 201
    milestone = client.post("/api/goals/milestones", headers=alice, json={
        "goal_id": goal.json()["id"],
        "title": "Complete 5K",
        "target_date": "2027-01-24",
    })
    assert milestone.status_code == 201
    assert client.get("/api/goals/milestones", headers=bob).json() == []


def test_study_access_requires_student_and_profession_changes_preserve_tasks(
    client: TestClient,
) -> None:
    headers = auth_headers(client, "freelancer-study-access@example.com", "freelancer")
    created_task = client.post("/api/tasks", headers=headers, json={
        "title": "Client proposal",
        "estimated_duration_minutes": 45,
    })
    assert created_task.status_code == 201
    original_tasks = client.get("/api/tasks", headers=headers).json()
    analytics = client.get(
        "/api/analytics/productivity",
        headers=headers,
        params={"start_date": "2026-01-01", "end_date": "2026-01-31"},
    )
    assert analytics.status_code == 200
    assert "study" not in analytics.json()

    denied = client.get("/api/study/subjects", headers=headers)
    assert denied.status_code == 403
    assert denied.json()["error_code"] == "student_profile_required"

    changed = client.put(
        "/api/users/me",
        headers=headers,
        json={"persona": "student"},
    )
    assert changed.status_code == 200
    assert changed.json()["persona"] == "student"
    assert client.get("/api/study/subjects", headers=headers).status_code == 200
    assert client.get("/api/tasks", headers=headers).json() == original_tasks

    reverted = client.put(
        "/api/users/me",
        headers=headers,
        json={"persona": "other"},
    )
    assert reverted.status_code == 200
    assert client.get("/api/study/topics", headers=headers).status_code == 403
    assert client.get("/api/tasks", headers=headers).json() == original_tasks


def test_calendar_includes_tasks_and_student_exams_only_without_changing_records(
    client: TestClient,
) -> None:
    headers = auth_headers(client, "calendar-persona@example.com")
    task = client.post("/api/tasks", headers=headers, json={
        "title": "Prepare presentation",
        "start_time": "2027-01-05T09:00:00Z",
        "deadline": "2027-01-06T11:00:00Z",
    })
    assert task.status_code == 201

    subject = client.post("/api/study/subjects", headers=headers, json={"name": "Biology"})
    assert subject.status_code == 201
    topic = client.post("/api/study/topics", headers=headers, json={
        "subject_id": subject.json()["id"],
        "chapter": "Cells",
        "title": "Cell structure",
        "target_date": "2027-01-07",
    })
    assert topic.status_code == 201
    exam = client.post("/api/study/examinations", headers=headers, json={
        "title": "Biology final",
        "exam_date": "2027-01-10",
        "subject_ids": [subject.json()["id"]],
    })
    assert exam.status_code == 201

    goal = client.post("/api/goals", headers=headers, json={
        "title": "Read more",
        "start_date": "2026-12-01",
        "target_date": "2027-01-20",
    })
    assert goal.status_code == 201
    milestone = client.post("/api/goals/milestones", headers=headers, json={
        "goal_id": goal.json()["id"],
        "title": "Read five books",
        "target_date": "2027-01-15",
    })
    assert milestone.status_code == 201
    routine = client.post("/api/routines", headers=headers, json={
        "name": "Morning routine",
        "start_time": "07:00",
        "end_time": "08:00",
        "recurrence_days": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
    })
    assert routine.status_code == 201

    db = app.dependency_overrides[get_db]()
    preserved_collections = (
        TASKS_COLLECTION,
        GOALS_COLLECTION,
        GOAL_MILESTONES_COLLECTION,
        ROUTINES_COLLECTION,
        STUDY_TOPICS_COLLECTION,
        STUDY_EXAMS_COLLECTION,
    )
    original_records = {
        name: db[name].find({})
        for name in preserved_collections
    }

    student_calendar = client.get(
        "/api/calendar?start=2027-01-01&end=2027-01-31",
        headers=headers,
    )
    assert student_calendar.status_code == 200
    student_events = student_calendar.json()["events"]
    assert {event["extendedProps"]["eventType"] for event in student_events} == {
        "task",
        "deadline",
        "exam",
    }
    assert any(event["id"] == f"task-{task.json()['id']}" for event in student_events)
    assert any(event["id"] == f"deadline-{task.json()['id']}" for event in student_events)
    assert any(event["id"] == f"exam-{exam.json()['id']}" for event in student_events)

    changed = client.put("/api/users/me", headers=headers, json={"persona": "freelancer"})
    assert changed.status_code == 200
    non_student_calendar = client.get(
        "/api/calendar?start=2027-01-01&end=2027-01-31",
        headers=headers,
    )
    assert non_student_calendar.status_code == 200
    non_student_events = non_student_calendar.json()["events"]
    assert {event["extendedProps"]["eventType"] for event in non_student_events} == {
        "task",
        "deadline",
    }
    assert all(
        event["extendedProps"]["eventType"] not in {"routine", "goal", "milestone", "topic"}
        for event in non_student_events
    )

    assert {
        name: db[name].find({})
        for name in preserved_collections
    } == original_records
