from copy import deepcopy
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

import pytest
from bson import ObjectId
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.database.collections import (
    GOALS_COLLECTION,
    GOAL_MILESTONES_COLLECTION,
    NOTIFICATIONS_COLLECTION,
    ROUTINES_COLLECTION,
    SCHEDULE_ITEMS_COLLECTION,
    SCHEDULES_COLLECTION,
    STUDY_EXAMS_COLLECTION,
    STUDY_REVISIONS_COLLECTION,
    STUDY_SESSIONS_COLLECTION,
    TASKS_COLLECTION,
    USER_PREFERENCES_COLLECTION,
    USERS_COLLECTION,
)
from app.dependencies import get_db
from app.main import app
from app.schemas.ai import AIRecommendationsResponse, RecommendationItem
from app.schemas.task import TaskUpdateRequest
from app.services import ai_service, notification_service, task_service


class InsertResult:
    def __init__(self, inserted_id: Any) -> None:
        self.inserted_id = inserted_id


class FakeCollection:
    def __init__(self) -> None:
        self.docs: List[Dict[str, Any]] = []

    def _matches(self, doc: Dict[str, Any], query: Dict[str, Any]) -> bool:
        for key, value in query.items():
            if key not in doc or doc[key] != value:
                return False
        return True

    def find_one(self, query: Dict[str, Any]) -> Dict[str, Any] | None:
        for doc in self.docs:
            if self._matches(doc, query):
                return deepcopy(doc)
        return None

    def find(self, query: Dict[str, Any]) -> List[Dict[str, Any]]:
        return [deepcopy(doc) for doc in self.docs if self._matches(doc, query)]

    def distinct(self, key: str) -> List[Any]:
        values = {doc[key] for doc in self.docs if key in doc}
        return list(values)

    def insert_one(self, doc: Dict[str, Any]) -> InsertResult:
        new_doc = deepcopy(doc)
        new_doc.setdefault("_id", ObjectId())
        self.docs.append(new_doc)
        return InsertResult(new_doc["_id"])

    def insert_many(self, docs: List[Dict[str, Any]]) -> Any:
        ids = [self.insert_one(doc).inserted_id for doc in docs]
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


class FakeDatabase:
    def __init__(self) -> None:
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
        JWT_SECRET_KEY="test-phase9-secret-key-for-unit-tests-only",
        JWT_ALGORITHM="HS256",
        ACCESS_TOKEN_EXPIRE_MINUTES=60,
    )
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_settings] = lambda: settings
    with TestClient(app) as tc:
        yield tc
    app.dependency_overrides.clear()


def auth_headers(client: TestClient, email: str, persona: str = "other") -> Dict[str, str]:
    response = client.post("/api/auth/register", json={
        "full_name": "Phase 9 User",
        "email": email,
        "password": "StrongPassword!1",
        "confirm_password": "StrongPassword!1",
        "persona": persona,
    })
    assert response.status_code == 201
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_notification_read_delete_duplicate_and_isolation(client: TestClient) -> None:
    alice = auth_headers(client, "alice-phase9@example.com")
    bob = auth_headers(client, "bob-phase9@example.com")
    payload = {
        "title": "Deadline reminder",
        "message": "A deadline is approaching.",
        "category": "tasks",
        "priority": "high",
        "dedup_key": "task-1-deadline",
        "metadata": {"task_id": "task-1", "route": "/tasks?search=Deadline"},
    }
    created = client.post("/api/notifications", headers=alice, json=payload)
    assert created.status_code == 201
    duplicate = client.post("/api/notifications", headers=alice, json=payload)
    assert duplicate.status_code == 409

    notification_id = created.json()["id"]
    assert client.get("/api/notifications", headers=bob).json()["items"] == []
    assert client.patch(f"/api/notifications/{notification_id}/read", headers=bob).status_code == 404
    read = client.patch(f"/api/notifications/{notification_id}/read", headers=alice)
    assert read.status_code == 200
    assert read.json()["is_read"] is True
    assert read.json()["metadata"]["route"] == "/tasks?search=Deadline"

    marked = client.post("/api/notifications/read-all", headers=alice)
    assert marked.status_code == 200
    assert client.delete(f"/api/notifications/{notification_id}", headers=alice).status_code == 204
    assert client.get("/api/notifications", headers=alice).json()["items"] == []
    assert client.post("/api/notifications", headers=alice, json=payload).status_code == 409


def test_nonstudent_notification_list_hides_but_preserves_study_records(
    client: TestClient,
) -> None:
    headers = auth_headers(client, "nonstudent-study-notification@example.com")
    response = client.post("/api/notifications", headers=headers, json={
        "title": "Saved study reminder",
        "message": "A study session is scheduled.",
        "category": "study",
        "priority": "normal",
        "dedup_key": "study-reminder-preserved",
        "metadata": {"route": "/study-planner"},
    })
    assert response.status_code == 201
    notification_id = response.json()["id"]
    assert client.get("/api/notifications", headers=headers).json()["items"] == []

    changed = client.put("/api/users/me", headers=headers, json={"persona": "student"})
    assert changed.status_code == 200
    visible = client.get("/api/notifications", headers=headers).json()
    assert visible["unread_count"] == 1
    assert visible["items"][0]["id"] == notification_id

    client.put("/api/users/me", headers=headers, json={"persona": "other"})
    assert client.get("/api/notifications", headers=headers).json()["items"] == []


def test_nonstudent_reminder_sweep_skips_exam_and_study_records() -> None:
    db = FakeDatabase()
    user_id = ObjectId()
    now = datetime(2026, 1, 5, 10, 0, tzinfo=timezone.utc)
    db[USERS_COLLECTION].insert_one({"_id": user_id, "persona": "freelancer"})
    db[USER_PREFERENCES_COLLECTION].insert_one({
        "user_id": user_id,
        "timezone": "UTC",
        "wake_up_time": "07:00",
        "notification_preferences": {
            "enabled": True,
            "quiet_hours_start": "22:00",
            "quiet_hours_end": "07:00",
            "categories": ["exams", "study"],
        },
    })
    db[STUDY_EXAMS_COLLECTION].insert_one({
        "user_id": user_id,
        "title": "Existing exam",
        "exam_date": "2026-01-10",
    })
    db[STUDY_SESSIONS_COLLECTION].insert_one({
        "user_id": user_id,
        "scheduled_date": "2026-01-04",
        "status": "Missed",
    })

    result = notification_service.generate_reminders(db, user_id, now)
    assert result["created"] == 0
    assert notification_service.list_notifications(db, user_id)["items"] == []


def test_reminders_are_grounded_idempotent_and_routed() -> None:
    db = FakeDatabase()
    user_id = ObjectId()
    db[USERS_COLLECTION].insert_one({"_id": user_id, "persona": "student"})
    now = datetime(2026, 1, 5, 10, 0, tzinfo=timezone.utc)
    db[USER_PREFERENCES_COLLECTION].insert_one({
        "user_id": user_id,
        "timezone": "UTC",
        "wake_up_time": "07:00",
        "notification_preferences": {
            "enabled": True,
            "deadline_reminders": True,
            "break_reminders": True,
            "upcoming_task_minutes_before": 15,
            "quiet_hours_start": "22:00",
            "quiet_hours_end": "07:00",
            "categories": ["tasks", "appointments", "goals", "habits", "exams", "study", "schedule"],
        },
    })
    db[TASKS_COLLECTION].insert_many([
        {
            "user_id": user_id,
            "title": "Overdue report",
            "status": "Pending",
            "deadline": now - timedelta(hours=1),
        },
        {
            "user_id": user_id,
            "title": "Upcoming report",
            "status": "In Progress",
            "deadline": now + timedelta(minutes=10),
        },
        {
            "user_id": user_id,
            "title": "Completed report",
            "status": "Completed",
            "deadline": now - timedelta(hours=1),
        },
    ])
    db[SCHEDULE_ITEMS_COLLECTION].insert_one({
        "user_id": user_id,
        "item_type": "appointment",
        "title": "Project meeting",
        "start_utc": now + timedelta(minutes=5),
    })
    db[GOALS_COLLECTION].insert_one({
        "user_id": user_id,
        "title": "Submit portfolio",
        "status": "Active",
        "target_date": "2026-01-06",
    })
    db[GOAL_MILESTONES_COLLECTION].insert_one({
        "user_id": user_id,
        "title": "Draft milestone",
        "target_date": "2026-01-04",
        "progress_percentage": 50,
    })
    db[ROUTINES_COLLECTION].insert_one({
        "user_id": user_id,
        "name": "Morning walk",
        "start_time": "10:10",
        "end_time": "10:30",
        "recurrence_days": ["Mon"],
        "is_active": True,
    })
    db[STUDY_EXAMS_COLLECTION].insert_one({
        "user_id": user_id,
        "title": "Physics exam",
        "exam_date": "2026-01-10",
    })
    db[STUDY_SESSIONS_COLLECTION].insert_one({
        "user_id": user_id,
        "scheduled_date": "2026-01-05",
        "start_time": "10:10",
        "status": "Scheduled",
    })
    db[STUDY_SESSIONS_COLLECTION].insert_one({
        "user_id": user_id,
        "scheduled_date": "2026-01-04",
        "status": "Scheduled",
    })
    db[STUDY_REVISIONS_COLLECTION].insert_one({
        "user_id": user_id,
        "scheduled_date": "2026-01-04",
        "status": "Missed",
    })
    db[SCHEDULES_COLLECTION].insert_one({
        "user_id": user_id,
        "schedule_date": "2026-01-05",
        "version": 2,
        "status": "approved",
        "created_at": now - timedelta(hours=1),
        "conflicts": [{
            "conflict_type": "availability",
            "severity": "warning",
            "message": "A scheduled item is outside preferred availability.",
        }],
    })

    result = notification_service.generate_reminders(db, user_id, now)
    items = notification_service.list_notifications(db, user_id)["items"]
    assert result["created"] == 12, [(item.category, item.title) for item in items]
    assert {item.category for item in items} == {
        "tasks", "appointments", "goals", "habits", "exams", "study", "schedule",
    }
    assert any(item.title == "Overdue task" for item in items)
    assert any(item.title == "Upcoming examination" for item in items)
    assert any(item.title == "Missed revision session" for item in items)
    assert any(item.title == "Schedule updated" for item in items)
    assert any(item.title == "Schedule conflict" for item in items)
    assert any(item.metadata.get("route", "").startswith("/tasks?search=") for item in items)
    assert notification_service.generate_reminders(db, user_id, now)["created"] == 0
    assert notification_service.list_notifications(db, user_id)["unread_count"] == 12


def test_reminder_generation_respects_quiet_hours_and_preferences() -> None:
    db = FakeDatabase()
    user_id = ObjectId()
    now = datetime(2026, 1, 5, 23, 30, tzinfo=timezone.utc)
    db[USER_PREFERENCES_COLLECTION].insert_one({
        "user_id": user_id,
        "timezone": "UTC",
        "notification_preferences": {
            "enabled": True,
            "quiet_hours_start": "22:00",
            "quiet_hours_end": "07:00",
            "categories": ["tasks"],
        },
    })
    db[TASKS_COLLECTION].insert_one({
        "user_id": user_id,
        "title": "Overdue report",
        "status": "Pending",
        "deadline": now - timedelta(hours=1),
    })
    quiet = notification_service.generate_reminders(db, user_id, now)
    assert quiet["created"] == 1
    queued = notification_service.list_notifications(db, user_id)["items"][0]
    assert queued.title == "Overdue task"
    assert queued.scheduled_for == "2026-01-06T07:00:00Z"

    prefs = db[USER_PREFERENCES_COLLECTION].find_one({"user_id": user_id})
    prefs["notification_preferences"]["quiet_hours_start"] = "00:00"
    prefs["notification_preferences"]["quiet_hours_end"] = "00:00"
    prefs["notification_preferences"]["deadline_reminders"] = False
    db[USER_PREFERENCES_COLLECTION].update_one(
        {"user_id": user_id}, {"$set": {"notification_preferences": prefs["notification_preferences"]}}
    )
    disabled = notification_service.generate_reminders(db, user_id, now)
    assert disabled["created"] == 0


def test_startup_reminder_generation_includes_task_users_without_preferences(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = FakeDatabase()
    user_id = ObjectId()
    now = datetime(2026, 1, 5, 23, 30, tzinfo=timezone.utc)
    monkeypatch.setattr(notification_service, "utc_now", lambda: now)
    db[TASKS_COLLECTION].insert_one({
        "user_id": user_id,
        "title": "Overdue project",
        "status": "Pending",
        "deadline": now - timedelta(hours=1),
    })
    db[TASKS_COLLECTION].insert_one({
        "user_id": user_id,
        "title": "Finished task",
        "status": "Completed",
        "deadline": now - timedelta(hours=1),
    })

    assert notification_service.generate_notifications_for_all_users(db) == 1
    items = notification_service.list_notifications(db, user_id)["items"]
    assert len(items) == 1
    assert items[0].title == "Overdue task"
    assert items[0].scheduled_for == "2026-01-06T07:00:00Z"
    assert notification_service.generate_notifications_for_all_users(db) == 0


def test_task_crud_persists_activity_notifications_only_after_success(client: TestClient) -> None:
    headers = auth_headers(client, "task-notifications-phase9@example.com")
    created = client.post("/api/tasks", headers=headers, json={"title": "Plan launch"})
    assert created.status_code == 201
    task = created.json()

    notifications = client.get("/api/notifications", headers=headers).json()
    assert notifications["unread_count"] == 1
    assert notifications["items"][0]["title"] == "Task created successfully"
    assert notifications["items"][0]["message"] == "Plan launch"
    assert notifications["items"][0]["metadata"]["task_id"] == task["id"]

    updated = client.patch(
        f"/api/tasks/{task['id']}",
        headers=headers,
        json={"title": "Plan product launch"},
    )
    assert updated.status_code == 200
    assert client.patch(
        f"/api/tasks/{task['id']}",
        headers=headers,
        json={"deadline": "2027-01-02T15:00:00Z"},
    ).status_code == 200

    failed = client.patch(
        "/api/tasks/not-an-object-id",
        headers=headers,
        json={"title": "Should not notify"},
    )
    assert failed.status_code == 400
    items = client.get("/api/notifications", headers=headers).json()["items"]
    titles = [item["title"] for item in items]
    assert "Task rescheduled" in titles
    assert "Task updated" in titles
    assert "Task created successfully" in titles
    assert any(item["title"] == "Task deadline approaching" for item in items)
    assert "2027" in next(item["message"] for item in items if item["title"] == "Task rescheduled")

    completed = client.patch(f"/api/tasks/{task['id']}/complete", headers=headers)
    assert completed.status_code == 200
    before_repeat = client.get("/api/notifications", headers=headers).json()["unread_count"]
    assert client.patch(f"/api/tasks/{task['id']}/complete", headers=headers).status_code == 200
    assert client.get("/api/notifications", headers=headers).json()["unread_count"] == before_repeat

    removable = client.post("/api/tasks", headers=headers, json={"title": "Remove draft"}).json()
    deleted = client.delete(f"/api/tasks/{removable['id']}", headers=headers)
    assert deleted.status_code == 204
    items = client.get("/api/notifications", headers=headers).json()["items"]
    assert items[0]["title"] == "Task deleted"
    assert items[1]["title"] == "Task created successfully"
    assert any(item["title"] == "Task completed" for item in items)


def test_due_today_and_scheduled_task_reminders_are_idempotent_and_rescheduled(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = FakeDatabase()
    user_id = ObjectId()
    now = datetime(2026, 1, 5, 10, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(notification_service, "utc_now", lambda: now)
    monkeypatch.setattr(task_service, "utc_now", lambda: now)
    db[USER_PREFERENCES_COLLECTION].insert_one({
        "user_id": user_id,
        "timezone": "UTC",
        "notification_preferences": {
            "enabled": True,
            "deadline_reminders": True,
            "upcoming_task_minutes_before": 15,
            "quiet_hours_start": "00:00",
            "quiet_hours_end": "00:00",
            "categories": ["tasks"],
        },
    })
    due_today = db[TASKS_COLLECTION].insert_one({
        "user_id": user_id,
        "title": "Submit report",
        "status": "Pending",
        "deadline": now.replace(hour=17),
        "created_at": now,
        "updated_at": now,
    }).inserted_id
    db[TASKS_COLLECTION].insert_one({
        "user_id": user_id,
        "title": "Client call",
        "status": "Pending",
        "start_time": now + timedelta(minutes=10),
        "deadline": now + timedelta(days=1),
    })
    db[TASKS_COLLECTION].insert_one({
        "user_id": user_id,
        "title": "Past deadline",
        "status": "Pending",
        "deadline": now - timedelta(minutes=10),
    })
    future_deadline = now + timedelta(days=2)
    db[TASKS_COLLECTION].insert_one({
        "user_id": user_id,
        "title": "Prepare presentation",
        "status": "In Progress",
        "deadline": future_deadline,
    })

    first = notification_service.generate_reminders(db, user_id, now)
    assert first["created"] == 5
    items = notification_service.list_notifications(db, user_id)["items"]
    assert {item.title for item in items} >= {
        "Task due today",
        "Scheduled task starting soon",
        "Overdue task",
        "Task deadline approaching",
    }
    future_alert = next(
        item for item in items
        if item.message.startswith('"Prepare presentation"')
    )
    assert future_alert.scheduled_for == (future_deadline - timedelta(minutes=15)).isoformat().replace("+00:00", "Z")
    assert notification_service.generate_reminders(db, user_id, now)["created"] == 0

    task_service.update_task(
        db,
        user_id,
        str(due_today),
        TaskUpdateRequest(deadline=now + timedelta(days=1, minutes=10)),
    )
    old_due_alert = next(
        doc for doc in db[NOTIFICATIONS_COLLECTION].find({"user_id": user_id})
        if doc.get("dedup_key", "").startswith("task-due-today:")
    )
    assert old_due_alert["is_dismissed"] is True
    assert old_due_alert["superseded"] is True
    active_titles = {
        item.title for item in notification_service.list_notifications(db, user_id)["items"]
    }
    assert "Task deadline approaching" in active_titles
    assert "Task due today" not in active_titles
    assert notification_service.generate_reminders(db, user_id, now)["created"] == 0


def test_planner_recommendations_are_user_requested_grounded_and_idempotent(monkeypatch: pytest.MonkeyPatch) -> None:
    db = FakeDatabase()
    user_id = ObjectId()
    db[USER_PREFERENCES_COLLECTION].insert_one({
        "user_id": user_id,
        "timezone": "UTC",
        "notification_preferences": {
            "enabled": True,
            "quiet_hours_start": "22:00",
            "quiet_hours_end": "07:00",
            "categories": ["planner"],
        },
    })
    db[TASKS_COLLECTION].insert_one({
        "user_id": user_id,
        "title": "Finish portfolio",
        "status": "Pending",
        "priority": "High",
    })
    recommendation = RecommendationItem(
        title="Prioritize Finish portfolio",
        reason="Your portfolio task is still unfinished.",
        category="Professional",
        priority="High",
        action_hint="Reserve a focus block for it.",
        grounded_in="Finish portfolio task in your planner",
    )
    monkeypatch.setattr(
        ai_service,
        "get_recommendations",
        lambda *_args, **_kwargs: AIRecommendationsResponse(
            source="fallback",
            fallback_used=True,
            recommendations=[recommendation],
            data_summary={"total_tasks": 1, "completed_tasks": 0, "active_goals": 0},
        ),
    )
    user = {"_id": user_id}
    first = notification_service.generate_recommendation_notifications(
        db, user, object(), datetime(2026, 1, 5, 10, 0, tzinfo=timezone.utc)
    )
    second = notification_service.generate_recommendation_notifications(
        db, user, object(), datetime(2026, 1, 5, 10, 5, tzinfo=timezone.utc)
    )
    assert first["created"] == 1
    assert first["source"] == "fallback"
    assert first["fallback_used"] is True
    assert second["created"] == 0
    assert len(db[NOTIFICATIONS_COLLECTION].find({"user_id": user_id})) == 1


def test_reminder_generation_analytics_and_report(client: TestClient) -> None:
    headers = auth_headers(client, "analytics-phase9@example.com", "student")
    task = client.post("/api/tasks", headers=headers, json={
        "title": "Finish report",
        "category": "Professional",
        "priority": "High",
        "deadline": "2026-12-24T23:59:00Z",
        "estimated_duration_minutes": 60,
        "actual_duration_minutes": 45,
    })
    assert task.status_code == 201

    reminder = client.post("/api/notifications/generate-reminders", headers=headers)
    assert reminder.status_code == 200

    analytics = client.post("/api/analytics/productivity", headers=headers, json={
        "start_date": "2026-12-01",
        "end_date": "2026-12-31",
        "compare_previous": True,
    })
    assert analytics.status_code == 200
    data = analytics.json()
    assert data["tasks"]["created"] == 1
    assert data["tasks"]["pending"] >= 0
    assert "completion_rate" in data["tasks"]
    assert "study" in data

    report = client.post("/api/analytics/reports", headers=headers, json={
        "report_type": "monthly",
        "start_date": "2026-12-01",
        "end_date": "2026-12-31",
        "compare_previous": True,
    })
    assert report.status_code == 200
    assert report.json()["report_type"] == "monthly"

    csv_report = client.get(
        "/api/analytics/reports/monthly/csv",
        headers=headers,
        params={"start_date": "2026-12-01", "end_date": "2026-12-31"},
    )
    assert csv_report.status_code == 200
    assert "section,metric,value" in csv_report.text
