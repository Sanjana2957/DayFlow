from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List

import pytest
from bson import ObjectId
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.dependencies import get_db
from app.main import app
from app.scheduler.conflict_detector import detect_conflicts
from app.scheduler.engine import generate_daily_schedule
from app.scheduler.models import CandidateTask, ScheduleBlock
from app.scheduler.prioritizer import score_and_sort_tasks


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


class FakeDatabase:
    def __init__(self) -> None:
        self.name = "test_phase5_db"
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
        JWT_SECRET_KEY="test-phase5-secret-key-for-unit-tests-only",
        JWT_ALGORITHM="HS256",
        ACCESS_TOKEN_EXPIRE_MINUTES=60,
    )
    app.dependency_overrides[get_db] = lambda: fake_db
    app.dependency_overrides[get_settings] = lambda: settings
    with TestClient(app) as tc:
        yield tc
    app.dependency_overrides.clear()


def _register(client: TestClient, name: str, email: str) -> Dict[str, str]:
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
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_prioritizer_orders_critical_urgent_and_postponed_first() -> None:
    now = datetime(2026, 12, 23, 8, 0, tzinfo=timezone.utc)
    tasks = [
        CandidateTask("low", "Watch movie", "Leisure", "Low", "Pending", 60),
        CandidateTask(
            "crit",
            "Submit thesis",
            "Academic",
            "Critical",
            "Pending",
            120,
            deadline=now + timedelta(hours=6),
        ),
        CandidateTask(
            "med_post",
            "Tax form",
            "Personal",
            "Medium",
            "Postponed",
            30,
            postpone_count=3,
        ),
    ]
    ordered = score_and_sort_tasks(tasks, reference_now=now, active_goal_categories={"Academic"})
    assert ordered[0].task_id == "crit"
    assert ordered[-1].task_id == "low"
    assert "Critical priority" in ordered[0].priority_explanation
    assert "postponed 3x" in ordered[1].priority_explanation


def test_fixed_appointment_10_to_11_never_overlapped() -> None:
    target = date(2026, 12, 24)
    appt_start = datetime(2026, 12, 24, 10, 0, tzinfo=timezone.utc)
    appt_end = datetime(2026, 12, 24, 11, 0, tzinfo=timezone.utc)

    tasks = [
        CandidateTask(
            "appt",
            "Doctor Appointment",
            "Health",
            "Critical",
            "Pending",
            60,
            start_time=appt_start,
            is_fixed=True,
        ),
        CandidateTask("t1", "Deep Work 1", "Professional", "High", "Pending", 90),
        CandidateTask("t2", "Deep Work 2", "Professional", "High", "Pending", 90),
        CandidateTask("t3", "Admin Review", "Personal", "Medium", "Pending", 60),
    ]
    result = generate_daily_schedule(
        target_date=target,
        tasks=tasks,
        routines=[],
        tz_name="UTC",
        wake_up_time="09:00",
        sleep_time="17:00",
        daily_work_hours=7.0,
        preferred_break_duration_minutes=15,
        reference_now=datetime(2026, 12, 24, 8, 0, tzinfo=timezone.utc),
    )

    # Confirm appointment stayed pinned at 10:00-11:00
    appts = [i for i in result.items if i.item_type == "appointment"]
    assert len(appts) == 1
    assert appts[0].start_utc == appt_start
    assert appts[0].end_utc == appt_end

    # Confirm NO other item overlaps 10:00-11:00
    for item in result.items:
        if item.task_id == "appt":
            continue
        overlaps = item.start_utc < appt_end and appt_start < item.end_utc
        assert not overlaps, f"{item.title} overlapped 10:00-11:00 appointment!"

    assert not any(c.severity == "error" for c in result.conflicts)
    assert result.total_break_minutes > 0


def test_completed_task_preserved_and_not_rescheduled() -> None:
    target = date(2026, 12, 24)
    done_start = datetime(2026, 12, 24, 9, 0, tzinfo=timezone.utc)
    tasks = [
        CandidateTask(
            "done1",
            "Morning Standup",
            "Professional",
            "Medium",
            "Completed",
            30,
            start_time=done_start,
        ),
        CandidateTask("done2", "Old Completed Task", "Personal", "Low", "Completed", 45),
        CandidateTask("todo1", "Write Report", "Professional", "High", "Pending", 60),
    ]
    result = generate_daily_schedule(
        target_date=target,
        tasks=tasks,
        routines=[],
        tz_name="UTC",
        wake_up_time="08:00",
        sleep_time="18:00",
        daily_work_hours=6.0,
    )
    preserved = [i for i in result.items if i.item_type == "completed"]
    assert len(preserved) == 1
    assert preserved[0].task_id == "done1"
    assert preserved[0].locked is True
    # Old completed task without start_time on target_date must NOT be rescheduled
    assert all(i.task_id != "done2" for i in result.items)


def test_insufficient_available_time_reports_unscheduled() -> None:
    target = date(2026, 12, 24)
    tasks = [
        CandidateTask("t1", "Task 1", "Academic", "Critical", "Pending", 120),
        CandidateTask("t2", "Task 2", "Academic", "High", "Pending", 120),
        CandidateTask("t3", "Task 3", "Personal", "Low", "Pending", 90),
    ]
    result = generate_daily_schedule(
        target_date=target,
        tasks=tasks,
        routines=[],
        tz_name="UTC",
        wake_up_time="09:00",
        sleep_time="13:00",
        daily_work_hours=4.0,
        preferred_break_duration_minutes=15,
    )
    assert result.feasible is False
    assert len(result.unscheduled) >= 1
    assert any(u.task_id == "t3" for u in result.unscheduled)
    assert "Exceeds" in result.unscheduled[0].reason or "No continuous" in result.unscheduled[0].reason


def test_timezone_handling_asia_kolkata() -> None:
    # Asia/Kolkata is UTC+05:30; 09:00 IST == 03:30 UTC
    target = date(2026, 12, 24)
    tasks = [CandidateTask("t1", "Study Session", "Academic", "High", "Pending", 60)]
    result = generate_daily_schedule(
        target_date=target,
        tasks=tasks,
        routines=[],
        tz_name="Asia/Kolkata",
        wake_up_time="09:00",
        sleep_time="18:00",
        daily_work_hours=6.0,
    )
    first_task = next(i for i in result.items if i.item_type == "task")
    assert first_task.start_utc.hour == 3
    assert first_task.start_utc.minute == 30


def test_conflict_detector_flags_overlaps_and_invalid_ranges() -> None:
    a = ScheduleBlock(
        item_type="appointment",
        title="Meeting",
        start_utc=datetime(2026, 12, 24, 10, 0, tzinfo=timezone.utc),
        end_utc=datetime(2026, 12, 24, 11, 0, tzinfo=timezone.utc),
    )
    b = ScheduleBlock(
        item_type="task",
        title="Coding",
        start_utc=datetime(2026, 12, 24, 10, 30, tzinfo=timezone.utc),
        end_utc=datetime(2026, 12, 24, 11, 30, tzinfo=timezone.utc),
    )
    c = ScheduleBlock(
        item_type="task",
        title="Broken",
        start_utc=datetime(2026, 12, 24, 14, 0, tzinfo=timezone.utc),
        end_utc=datetime(2026, 12, 24, 13, 0, tzinfo=timezone.utc),
    )
    conflicts = detect_conflicts([a, b, c])
    types = {cf.conflict_type for cf in conflicts}
    assert "overlap_appointment" in types
    assert "invalid_time_range" in types


def test_planner_preview_approve_version_history_and_isolation(client: TestClient) -> None:
    alice = _register(client, "Alice", "p5_alice@example.com")
    bob = _register(client, "Bob", "p5_bob@example.com")

    client.post(
        "/api/tasks",
        json={"title": "Prepare slides", "priority": "High", "estimated_duration_minutes": 60},
        headers=alice,
    )

    # Generate returns preview (NOT persisted yet)
    gen = client.post("/api/planner/generate", json={"schedule_date": "2026-12-24"}, headers=alice)
    assert gen.status_code == 200
    preview = gen.json()
    assert preview["status"] == "preview"
    assert client.get("/api/planner/daily?date=2026-12-24", headers=alice).json() is None

    # Approve persists version 1
    app1 = client.post("/api/planner/approve", json=preview, headers=alice)
    assert app1.status_code == 201
    assert app1.json()["status"] == "approved"
    assert app1.json()["version"] == 1

    # Approve again creates version 2 and archives version 1
    app2 = client.post("/api/planner/approve", json=preview, headers=alice)
    assert app2.status_code == 201
    assert app2.json()["version"] == 2

    history = client.get("/api/planner/history?date=2026-12-24", headers=alice).json()
    assert len(history) == 2
    assert history[0]["version"] == 2 and history[0]["status"] == "approved"
    assert history[1]["version"] == 1 and history[1]["status"] == "archived"

    # Weekly retrieval
    weekly = client.get("/api/planner/weekly?start_date=2026-12-24", headers=alice).json()
    assert len(weekly["days"]) == 1

    # Validate endpoint rejects overlapping conflict
    bad_val = client.post(
        "/api/planner/validate",
        json={
            "schedule_date": "2026-12-24",
            "items": [
                {
                    "item_type": "appointment",
                    "title": "Fixed Call",
                    "start_utc": "2026-12-24T10:00:00Z",
                    "end_utc": "2026-12-24T11:00:00Z",
                },
                {
                    "item_type": "task",
                    "title": "Overlap Task",
                    "start_utc": "2026-12-24T10:30:00Z",
                    "end_utc": "2026-12-24T11:30:00Z",
                },
            ],
        },
        headers=alice,
    ).json()
    assert bad_val["valid"] is False

    # User isolation: Bob cannot see Alice's saved schedule
    assert client.get("/api/planner/daily?date=2026-12-24", headers=bob).json() is None
    assert client.get("/api/planner/history?date=2026-12-24", headers=bob).json() == []
