import json
import re
from copy import deepcopy
from pathlib import Path
from typing import Any, Dict, List
from unittest.mock import MagicMock, patch

import httpx
import pytest
from bson import ObjectId
from fastapi.testclient import TestClient
from pydantic import BaseModel
from pymongo.errors import PyMongoError

from app.ai.groq_client import (
    AINotConfiguredError,
    AIRateLimitError,
    AIResponseValidationError,
    AIServiceError,
    GroqClient,
)
from app.config import Settings, get_settings
from app.database.mongodb import MongoDBManager
from app.dependencies import get_db
from app.main import app
from app.monitoring.metrics import (
    AI_ERRORS_TOTAL,
    AI_FALLBACKS_TOTAL,
    AI_MODEL_REQUESTS_TOTAL,
    AI_REQUEST_DURATION_SECONDS,
    AI_REQUESTS_TOTAL,
    AUTH_EVENTS_TOTAL,
    DB_CONNECTED_GAUGE,
    DB_ERRORS_TOTAL,
    DB_OPERATION_DURATION_SECONDS,
    LLM_TOKENS_TOTAL,
)
from app.services import ai_service


class _SampleOutput(BaseModel):
    reply: str


class _InsertResult:
    def __init__(self, inserted_id: Any) -> None:
        self.inserted_id = inserted_id


class _FakeCollection:
    def __init__(self) -> None:
        self.docs: List[Dict[str, Any]] = []

    def _matches(self, doc: Dict[str, Any], query: Dict[str, Any]) -> bool:
        return all(doc.get(k) == v for k, v in query.items())

    def find_one(self, query: Dict[str, Any]) -> Dict[str, Any] | None:
        for doc in self.docs:
            if self._matches(doc, query):
                return deepcopy(doc)
        return None

    def insert_one(self, doc: Dict[str, Any]) -> _InsertResult:
        new_doc = deepcopy(doc)
        new_doc.setdefault("_id", ObjectId())
        self.docs.append(new_doc)
        return _InsertResult(new_doc["_id"])

    def insert_many(self, docs: List[Dict[str, Any]]) -> Any:
        return type("InsertManyResult", (), {"inserted_ids": [self.insert_one(d).inserted_id for d in docs]})()


class _FakeDB:
    def __init__(self) -> None:
        self.collections: Dict[str, _FakeCollection] = {}

    def __getitem__(self, name: str) -> _FakeCollection:
        return self.collections.setdefault(name, _FakeCollection())


def _make_client(db: _FakeDB | None = None) -> TestClient:
    test_db = db or _FakeDB()
    settings = Settings(
        ENVIRONMENT="test",
        JWT_SECRET_KEY="test-monitoring-secret-key-for-unit-tests-only",
        ENABLE_PROMETHEUS_METRICS=True,
        GROQ_API_KEY="",
    )
    app.dependency_overrides[get_db] = lambda: test_db
    app.dependency_overrides[get_settings] = lambda: settings
    return TestClient(app)


def test_metrics_endpoint_exports_all_custom_metrics_and_normalizes_paths() -> None:
    db = _FakeDB()
    client = _make_client(db)
    try:
        with client:
            # Hit a dynamic route and an unmatched route
            r_unmatched = client.get("/does-not-exist-random-probe-12345")
            assert r_unmatched.status_code == 404
            r_task = client.get("/api/tasks/507f1f77bcf86cd799439011")
            assert r_task.status_code in (401, 404)

            metrics = client.get("/metrics")
            assert metrics.status_code == 200
            body = metrics.text

            for metric_name in (
                "planner_http_requests_total",
                "planner_http_request_duration_seconds",
                "planner_auth_events_total",
                "planner_database_connected",
                "planner_database_operation_duration_seconds",
                "planner_database_errors_total",
                "planner_ai_requests_total",
                "planner_ai_request_duration_seconds",
                "planner_ai_errors_total",
                "planner_ai_fallbacks_total",
                "planner_ai_model_requests_total",
                "planner_llm_tokens_total",
            ):
                assert f"# HELP {metric_name}" in body, f"Missing metric {metric_name}"

            # Route labels must stay low-cardinality
            assert 'path="/unmatched"' in body
            assert "does-not-exist-random-probe-12345" not in body
            assert 'path="/api/tasks/{task_id}"' in body
            assert "507f1f77bcf86cd799439011" not in body

            # Cost metric must NOT be fabricated
            assert "planner_llm_estimated_cost_usd_total" not in body
    finally:
        app.dependency_overrides.clear()


def test_auth_metrics_recorded_without_sensitive_labels() -> None:
    db = _FakeDB()
    client = _make_client(db)
    email = "metrics-privacy-check@example.com"
    try:
        with client:
            before_reg_ok = AUTH_EVENTS_TOTAL.labels(action="register", outcome="success")._value.get()
            before_login_ok = AUTH_EVENTS_TOTAL.labels(action="login", outcome="success")._value.get()
            before_login_fail = AUTH_EVENTS_TOTAL.labels(action="login", outcome="failure")._value.get()

            r = client.post("/api/auth/register", json={
                "full_name": "Metrics User",
                "email": email,
                "password": "StrongPassword!1",
                "confirm_password": "StrongPassword!1",
                "persona": "other",
            })
            assert r.status_code == 201
            token = r.json()["access_token"]

            r_ok = client.post("/api/auth/login", json={"email": email, "password": "StrongPassword!1"})
            assert r_ok.status_code == 200

            r_bad = client.post("/api/auth/login", json={"email": email, "password": "WrongPassword!9"})
            assert r_bad.status_code == 401

            assert AUTH_EVENTS_TOTAL.labels(action="register", outcome="success")._value.get() == before_reg_ok + 1
            assert AUTH_EVENTS_TOTAL.labels(action="login", outcome="success")._value.get() == before_login_ok + 1
            assert AUTH_EVENTS_TOTAL.labels(action="login", outcome="failure")._value.get() == before_login_fail + 1

            metrics_text = client.get("/metrics").text
            assert email not in metrics_text
            assert "StrongPassword!1" not in metrics_text
            assert token not in metrics_text
    finally:
        app.dependency_overrides.clear()


def test_mongodb_ping_records_latency_and_errors() -> None:
    manager = MongoDBManager()
    manager.client = MagicMock()
    manager.db = MagicMock()
    manager.db.name = "test_db"

    before_count = DB_OPERATION_DURATION_SECONDS.labels(operation="ping")._sum.get()
    before_errors = DB_ERRORS_TOTAL.labels(operation="ping")._value.get()

    manager.client.admin.command.return_value = {"ok": 1}
    assert manager.ping()["status"] == "connected"
    assert DB_CONNECTED_GAUGE._value.get() == 1
    assert DB_OPERATION_DURATION_SECONDS.labels(operation="ping")._sum.get() >= before_count

    manager.client.admin.command.side_effect = PyMongoError("boom")
    assert manager.ping()["status"] == "disconnected"
    assert DB_CONNECTED_GAUGE._value.get() == 0
    assert DB_ERRORS_TOTAL.labels(operation="ping")._value.get() == before_errors + 1


def test_groq_client_records_tokens_only_when_valid_and_tracks_errors() -> None:
    settings = Settings(
        ENVIRONMENT="test",
        GROQ_API_KEY="gsk_test_key_for_monitoring_only",
        GROQ_MODEL="openai/gpt-oss-20b",
        GROQ_MAX_RETRIES=0,
    )
    client = GroqClient(settings)

    in_before = LLM_TOKENS_TOTAL.labels(provider="groq", model="openai/gpt-oss-20b", token_type="input")._value.get()
    out_before = LLM_TOKENS_TOTAL.labels(provider="groq", model="openai/gpt-oss-20b", token_type="output")._value.get()
    tot_before = LLM_TOKENS_TOTAL.labels(provider="groq", model="openai/gpt-oss-20b", token_type="total")._value.get()

    valid_resp = httpx.Response(
        200,
        json={
            "choices": [{"message": {"content": '{"reply": "hello"}'}}],
            "usage": {"prompt_tokens": 11, "completion_tokens": 7, "total_tokens": 18},
        },
    )
    with patch("httpx.Client.post", return_value=valid_resp):
        result = client.complete_structured("sys", "usr", _SampleOutput)
        assert result.reply == "hello"

    assert LLM_TOKENS_TOTAL.labels(provider="groq", model="openai/gpt-oss-20b", token_type="input")._value.get() == in_before + 11
    assert LLM_TOKENS_TOTAL.labels(provider="groq", model="openai/gpt-oss-20b", token_type="output")._value.get() == out_before + 7
    assert LLM_TOKENS_TOTAL.labels(provider="groq", model="openai/gpt-oss-20b", token_type="total")._value.get() == tot_before + 18

    # Missing / invalid usage must NOT increment token counters
    no_usage_resp = httpx.Response(
        200,
        json={
            "choices": [{"message": {"content": '{"reply": "no usage"}'}}],
            "usage": {"prompt_tokens": True, "completion_tokens": -5, "total_tokens": "bad"},
        },
    )
    with patch("httpx.Client.post", return_value=no_usage_resp):
        client.complete_structured("sys", "usr", _SampleOutput)

    assert LLM_TOKENS_TOTAL.labels(provider="groq", model="openai/gpt-oss-20b", token_type="input")._value.get() == in_before + 11
    assert LLM_TOKENS_TOTAL.labels(provider="groq", model="openai/gpt-oss-20b", token_type="output")._value.get() == out_before + 7
    assert LLM_TOKENS_TOTAL.labels(provider="groq", model="openai/gpt-oss-20b", token_type="total")._value.get() == tot_before + 18

    # Error counter increments for rate limit
    rl_before = AI_ERRORS_TOTAL.labels(provider="groq", error_type="rate_limit")._value.get()
    with patch("httpx.Client.post", return_value=httpx.Response(429, json={"error": {"message": "limit"}})):
        with pytest.raises(AIRateLimitError):
            client.complete_structured("sys", "usr", _SampleOutput)
    assert AI_ERRORS_TOTAL.labels(provider="groq", error_type="rate_limit")._value.get() == rl_before + 1

    # Unconfigured key increments not_configured
    nc_before = AI_ERRORS_TOTAL.labels(provider="groq", error_type="not_configured")._value.get()
    with pytest.raises(AINotConfiguredError):
        GroqClient(Settings(ENVIRONMENT="test", GROQ_API_KEY="")).complete_structured("sys", "usr", _SampleOutput)
    assert AI_ERRORS_TOTAL.labels(provider="groq", error_type="not_configured")._value.get() == nc_before + 1


def test_ai_service_records_duration_fallback_and_model_metrics() -> None:
    settings = Settings(ENVIRONMENT="test", GROQ_API_KEY="gsk_test_key", GROQ_MODEL="openai/gpt-oss-20b")

    fb_before = AI_FALLBACKS_TOTAL.labels(action="parse_command", reason="validation_error")._value.get()
    model_before = AI_MODEL_REQUESTS_TOTAL.labels(
        provider="groq", model="openai/gpt-oss-20b", action="parse_command", outcome="fallback"
    )._value.get()
    req_before = AI_REQUESTS_TOTAL.labels(action="parse_command", provider="groq", outcome="fallback")._value.get()
    dur_before = AI_REQUEST_DURATION_SECONDS.labels(
        action="parse_command", provider="groq", outcome="fallback"
    )._sum.get()

    with patch.object(GroqClient, "complete_structured", side_effect=AIResponseValidationError("bad json")):
        _parsed, source, fallback_used, _warning = ai_service.parse_command(
            "add a task to review notes for 30 minutes", settings
        )
    assert source == "fallback"
    assert fallback_used is True
    assert AI_FALLBACKS_TOTAL.labels(action="parse_command", reason="validation_error")._value.get() == fb_before + 1
    assert AI_MODEL_REQUESTS_TOTAL.labels(
        provider="groq", model="openai/gpt-oss-20b", action="parse_command", outcome="fallback"
    )._value.get() == model_before + 1
    assert AI_REQUESTS_TOTAL.labels(action="parse_command", provider="groq", outcome="fallback")._value.get() == req_before + 1
    assert AI_REQUEST_DURATION_SECONDS.labels(
        action="parse_command", provider="groq", outcome="fallback"
    )._sum.get() >= dur_before


def test_grafana_dashboard_json_and_promql_metric_references() -> None:
    dashboard_path = (
        Path(__file__).resolve().parents[2]
        / "monitoring"
        / "grafana"
        / "dashboards"
        / "dayflow-backend-monitoring.json"
    )
    assert dashboard_path.exists()
    data = json.loads(dashboard_path.read_text(encoding="utf-8"))
    assert data["title"] == "DayFlow Backend Monitoring"

    panel_titles = {p["title"] for p in data["panels"] if p.get("type") != "row"}
    required_titles = {
        "Total API Requests",
        "API Requests Per Second",
        "Average API Response Time",
        "P95 API Response Time",
        "API Error Rate",
        "Backend CPU Usage",
        "Backend Memory Usage",
        "AI Assistant Requests",
        "AI Success and Failure Rate",
        "AI Response Time",
        "LLM Token Usage",
        "Estimated LLM API Cost",
        "Authentication Events",
        "MongoDB Connection Status",
        "API Requests by Route",
    }
    assert required_titles.issubset(panel_titles)

    # Validate all referenced planner_* metric names exist in /metrics output
    # (except planner_llm_estimated_cost_usd_total which is intentionally unavailable)
    client = _make_client()
    try:
        with client:
            metrics_text = client.get("/metrics").text
    finally:
        app.dependency_overrides.clear()

    exported = set(re.findall(r"^# HELP (\S+)", metrics_text, flags=re.MULTILINE))
    referenced_planner = set()
    for panel in data["panels"]:
        for target in panel.get("targets", []):
            expr = target.get("expr", "")
            for name in re.findall(r"\b(planner_[a-z0-9_]+)\b", expr):
                base = re.sub(r"_(?:bucket|sum|count)$", "", name)
                referenced_planner.add(base)

    intentionally_unavailable = {"planner_llm_estimated_cost_usd_total"}
    missing = referenced_planner - exported - intentionally_unavailable
    assert not missing, f"Grafana references unexported metrics: {sorted(missing)}"
