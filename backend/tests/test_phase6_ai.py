import json
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List
from unittest.mock import MagicMock, patch

import httpx
import pytest
from bson import ObjectId
from fastapi.testclient import TestClient

from app.ai.groq_client import (
    AIResponseValidationError,
    AIRateLimitError,
    AIServiceError,
    GroqClient,
)
from app.config import Settings, get_settings
from app.dependencies import get_db
from app.main import app
from app.schemas.ai import AssistantTurn, ConversationAnswer, StructuredCommand
from app.ai.fallback_parser import merge_clarification_context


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
        self.name = "test_phase6_db"
        self._collections: Dict[str, FakeCollection] = {}

    def __getitem__(self, name: str) -> FakeCollection:
        if name not in self._collections:
            self._collections[name] = FakeCollection()
        return self._collections[name]


def _make_client(groq_key: str = "", max_retries: int = 1) -> tuple[TestClient, FakeDatabase]:
    fake_db = FakeDatabase()
    settings = Settings(
        ENVIRONMENT="test",
        JWT_SECRET_KEY="test-phase6-secret-key-for-unit-tests-only",
        JWT_ALGORITHM="HS256",
        ACCESS_TOKEN_EXPIRE_MINUTES=60,
        GROQ_API_KEY=groq_key,
        GROQ_MODEL="openai/gpt-oss-20b",
        GROQ_MAX_RETRIES=max_retries,
        ENABLE_SEMANTIC_SEARCH=False,
    )
    app.dependency_overrides[get_db] = lambda: fake_db
    app.dependency_overrides[get_settings] = lambda: settings
    return TestClient(app), fake_db


def _register(
    tc: TestClient,
    name: str,
    email: str,
    persona: str = "other",
) -> Dict[str, str]:
    resp = tc.post(
        "/api/auth/register",
        json={
            "full_name": name,
            "email": email,
            "password": "StrongPassword!1",
            "confirm_password": "StrongPassword!1",
            "persona": persona,
        },
    )
    assert resp.status_code == 201
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _mock_groq_response(status_code: int, body_obj: Dict[str, Any]) -> MagicMock:
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = body_obj
    return resp


def test_groq_client_posts_configured_model_and_validates_structured_response() -> None:
    settings = Settings(
        ENVIRONMENT="test",
        GROQ_API_KEY="gsk_fake_test_key_123456",
        GROQ_MODEL="openai/gpt-oss-20b",
        GROQ_MAX_RETRIES=0,
    )
    response = _mock_groq_response(
        200,
        {
            "choices": [
                {
                    "message": {
                        "content": json.dumps({
                            "intent": "create_task",
                            "summary": "Add mathematics task.",
                            "proposed_action": "confirm_task_creation",
                            "extracted_tasks": [{"title": "Mathematics"}],
                        })
                    }
                }
            ]
        },
    )
    mock_http = MagicMock()
    mock_http.__enter__.return_value.post.return_value = response

    with patch("app.ai.groq_client.httpx.Client", return_value=mock_http) as http_client:
        result = GroqClient(settings).complete_structured(
            "Return a structured command.",
            "Add a mathematics task.",
            StructuredCommand,
        )

    assert result.intent == "create_task"
    assert result.extracted_tasks[0].title == "Mathematics"
    request = mock_http.__enter__.return_value.post.call_args
    assert request.args[0] == "https://api.groq.com/openai/v1/chat/completions"
    assert request.kwargs["headers"]["Authorization"] == f"Bearer {settings.groq_api_key}"
    assert request.kwargs["json"]["model"] == settings.groq_model
    assert request.kwargs["json"]["response_format"] == {"type": "json_object"}
    assert http_client.call_args.kwargs["timeout"] == settings.groq_timeout_seconds


def test_groq_client_validates_general_assistant_turn() -> None:
    settings = Settings(
        ENVIRONMENT="test",
        GROQ_API_KEY="gsk_fake_test_key_123456",
        GROQ_MODEL="openai/gpt-oss-20b",
        GROQ_MAX_RETRIES=0,
    )
    response = _mock_groq_response(
        200,
        {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {
                                "response_type": "conversation",
                                "reply": "A black hole is a region of spacetime with intense gravity.",
                                "structured_command": None,
                            }
                        )
                    }
                }
            ]
        },
    )
    mock_http = MagicMock()
    mock_http.__enter__.return_value.post.return_value = response

    with patch("app.ai.groq_client.httpx.Client", return_value=mock_http):
        result = GroqClient(settings).complete_structured(
            "Answer as a general assistant.",
            "What is a black hole?",
            AssistantTurn,
        )

    assert result.response_type == "conversation"
    assert result.structured_command is None
    assert "intense gravity" in result.reply


def test_groq_client_normalizes_invalid_task_category_and_priority() -> None:
    settings = Settings(
        ENVIRONMENT="test",
        GROQ_API_KEY="gsk_fake_test_key_123456",
        GROQ_MODEL="openai/gpt-oss-20b",
        GROQ_MAX_RETRIES=0,
    )
    response = _mock_groq_response(
        200,
        {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {
                                "response_type": "planner_action",
                                "reply": "I prepared a task candidate.",
                                "structured_command": {
                                    "intent": "create_task",
                                    "summary": "Create a task.",
                                    "proposed_action": "confirm_task_creation",
                                    "extracted_tasks": [
                                        {
                                            "title": "Review quarterly report",
                                            "category": "Miscellaneous",
                                            "priority": "Urgent",
                                            "estimated_duration_minutes": 30,
                                        }
                                    ],
                                },
                            }
                        )
                    }
                }
            ]
        },
    )
    mock_http = MagicMock()
    mock_http.__enter__.return_value.post.return_value = response

    with patch("app.ai.groq_client.httpx.Client", return_value=mock_http):
        result = GroqClient(settings).complete_structured(
            "Return a structured assistant turn.",
            "Add a task to review the quarterly report.",
            AssistantTurn,
        )

    task = result.structured_command.extracted_tasks[0]
    assert task.category == "Personal"
    assert task.priority == "Medium"
    assert any("Invalid task category" in note for note in result.structured_command.constraints)
    assert any("Invalid task priority" in note for note in result.structured_command.constraints)


@pytest.mark.parametrize("answer", ["2", "2 hours", "two hours"])
def test_study_revision_clarification_accepts_short_hour_answers(answer: str) -> None:
    from datetime import date

    pending_subject = StructuredCommand(
        intent="create_study_plan",
        summary="Revision plan for physics needs daily study availability.",
        proposed_action="ask_clarification",
        needs_clarification=True,
        clarification_question="How many hours would you like to dedicate to physics revision each day?",
        target_date="2026-12-25",
        constraints=[
            "Subject: physics",
            "Exam date: 2026-12-25",
            "Create revision candidates only; save or approve them explicitly.",
        ],
    )
    completed = merge_clarification_context(pending_subject, answer, date(2026, 12, 23))
    assert completed is not None
    assert completed.needs_clarification is False
    assert completed.intent == "create_study_plan"
    assert completed.extracted_tasks
    assert all(task.subject_or_goal == "physics" for task in completed.extracted_tasks)
    assert all(task.estimated_duration_minutes == 120 for task in completed.extracted_tasks)


def test_study_revision_clarification_allows_subject_change_and_unrelated_switch() -> None:
    from datetime import date

    pending = StructuredCommand(
        intent="create_study_plan",
        summary="Revision plan needs the exam subject.",
        proposed_action="ask_clarification",
        needs_clarification=True,
        target_date="2026-12-25",
        constraints=["Exam date: 2026-12-25"],
    )
    changed = merge_clarification_context(pending, "chemistry", date(2026, 12, 23))
    assert changed is not None
    assert changed.needs_clarification is True
    assert any(item == "Subject: chemistry" for item in changed.constraints)

    unrelated = merge_clarification_context(changed, "What is the weather?", date(2026, 12, 23))
    assert unrelated is None


@pytest.mark.parametrize(
    ("status_code", "body", "error_type"),
    [
        (
            404,
            {
                "error": {
                    "type": "invalid_request_error",
                    "code": "model_not_found",
                    "message": "The requested model is not available.",
                }
            },
            AIServiceError,
        ),
        (429, {}, AIRateLimitError),
        (
            401,
            {"error": {"type": "authentication_error", "message": "Invalid API key."}},
            AIServiceError,
        ),
        (200, [], AIResponseValidationError),
        (200, {"choices": []}, AIResponseValidationError),
    ],
)
def test_groq_client_rejects_api_errors_and_malformed_response_shapes(
    status_code: int,
    body: Any,
    error_type: type[Exception],
) -> None:
    settings = Settings(
        ENVIRONMENT="test",
        GROQ_API_KEY="gsk_fake_test_key_123456",
        GROQ_MAX_RETRIES=0,
    )
    response = _mock_groq_response(status_code, body)
    mock_http = MagicMock()
    mock_http.__enter__.return_value.post.return_value = response

    with patch("app.ai.groq_client.httpx.Client", return_value=mock_http):
        with pytest.raises(error_type):
            GroqClient(settings).complete_structured(
                "Return a structured command.",
                "Plan my day.",
                StructuredCommand,
            )


def test_groq_http_error_logs_status_and_sanitized_body(caplog) -> None:
    api_key = "gsk_fake_test_key_123456"
    settings = Settings(
        ENVIRONMENT="test",
        GROQ_API_KEY=api_key,
        GROQ_MAX_RETRIES=0,
    )
    response = _mock_groq_response(
        404,
        {
            "error": {
                "type": "invalid_request_error",
                "code": "model_not_found",
                "message": f"Model unavailable for Bearer {api_key}",
            }
        },
    )
    mock_http = MagicMock()
    mock_http.__enter__.return_value.post.return_value = response

    with patch("app.ai.groq_client.httpx.Client", return_value=mock_http):
        with pytest.raises(AIServiceError, match="HTTP 404") as error:
            GroqClient(settings).complete_structured(
                "Return a structured command.",
                "Plan my day.",
                StructuredCommand,
            )

    assert "model_not_found" in str(error.value)
    assert api_key not in str(error.value)
    assert "HTTP 404" in caplog.text
    assert "model_not_found" in caplog.text
    assert "[REDACTED]" in caplog.text
    assert api_key not in caplog.text


def test_groq_client_handles_invalid_json_and_timeouts() -> None:
    settings = Settings(
        ENVIRONMENT="test",
        GROQ_API_KEY="gsk_fake_test_key_123456",
        GROQ_MAX_RETRIES=0,
    )
    invalid_json = _mock_groq_response(200, {})
    invalid_json.json.side_effect = json.JSONDecodeError("invalid", "{", 0)
    mock_http = MagicMock()
    mock_http.__enter__.return_value.post.return_value = invalid_json

    with patch("app.ai.groq_client.httpx.Client", return_value=mock_http):
        with pytest.raises(AIResponseValidationError):
            GroqClient(settings).complete_structured(
                "Return a structured command.",
                "Plan my day.",
                StructuredCommand,
            )

    mock_http.__enter__.return_value.post.side_effect = httpx.TimeoutException("timeout")
    with patch("app.ai.groq_client.httpx.Client", return_value=mock_http):
        with pytest.raises(AIServiceError, match="network error"):
            GroqClient(settings).complete_structured(
                "Return a structured command.",
                "Plan my day.",
                StructuredCommand,
            )


def test_ai_status_without_api_key_never_exposes_secrets() -> None:
    tc, _ = _make_client(groq_key="")
    with tc:
        res = tc.get("/api/ai/status")
        assert res.status_code == 200
        body = res.json()
        assert body["configured"] is False
        assert body["available"] is False
        assert body["provider"] == "deterministic-fallback"
        assert body["semantic_search_enabled"] is False
    app.dependency_overrides.clear()


def test_ai_status_reports_configured_model_without_claiming_live_reachability() -> None:
    tc, _ = _make_client(groq_key="gsk_fake_test_key_123456")
    with tc:
        res = tc.get("/api/ai/status")
        assert res.status_code == 200
        body = res.json()
        assert body["configured"] is True
        assert body["available"] is True
        assert body["provider"] == "groq"
        assert body["model"] == "openai/gpt-oss-20b"
        assert "reachability is checked when requests are made" in body["message"]
    app.dependency_overrides.clear()


def test_fallback_parse_chat_task_extraction_and_clarification() -> None:
    tc, _ = _make_client(groq_key="")
    with tc:
        headers = _register(tc, "Alice", "ai_alice@example.com", "student")

        # Task extraction with explicit duration
        resp = tc.post(
            "/api/ai/chat",
            json={"message": "Add a two-hour mathematics task for tomorrow."},
            headers=headers,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["source"] == "fallback"
        assert data["fallback_used"] is True
        cmd = data["structured_command"]
        assert cmd["intent"] == "create_task"
        assert cmd["extracted_tasks"][0]["estimated_duration_minutes"] == 120
        assert cmd["extracted_tasks"][0]["category"] == "Academic"
        # AI must NOT silently create task in DB
        assert tc.get("/api/tasks", headers=headers).json() == []

        # Missing duration asks concise clarification
        clar = tc.post(
            "/api/ai/chat",
            json={"message": "Add a task to clean my desk"},
            headers=headers,
        ).json()
        assert clar["structured_command"]["needs_clarification"] is True
        assert clar["structured_command"]["clarification_question"] is not None
        assert clar["structured_command"]["extracted_tasks"][0]["title"] == "clean my desk"

        # Plan my day triggers Phase 5 preview WITHOUT persisting
        tc.post(
            "/api/tasks",
            json={"title": "Study Physics", "priority": "High", "estimated_duration_minutes": 90},
            headers=headers,
        )
        plan = tc.post(
            "/api/ai/chat",
            json={"message": "Plan my day with three hours of studying.", "schedule_date": "2026-12-24"},
            headers=headers,
        ).json()
        assert plan["schedule_preview"] is not None
        assert plan["schedule_preview"]["status"] == "preview"
        assert any(
            item["title"] == "Academic focus block"
            for item in plan["schedule_preview"]["items"]
        )
        assert tc.get("/api/planner/daily?date=2026-12-24", headers=headers).json() is None
    app.dependency_overrides.clear()


def test_fallback_context_meeting_and_exam_workflows() -> None:
    tc, _ = _make_client(groq_key="")
    with tc:
        headers = _register(tc, "Alice", "ai_workflow@example.com", "student")

        clar = tc.post(
            "/api/ai/chat",
            json={"message": "Add a task to clean my desk"},
            headers=headers,
        ).json()
        assert clar["structured_command"]["needs_clarification"] is True
        merged = tc.post(
            "/api/ai/chat",
            json={
                "message": "90 minutes",
                "previous_command": clar["structured_command"],
            },
            headers=headers,
        ).json()
        assert merged["structured_command"]["needs_clarification"] is False
        assert merged["structured_command"]["extracted_tasks"][0]["estimated_duration_minutes"] == 90

        meeting = tc.post(
            "/api/ai/chat",
            json={
                "message": "I have a meeting tomorrow at 3pm for 30 minutes.",
                "schedule_date": "2026-12-24",
            },
            headers=headers,
        ).json()
        assert meeting["structured_command"]["needs_clarification"] is False
        assert meeting["schedule_preview"] is not None
        assert any(
            item["item_type"] == "appointment"
            for item in meeting["schedule_preview"]["items"]
        )

        exam = tc.post(
            "/api/ai/chat",
            json={
                "message": "I have an exam next Friday. Create a revision plan.",
                "schedule_date": "2026-12-23",
            },
            headers=headers,
        ).json()
        assert exam["response_type"] == "clarification"
        assert exam["structured_command"]["intent"] == "create_study_plan"
        assert exam["structured_command"]["needs_clarification"] is True
        assert "subject" in exam["structured_command"]["clarification_question"].lower()

        subject = tc.post(
            "/api/ai/chat",
            json={
                "message": "physics",
                "schedule_date": "2026-12-23",
                "previous_command": exam["structured_command"],
            },
            headers=headers,
        ).json()
        assert subject["response_type"] == "clarification"
        assert subject["structured_command"]["needs_clarification"] is True
        assert "hours" in subject["structured_command"]["clarification_question"].lower()

        final = tc.post(
            "/api/ai/chat",
            json={
                "message": "2",
                "schedule_date": "2026-12-23",
                "previous_command": subject["structured_command"],
            },
            headers=headers,
        ).json()
        assert final["structured_command"]["intent"] == "create_study_plan"
        assert final["structured_command"]["needs_clarification"] is False
        assert final["study_preview"] is not None
        assert final["study_preview"]["subject_name"] == "physics"
        assert final["study_preview"]["days"]
        assert "2" in final["structured_command"]["summary"]
    app.dependency_overrides.clear()


def test_nonstudent_ai_revision_plan_is_rejected() -> None:
    tc, _ = _make_client(groq_key="")
    with tc:
        headers = _register(tc, "Casey", "nonstudent_revision@example.com")
        response = tc.post(
            "/api/ai/chat",
            headers=headers,
            json={"message": "I have an exam next Friday. Create a revision plan."},
        )
        assert response.status_code == 403
        assert response.json()["error_code"] == "student_profile_required"
    app.dependency_overrides.clear()


def test_groq_structured_success_mocked() -> None:
    tc, _ = _make_client(groq_key="gsk_fake_test_key_123456")
    valid_json = {
        "intent": "create_task",
        "summary": "Add 120-minute mathematics study task for tomorrow.",
        "proposed_action": "confirm_task_creation",
        "needs_clarification": False,
        "clarification_question": None,
        "extracted_tasks": [
            {
                "title": "Mathematics Study",
                "description": "Focus on calculus",
                "category": "Academic",
                "priority": "High",
                "estimated_duration_minutes": 120,
                "deadline": "2026-12-24",
                "requested_date": "2026-12-24",
                "subject_or_goal": "Mathematics",
            }
        ],
        "target_date": "2026-12-24",
        "constraints": [],
        "confidence": 0.94,
    }
    parsed = AssistantTurn.model_validate({
        "response_type": "planner_action",
        "reply": "Task candidate preview.",
        "structured_command": valid_json,
    })
    with tc:
        headers = _register(tc, "Alice", "ai_groq@example.com")
        with patch(
            "app.ai.groq_client.GroqClient.complete_structured",
            return_value=parsed,
        ):
            res = tc.post(
                "/api/ai/chat",
                json={"message": "Add a two-hour mathematics task for tomorrow."},
                headers=headers,
            )
        assert res.status_code == 200
        body = res.json()
        assert body["source"] == "groq"
        assert body["fallback_used"] is False
        assert body["response_type"] == "planner_action"
        assert body["structured_command"]["extracted_tasks"][0]["title"] == "Mathematics Study"
        assert body["task_action_preview"] is None
        assert tc.get("/api/tasks", headers=headers).json() == []
    app.dependency_overrides.clear()


def test_groq_malformed_json_rate_limit_and_timeout_fallback() -> None:
    tc, _ = _make_client(groq_key="gsk_fake_test_key_123456", max_retries=1)
    with tc:
        headers = _register(tc, "Alice", "ai_err@example.com")

        # Malformed JSON triggers safe fallback
        with patch(
            "app.ai.groq_client.GroqClient.complete_structured",
            side_effect=AIResponseValidationError("malformed JSON"),
        ):
            r1 = tc.post("/api/ai/chat", json={"message": "Plan my day"}, headers=headers).json()
            assert r1["source"] == "fallback"
            assert r1["fallback_used"] is True
            assert "unavailable" in r1["warning"].lower()

        # HTTP 429 rate limit triggers fallback
        with patch(
            "app.ai.groq_client.GroqClient.complete_structured",
            side_effect=AIRateLimitError("rate limit"),
        ):
            r2 = tc.post("/api/ai/chat", json={"message": "Plan my day"}, headers=headers).json()
            assert r2["source"] == "fallback"
            assert r2["fallback_used"] is True

        # Timeout triggers fallback
        with patch(
            "app.ai.groq_client.GroqClient.complete_structured",
            side_effect=AIServiceError("Groq network timeout"),
        ):
            r3 = tc.post("/api/ai/chat", json={"message": "Plan my day"}, headers=headers).json()
            assert r3["source"] == "fallback"
            assert r3["fallback_used"] is True
    app.dependency_overrides.clear()


def test_recommendations_grounded_in_actual_records_and_isolated() -> None:
    tc, _ = _make_client(groq_key="")
    with tc:
        alice = _register(tc, "Alice", "rec_alice@example.com")
        bob = _register(tc, "Bob", "rec_bob@example.com")

        past = (datetime.now(timezone.utc) - timedelta(hours=4)).isoformat()
        t = tc.post(
            "/api/tasks",
            json={
                "title": "Overdue Lab Report",
                "category": "Academic",
                "priority": "Critical",
                "deadline": past,
            },
            headers=alice,
        ).json()
        tc.patch(
            f"/api/tasks/{t['id']}/postpone",
            json={"reason": "busy"},
            headers=alice,
        )
        tc.patch(
            f"/api/tasks/{t['id']}/postpone",
            json={"reason": "still busy"},
            headers=alice,
        )

        alice_recs = tc.post("/api/ai/recommendations", headers=alice).json()
        assert alice_recs["data_summary"]["overdue_tasks"] == 1
        assert any("Overdue Lab Report" in r["reason"] or "overdue" in r["title"].lower() for r in alice_recs["recommendations"])

        # Bob sees zero Alice tasks
        bob_recs = tc.post("/api/ai/recommendations", headers=bob).json()
        assert bob_recs["data_summary"]["total_tasks"] == 0
        assert all("Overdue Lab Report" not in r["title"] for r in bob_recs["recommendations"])
    app.dependency_overrides.clear()


def test_ai_endpoints_require_auth() -> None:
    tc, _ = _make_client(groq_key="")
    with tc:
        assert tc.post("/api/ai/chat", json={"message": "Plan my day"}).status_code == 401
        assert tc.post("/api/ai/parse-command", json={"message": "Plan my day"}).status_code == 401
        assert tc.post("/api/ai/recommendations").status_code == 401
    app.dependency_overrides.clear()


@pytest.mark.parametrize(
    ("message", "reply"),
    [
        ("Explain photosynthesis for a middle-school student.", "Plants use light to make food."),
        ("How do I debug a Python IndexError?", "Check the index against the list length."),
        ("Draft a polite email asking to reschedule an interview.", "Subject: Interview rescheduling"),
    ],
)
def test_groq_general_assistant_answers_without_planner_commands(
    message: str,
    reply: str,
) -> None:
    tc, _ = _make_client(groq_key="gsk_fake_test_key_123456")
    answer = ConversationAnswer(reply=reply)
    with tc:
        headers = _register(tc, "Alice", "general_ai@example.com")
        with patch(
            "app.ai.groq_client.GroqClient.complete_structured",
            return_value=answer,
        ) as complete:
            response = tc.post(
                "/api/ai/chat",
                json={"message": message},
                headers=headers,
            )

        assert response.status_code == 200
        body = response.json()
        assert body["response_type"] == "conversation"
        assert body["reply"] == reply
        assert body["structured_command"] is None
        complete.assert_called_once()
        assert complete.call_args.kwargs["response_model"] is ConversationAnswer
        assert complete.call_args.kwargs["system_prompt"].startswith(
            "You are the general-purpose conversational assistant"
        )
    app.dependency_overrides.clear()


def test_general_question_without_groq_does_not_enter_planner_parser() -> None:
    tc, _ = _make_client(groq_key="")
    with tc:
        headers = _register(tc, "Alice", "no_groq_general@example.com")
        with patch(
            "app.services.ai_service.parse_command_fallback",
            side_effect=AssertionError("general questions must not use planner fallback"),
        ) as fallback_parser:
            response = tc.post(
                "/api/ai/chat",
                json={"message": "Why does the Moon have phases?"},
                headers=headers,
            )

        assert response.status_code == 200
        body = response.json()
        assert body["response_type"] == "conversation"
        assert "general-purpose" in body["reply"]
        assert body["structured_command"] is None
        assert body["fallback_used"] is True
        fallback_parser.assert_not_called()
    app.dependency_overrides.clear()


def test_groq_general_question_failure_is_visible_and_does_not_parse_as_planner() -> None:
    tc, _ = _make_client(groq_key="gsk_fake_test_key_123456")
    with tc:
        headers = _register(tc, "Alice", "groq_general_error@example.com")
        with patch(
            "app.ai.groq_client.GroqClient.complete_structured",
            side_effect=AIServiceError("Groq API returned HTTP 503: temporary outage"),
        ):
            with patch(
                "app.services.ai_service.parse_command_fallback",
                side_effect=AssertionError("general questions must not use planner fallback"),
            ) as fallback_parser:
                response = tc.post(
                    "/api/ai/chat",
                    json={"message": "Explain how eclipses happen."},
                    headers=headers,
                )

        assert response.status_code == 200
        body = response.json()
        assert body["source"] == "fallback"
        assert body["fallback_used"] is True
        assert body["structured_command"] is None
        assert "HTTP 503" in body["warning"]
        fallback_parser.assert_not_called()
    app.dependency_overrides.clear()


def test_chat_sends_recent_turns_and_only_authenticated_users_planner_data() -> None:
    tc, fake_db = _make_client(groq_key="gsk_fake_test_key_123456")
    captured_payload: Dict[str, Any] = {}
    with tc:
        alice = _register(tc, "Alice", "context_alice@example.com")
        bob = _register(tc, "Bob", "context_bob@example.com")
        alice_task = tc.post(
            "/api/tasks",
            json={"title": "Alice biology review", "estimated_duration_minutes": 45},
            headers=alice,
        ).json()
        tc.post(
            "/api/tasks",
            json={"title": "Bob private interview prep", "estimated_duration_minutes": 60},
            headers=bob,
        )

        def respond(**kwargs):
            captured_payload.update(json.loads(kwargs["user_content"]))
            return ConversationAnswer(reply="You have one task.")

        with patch(
            "app.ai.groq_client.GroqClient.complete_structured",
            side_effect=respond,
        ):
            response = tc.post(
                "/api/ai/chat",
                json={
                    "message": "How are my tasks progressing?",
                    "history": [
                        {"role": "user", "content": "I added a biology review task."},
                        {"role": "assistant", "content": "I see that request."},
                    ],
                },
                headers=alice,
            )

        assert response.status_code == 200
        assert captured_payload["conversation_history"] == [
            {"role": "user", "content": "I added a biology review task."},
            {"role": "assistant", "content": "I see that request."},
        ]
        context_tasks = captured_payload["planner_context"]["tasks"]
        assert [task["id"] for task in context_tasks] == [alice_task["id"]]
        assert all("Bob" not in task["title"] for task in context_tasks)
        assert "saved_schedules_this_week" in captured_payload["planner_context"]
        assert "productivity_snapshot" in captured_payload["planner_context"]
        assert fake_db["tasks"].find_one({"title": "Bob private interview prep"}) is not None
    app.dependency_overrides.clear()


def test_general_conversation_cannot_be_routed_to_planner_recommendations() -> None:
    tc, _ = _make_client(groq_key="gsk_fake_test_key_123456")
    with tc:
        headers = _register(tc, "Alice", "general_route@example.com")
        with patch(
            "app.ai.groq_client.GroqClient.complete_structured",
            return_value=ConversationAnswer(
                reply="Artificial intelligence is the broader field; machine learning is one approach within it."
            ),
        ) as complete:
            with patch(
                "app.services.ai_service.get_recommendations",
                side_effect=AssertionError(
                    "ordinary questions must not trigger planner recommendations"
                ),
            ) as recommendations:
                response = tc.post(
                    "/api/ai/chat",
                    json={
                        "message": "Explain the difference between artificial intelligence and machine learning.",
                        "history": [
                            {"role": "user", "content": "What is artificial intelligence?"},
                            {"role": "assistant", "content": "It is a broad field."},
                        ],
                    },
                    headers=headers,
                )

        assert response.status_code == 200
        body = response.json()
        assert body["source"] == "groq"
        assert body["fallback_used"] is False
        assert body["response_type"] == "conversation"
        assert body["structured_command"] is None
        assert complete.call_args.kwargs["response_model"] is ConversationAnswer
        assert recommendations.call_count == 0
    app.dependency_overrides.clear()


def test_general_question_is_not_merged_into_pending_planner_clarification() -> None:
    tc, _ = _make_client(groq_key="gsk_fake_test_key_123456")
    pending_command = StructuredCommand(
        intent="create_task",
        summary="A task is awaiting its duration.",
        needs_clarification=True,
        clarification_question="How long will the task take?",
        extracted_tasks=[{"title": "Review notes"}],
    )
    with tc:
        headers = _register(tc, "Alice", "general_pending_clarification@example.com")
        with patch(
            "app.ai.groq_client.GroqClient.complete_structured",
            return_value=ConversationAnswer(
                reply="AI is the broader field; machine learning is one way systems learn patterns from data."
            ),
        ) as complete:
            with patch(
                "app.services.ai_service.merge_clarification_context",
                side_effect=AssertionError(
                    "an informational question must not be merged as task clarification"
                ),
            ) as merge_clarification:
                response = tc.post(
                    "/api/ai/chat",
                    json={
                        "message": "Explain the difference between artificial intelligence and machine learning.",
                        "previous_command": pending_command.model_dump(mode="json"),
                    },
                    headers=headers,
                )

        assert response.status_code == 200
        body = response.json()
        assert body["source"] == "groq"
        assert body["fallback_used"] is False
        assert body["response_type"] == "conversation"
        assert body["structured_command"] is None
        assert body["task_action_preview"] is None
        assert body["schedule_preview"] is None
        assert complete.call_args.kwargs["response_model"] is ConversationAnswer
        merge_clarification.assert_not_called()
    app.dependency_overrides.clear()


def test_groq_task_without_explicit_duration_clarifies_and_followup_stays_preview_only() -> None:
    tc, fake_db = _make_client(groq_key="gsk_fake_test_key_123456")
    groq_turn = AssistantTurn(
        response_type="planner_action",
        reply="I extracted a task candidate.",
        structured_command=StructuredCommand(
            intent="create_task",
            summary="Create a task.",
            proposed_action="confirm_task_creation",
            extracted_tasks=[
                {
                    "title": "Review quarterly report",
                    "category": "Miscellaneous",
                    "priority": "Urgent",
                    "estimated_duration_minutes": 45,
                }
            ],
        ),
    )
    with tc:
        headers = _register(tc, "Duration Test", "missing_duration@example.com")
        with patch(
            "app.ai.groq_client.GroqClient.complete_structured",
            return_value=groq_turn,
        ) as complete:
            response = tc.post(
                "/api/ai/chat",
                json={"message": "Add a task to review the quarterly report."},
                headers=headers,
            )

        assert response.status_code == 200
        body = response.json()
        assert body["source"] == "groq"
        assert body["fallback_used"] is False
        assert body["response_type"] == "clarification"
        assert body["structured_command"]["needs_clarification"] is True
        assert body["structured_command"]["proposed_action"] == "ask_clarification"
        assert body["structured_command"]["extracted_tasks"][0]["estimated_duration_minutes"] is None
        assert body["structured_command"]["extracted_tasks"][0]["title"] == "Review quarterly report"
        assert body["structured_command"]["extracted_tasks"][0]["category"] == "Personal"
        assert body["structured_command"]["extracted_tasks"][0]["priority"] == "Medium"
        assert "safe default" in body["warning"]
        assert "how many minutes" in body["reply"].lower()
        assert complete.call_count == 1
        assert fake_db["tasks"].find({}) == []

        followup = tc.post(
            "/api/ai/chat",
            json={
                "message": "30 minutes",
                "previous_command": body["structured_command"],
            },
            headers=headers,
        )
        assert followup.status_code == 200
        followup_body = followup.json()
        assert followup_body["response_type"] == "planner_action"
        assert followup_body["source"] == "fallback"
        assert followup_body["fallback_used"] is True
        assert followup_body["structured_command"]["extracted_tasks"][0]["estimated_duration_minutes"] == 30
        assert followup_body["schedule_preview"] is None
        assert fake_db["tasks"].find({}) == []
    app.dependency_overrides.clear()


def test_dashboard_question_uses_only_authenticated_planner_context() -> None:
    tc, fake_db = _make_client(groq_key="gsk_fake_test_key_123456")
    captured_payload: Dict[str, Any] = {}
    with tc:
        alice = _register(tc, "Alice", "dashboard_alice@example.com")
        bob = _register(tc, "Bob", "dashboard_bob@example.com")
        alice_task = tc.post(
            "/api/tasks",
            json={"title": "Alice dashboard task", "priority": "High"},
            headers=alice,
        ).json()
        bob_task = tc.post(
            "/api/tasks",
            json={"title": "Bob private dashboard task", "priority": "Critical"},
            headers=bob,
        ).json()

        def respond(**kwargs):
            captured_payload.update(json.loads(kwargs["user_content"]))
            return ConversationAnswer(reply="Your dashboard summarizes your planner records.")

        with patch(
            "app.ai.groq_client.GroqClient.complete_structured",
            side_effect=respond,
        ) as complete:
            with patch(
                "app.services.ai_service.get_recommendations",
                side_effect=AssertionError(
                    "dashboard questions must not trigger planner recommendations"
                ),
            ) as recommendations:
                response = tc.post(
                    "/api/ai/chat",
                    json={"message": "What is my dashboard showing today?"},
                    headers=alice,
                )

        assert response.status_code == 200
        body = response.json()
        assert body["source"] == "groq"
        assert body["fallback_used"] is False
        assert body["response_type"] == "conversation"
        assert body["structured_command"] is None
        assert body["schedule_preview"] is None
        assert body["task_action_preview"] is None
        assert body["recommendations"] == []
        assert complete.call_args.kwargs["response_model"] is ConversationAnswer
        context_tasks = captured_payload["planner_context"]["tasks"]
        assert [task["id"] for task in context_tasks] == [alice_task["id"]]
        assert all(task["id"] != bob_task["id"] for task in context_tasks)
        assert len(tc.get("/api/tasks", headers=alice).json()) == 1
        assert fake_db["tasks"].find_one({"_id": ObjectId(bob_task["id"])}) is not None
        recommendations.assert_not_called()
    app.dependency_overrides.clear()


@pytest.mark.parametrize(
    ("message", "task_updates", "expected_status", "expected_deadline"),
    [
        (
            "Mark my Target weekly report complete.",
            {"status": "Completed"},
            "Completed",
            None,
        ),
        (
            "Postpone my Target weekly report until December 27.",
            {"deadline": "2027-12-27T00:00:00Z"},
            "Postponed",
            "2027-12-27",
        ),
    ],
)
def test_groq_completion_and_postponement_requests_are_preview_only(
    message: str,
    task_updates: Dict[str, Any],
    expected_status: str,
    expected_deadline: str | None,
) -> None:
    tc, _ = _make_client(groq_key="gsk_fake_test_key_123456")
    with tc:
        headers = _register(tc, "Alice", "task_status_preview@example.com")
        task = tc.post(
            "/api/tasks",
            json={
                "title": "Target weekly report",
                "status": "Pending",
                "deadline": "2027-12-25T00:00:00Z",
            },
            headers=headers,
        ).json()
        before = tc.get(f"/api/tasks/{task['id']}", headers=headers).json()
        command = StructuredCommand.model_validate({
            "intent": "update_task",
            "summary": "Change the target task status or deadline.",
            "proposed_action": "confirm_task_update",
            "target_task_id": task["id"],
            "task_updates": task_updates,
        })
        turn = AssistantTurn(
            response_type="planner_action",
            reply="Review the proposed task change.",
            structured_command=command,
        )
        with patch(
            "app.ai.groq_client.GroqClient.complete_structured",
            return_value=turn,
        ) as complete:
            response = tc.post(
                "/api/ai/chat",
                json={"message": message},
                headers=headers,
            )

        assert response.status_code == 200
        body = response.json()
        assert body["source"] == "groq"
        assert body["fallback_used"] is False
        assert body["response_type"] == "planner_action"
        assert complete.call_args.kwargs["response_model"] is AssistantTurn
        prompt_payload = json.loads(complete.call_args.kwargs["user_content"])
        assert any(
            item["id"] == task["id"]
            for item in prompt_payload["planner_context"]["tasks"]
        )
        preview = body["task_action_preview"]
        assert preview["action"] == "update"
        assert preview["task_id"] == task["id"]
        assert preview["proposed_changes"]["status"] == expected_status
        if expected_deadline:
            assert preview["proposed_changes"]["deadline"].startswith(expected_deadline)
        after = tc.get(f"/api/tasks/{task['id']}", headers=headers).json()
        assert after["status"] == before["status"] == "Pending"
        assert after["deadline"] == before["deadline"]
        assert after["completed_at"] == before["completed_at"]
        assert after["postpone_count"] == before["postpone_count"] == 0
        assert body["schedule_preview"] is None
    app.dependency_overrides.clear()


def test_reschedule_preview_excludes_null_fields_and_preserves_deadline() -> None:
    tc, _ = _make_client(groq_key="gsk_fake_test_key_123456")
    with tc:
        headers = _register(tc, "Alice", "task_reschedule_preview@example.com")
        task = tc.post(
            "/api/tasks",
            json={
                "title": "Target weekly report",
                "priority": "High",
                "deadline": "2026-12-27T00:00:00Z",
            },
            headers=headers,
        ).json()
        before = tc.get(f"/api/tasks/{task['id']}", headers=headers).json()
        command = StructuredCommand.model_validate(
            {
                "intent": "update_task",
                "summary": "Reschedule the target task.",
                "proposed_action": "confirm_task_update",
                "target_task_id": task["id"],
                "task_updates": {
                    "title": None,
                    "description": None,
                    "category": None,
                    "priority": None,
                    "status": None,
                    "deadline": "2026-12-25T15:00:00Z",
                    "start_time": "2026-12-25T15:00:00Z",
                    "estimated_duration_minutes": None,
                    "actual_duration_minutes": None,
                    "is_fixed": None,
                },
            }
        )
        turn = AssistantTurn(
            response_type="planner_action",
            reply="Review the reschedule preview.",
            structured_command=command,
        )
        with patch(
            "app.ai.groq_client.GroqClient.complete_structured",
            return_value=turn,
        ):
            response = tc.post(
                "/api/ai/chat",
                json={
                    "message": "Reschedule my Target weekly report to tomorrow at 3 PM."
                },
                headers=headers,
            )

        assert response.status_code == 200
        body = response.json()
        assert body["response_type"] == "planner_action"
        assert body["task_action_preview"]["proposed_changes"] == {
            "start_time": "2026-12-25T15:00:00Z"
        }
        after = tc.get(f"/api/tasks/{task['id']}", headers=headers).json()
        assert after["deadline"] == before["deadline"]
        assert after["start_time"] == before["start_time"] is None
    app.dependency_overrides.clear()


def test_targeted_postponement_cannot_become_a_bulk_preview() -> None:
    tc, _ = _make_client(groq_key="gsk_fake_test_key_123456")
    with tc:
        headers = _register(tc, "Alice", "targeted_postpone_scope@example.com")
        target = tc.post(
            "/api/tasks",
            json={"title": "Target task", "status": "Pending"},
            headers=headers,
        ).json()
        other = tc.post(
            "/api/tasks",
            json={"title": "Other task", "status": "Pending"},
            headers=headers,
        ).json()
        before = [
            tc.get(f"/api/tasks/{task['id']}", headers=headers).json()
            for task in (target, other)
        ]
        broad_command = StructuredCommand.model_validate({
            "intent": "postpone_unfinished",
            "summary": "Postpone unfinished tasks.",
            "proposed_action": "suggest_postpone",
            "target_date": "2026-12-27",
        })
        turn = AssistantTurn(
            response_type="planner_action",
            reply="I will prepare a postponement preview.",
            structured_command=broad_command,
        )
        with patch(
            "app.ai.groq_client.GroqClient.complete_structured",
            return_value=turn,
        ):
            response = tc.post(
                "/api/ai/chat",
                json={"message": "Postpone my task 'Target task' until December 27."},
                headers=headers,
            )

        assert response.status_code == 200
        body = response.json()
        assert body["source"] == "groq"
        assert body["fallback_used"] is False
        assert body["response_type"] == "clarification"
        assert body["schedule_preview"] is None
        assert body["task_action_preview"] is None
        assert "No preview was prepared" in body["reply"]
        after = [
            tc.get(f"/api/tasks/{task['id']}", headers=headers).json()
            for task in (target, other)
        ]
        assert after == before
    app.dependency_overrides.clear()


def test_schedule_preview_does_not_duplicate_database_tasks_from_ai_candidates() -> None:
    tc, _ = _make_client(groq_key="gsk_fake_test_key_123456")
    with tc:
        headers = _register(tc, "Alice", "schedule_candidate_dedupe@example.com")
        existing = tc.post(
            "/api/tasks",
            json={
                "title": "Existing plan task",
                "status": "Pending",
                "estimated_duration_minutes": 30,
            },
            headers=headers,
        ).json()
        command = StructuredCommand.model_validate({
            "intent": "plan_day",
            "summary": "Prepare a schedule preview.",
            "proposed_action": "preview_schedule",
            "target_date": "2026-12-25",
            "extracted_tasks": [
                {
                    "title": "Existing plan task",
                    "estimated_duration_minutes": 30,
                },
                {
                    "title": "New preview item",
                    "estimated_duration_minutes": 20,
                },
            ],
        })
        turn = AssistantTurn(
            response_type="planner_action",
            reply="Review the schedule preview.",
            structured_command=command,
        )
        with patch(
            "app.ai.groq_client.GroqClient.complete_structured",
            return_value=turn,
        ):
            response = tc.post(
                "/api/ai/chat",
                json={
                    "message": "Plan my day with my tasks and add New preview item.",
                    "schedule_date": "2026-12-25",
                },
                headers=headers,
            )

        assert response.status_code == 200
        body = response.json()
        assert body["source"] == "groq"
        assert body["fallback_used"] is False
        assert body["schedule_preview"]["status"] == "preview"
        titles = [item["title"] for item in body["schedule_preview"]["items"]]
        assert titles.count("Existing plan task") == 1
        assert titles.count("New preview item") == 1
        assert tc.get(f"/api/tasks/{existing['id']}", headers=headers).json()["title"] == "Existing plan task"
        assert tc.get("/api/planner/daily?date=2026-12-25", headers=headers).json() is None
    app.dependency_overrides.clear()


def test_generic_planner_explanation_does_not_load_personal_records() -> None:
    tc, _ = _make_client(groq_key="gsk_fake_test_key_123456")
    with tc:
        headers = _register(tc, "Alice", "generic_planner_info@example.com")
        with patch(
            "app.ai.groq_client.GroqClient.complete_structured",
            return_value=ConversationAnswer(
                reply="The planner organizes tasks, deadlines, and available time into daily schedule previews."
            ),
        ) as complete:
            with patch(
                "app.services.ai_service._get_chat_planner_context",
                side_effect=AssertionError(
                    "generic planner explanations must not load personal records"
                ),
            ) as planner_context:
                with patch(
                    "app.services.ai_service.get_recommendations",
                    side_effect=AssertionError(
                        "generic planner explanations must not request recommendations"
                    ),
                ) as recommendations:
                    response = tc.post(
                        "/api/ai/chat",
                        json={
                            "message": (
                                "What are the main ways this planner helps users organize "
                                "their daily tasks and schedules?"
                            )
                        },
                        headers=headers,
                    )

        assert response.status_code == 200
        body = response.json()
        assert body["source"] == "groq"
        assert body["fallback_used"] is False
        assert body["response_type"] == "conversation"
        assert body["structured_command"] is None
        assert body["schedule_preview"] is None
        assert body["task_action_preview"] is None
        assert body["recommendations"] == []
        assert complete.call_args.kwargs["response_model"] is ConversationAnswer
        planner_context.assert_not_called()
        recommendations.assert_not_called()
    app.dependency_overrides.clear()


def test_task_update_is_previewed_and_foreign_task_reference_is_rejected() -> None:
    tc, _ = _make_client(groq_key="gsk_fake_test_key_123456")
    with tc:
        alice = _register(tc, "Alice", "action_alice@example.com")
        bob = _register(tc, "Bob", "action_bob@example.com")
        alice_task = tc.post(
            "/api/tasks",
            json={"title": "Alice physics homework", "priority": "Medium"},
            headers=alice,
        ).json()
        bob_task = tc.post(
            "/api/tasks",
            json={"title": "Bob private task"},
            headers=bob,
        ).json()

        own_command = StructuredCommand.model_validate({
            "intent": "update_task",
            "summary": "Raise the priority.",
            "proposed_action": "confirm_task_update",
            "target_task_id": alice_task["id"],
            "task_updates": {"priority": "High"},
        })
        with patch(
            "app.ai.groq_client.GroqClient.complete_structured",
            return_value=AssistantTurn(
                response_type="planner_action",
                reply="Preview the requested update.",
                structured_command=own_command,
            ),
        ):
            own_response = tc.post(
                "/api/ai/chat",
                json={"message": "Set my physics homework priority to high."},
                headers=alice,
            )

        assert own_response.status_code == 200
        own_body = own_response.json()
        assert own_body["task_action_preview"]["task_id"] == alice_task["id"]
        assert own_body["task_action_preview"]["current_values"]["priority"] == "Medium"
        assert own_body["task_action_preview"]["proposed_changes"] == {"priority": "High"}
        assert tc.get(f"/api/tasks/{alice_task['id']}", headers=alice).json()["priority"] == "Medium"

        foreign_command = StructuredCommand.model_validate({
            "intent": "delete_task",
            "summary": "Delete referenced task.",
            "proposed_action": "confirm_task_deletion",
            "target_task_id": bob_task["id"],
        })
        with patch(
            "app.ai.groq_client.GroqClient.complete_structured",
            return_value=AssistantTurn(
                response_type="planner_action",
                reply="Preview the requested deletion.",
                structured_command=foreign_command,
            ),
        ):
            foreign_response = tc.post(
                "/api/ai/chat",
                json={"message": "Delete my task."},
                headers=alice,
            )

        assert foreign_response.status_code == 200
        assert foreign_response.json()["response_type"] == "clarification"
        assert foreign_response.json()["task_action_preview"] is None
        assert tc.get(f"/api/tasks/{bob_task['id']}", headers=bob).status_code == 200
    app.dependency_overrides.clear()


def test_groq_ambiguous_request_returns_clarification_without_action() -> None:
    tc, _ = _make_client(groq_key="gsk_fake_test_key_123456")
    with tc:
        headers = _register(tc, "Alice", "ambiguous_ai@example.com")
        with patch(
            "app.ai.groq_client.GroqClient.complete_structured",
            return_value=AssistantTurn(
                response_type="clarification",
                reply="Which task do you mean?",
            ),
        ):
            response = tc.post(
                "/api/ai/chat",
                json={"message": "Delete that one."},
                headers=headers,
            )

        assert response.status_code == 200
        body = response.json()
        assert body["response_type"] == "clarification"
        assert body["structured_command"] is None
        assert body["task_action_preview"] is None
    app.dependency_overrides.clear()
