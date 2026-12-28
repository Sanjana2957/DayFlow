import json
import logging
import re
import time
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from pydantic import BaseModel

from app.ai.fallback_parser import (
    build_fallback_recommendations,
    extract_duration_minutes,
    merge_clarification_context,
    parse_command_fallback,
)
from app.ai.groq_client import (
    AINotConfiguredError,
    AIRateLimitError,
    AIResponseValidationError,
    AIServiceError,
    GroqClient,
)
from app.ai.prompts import (
    COMMAND_PARSER_SYSTEM_PROMPT,
    GENERAL_CONVERSATION_SYSTEM_PROMPT,
    GENERAL_ASSISTANT_SYSTEM_PROMPT,
    RECOMMENDATIONS_SYSTEM_PROMPT,
)
from app.ai.semantic_search import OptionalSemanticSearch
from app.config import Settings
from app.database.collections import (
    GOALS_COLLECTION,
    ROUTINES_COLLECTION,
    STUDY_SUBJECTS_COLLECTION,
    STUDY_TOPICS_COLLECTION,
    STUDY_EXAMS_COLLECTION,
    STUDY_SESSIONS_COLLECTION,
    STUDY_REVISIONS_COLLECTION,
    TASKS_COLLECTION,
    USER_PREFERENCES_COLLECTION,
)
from app.monitoring.metrics import (
    AI_FALLBACKS_TOTAL,
    AI_MODEL_REQUESTS_TOTAL,
    AI_REQUEST_DURATION_SECONDS,
    AI_REQUESTS_TOTAL,
)
from app.schemas.ai import (
    AssistantTurn,
    AIChatRequest,
    AIChatResponse,
    AIRecommendationsResponse,
    AIStatusResponse,
    ConversationAnswer,
    RecommendationItem,
    TaskActionPreview,
    StructuredCommand,
    AI_NORMALIZATION_PREFIX,
)
from app.schemas.planner import PlannerGenerateRequest
from app.schemas.analytics import AnalyticsRequest
from app.scheduler.models import CandidateTask
from app.services.planner_service import generate_schedule_preview, get_weekly_schedule
from app.services import analytics_service
from app.services.task_service import _compute_effective_status
from app.utils.exceptions import AppError
from app.utils.object_id import parse_object_id

logger = logging.getLogger(__name__)


class _RecommendationsPayload(BaseModel):
    recommendations: List[RecommendationItem]


def _resolve_target_date(raw: Optional[str], fallback: date) -> date:
    if not raw:
        return fallback
    try:
        return date.fromisoformat(raw[:10])
    except ValueError:
        return fallback


def _get_user_context_summary(db: Any, user_id: Any) -> Dict[str, Any]:
    """Fetch minimum necessary user-owned records for AI grounding."""
    raw_tasks = list(db[TASKS_COLLECTION].find({"user_id": user_id}))
    raw_goals = list(db[GOALS_COLLECTION].find({"user_id": user_id}))

    tasks = []
    for doc in raw_tasks:
        tasks.append(
            {
                "title": doc["title"],
                "category": doc.get("category", "Personal"),
                "priority": doc.get("priority", "Medium"),
                "effective_status": _compute_effective_status(doc),
                "estimated_duration_minutes": int(doc.get("estimated_duration_minutes", 60)),
                "postpone_count": int(doc.get("postpone_count", 0)),
                "deadline": doc["deadline"].isoformat() if isinstance(doc.get("deadline"), datetime) else None,
            }
        )

    goals = [
        {
            "title": g["title"],
            "category": g.get("category", "Personal"),
            "status": g.get("status", "Active"),
            "progress_percentage": int(g.get("progress_percentage", 0)),
            "target_date": str(g.get("target_date", "")),
        }
        for g in raw_goals
    ]

    return {
        "tasks": tasks,
        "goals": goals,
        "stats": {
            "total_tasks": len(tasks),
            "completed_tasks": sum(1 for t in tasks if t["effective_status"] == "Completed"),
            "overdue_tasks": sum(1 for t in tasks if t["effective_status"] == "Overdue"),
            "postponed_tasks": sum(1 for t in tasks if t["postpone_count"] > 0),
            "active_goals": sum(1 for g in goals if g["status"] == "Active"),
        },
    }


def _planner_context_is_relevant(message: str, history: List[Any]) -> bool:
    generic_planner_description = re.search(
        r"\b(?:this|the)\s+planner\b|\busers\b",
        message,
        flags=re.IGNORECASE,
    )
    named_task_action = re.search(
        r"\b(?:complete|finish|mark|postpone|reschedule|move|update|delete)\b.{0,80}"
        r"\b(?:my|the)\s+(?:[\w'-]+\s+){0,6}[\w'-]+\b",
        message,
        flags=re.IGNORECASE,
    )
    if named_task_action:
        return True

    user_owned_planner_reference = re.search(
        r"\b(?:my|our)\s+(?:dashboard|tasks?|deadlines?|goals?|routines?|schedule|"
        r"calendar|workload|progress|productivity|availability|day|week|homework|"
        r"assignments?|study|exams?)\b",
        message,
        flags=re.IGNORECASE,
    )
    if generic_planner_description and not user_owned_planner_reference:
        return False

    planner_reference = re.compile(
        r"\b(?:my|our)\s+(?:dashboard|tasks?|deadlines?|goals?|routines?|schedule|"
        r"calendar|workload|progress|productivity|availability|day|week|homework|"
        r"assignments?|study|exams?)\b|"
        r"\b(?:unfinished|overdue|completed)\s+(?:tasks?|assignments?)\b|"
        r"\b(?:prioriti[sz]e|focus on|plan|organize|organise)\b.{0,50}"
        r"\b(?:tasks?|assignments?|goals?|schedule|today|tomorrow|week)\b|"
        r"\b(?:available time|free time|make time|fit in|am i free)\b|"
        r"\b(?:how many|what|which|when)\b.{0,50}\b(?:tasks?|deadlines?|goals?|routines?)\b",
        flags=re.IGNORECASE,
    )
    if planner_reference.search(message):
        return True

    follow_up = re.search(
        r"\b(?:it|that|those|them|the same|again|tomorrow|next week|what about)\b",
        message,
        flags=re.IGNORECASE,
    )
    if follow_up:
        recent_history = history[-6:]
        return any(
            planner_reference.search(turn.content)
            for turn in recent_history
        )
    return False


def _get_chat_planner_context(
    db: Any,
    user_id: Any,
    today: date,
    include_study: bool = True,
) -> Dict[str, Any]:
    """Build a bounded snapshot from records owned by the authenticated user."""
    raw_tasks = list(db[TASKS_COLLECTION].find({"user_id": user_id}))
    raw_goals = list(db[GOALS_COLLECTION].find({"user_id": user_id}))
    raw_routines = list(db[ROUTINES_COLLECTION].find({"user_id": user_id}))
    task_records = []
    for doc in raw_tasks:
        deadline = doc.get("deadline")
        completed_at = doc.get("completed_at")
        task_records.append(
            {
                "id": str(doc["_id"]),
                "title": str(doc.get("title", ""))[:200],
                "description": str(doc.get("description", ""))[:300],
                "category": doc.get("category", "Personal"),
                "priority": doc.get("priority", "Medium"),
                "status": _compute_effective_status(doc),
                "deadline": deadline.isoformat() if isinstance(deadline, datetime) else None,
                "estimated_duration_minutes": int(
                    doc.get("estimated_duration_minutes", 60)
                ),
                "actual_duration_minutes": doc.get("actual_duration_minutes"),
                "completed_at": (
                    completed_at.isoformat()
                    if isinstance(completed_at, datetime)
                    else None
                ),
                "postpone_count": int(doc.get("postpone_count", 0)),
            }
        )

    task_records.sort(
        key=lambda task: (
            task["status"] == "Completed",
            task["deadline"] is None,
            task["deadline"] or "",
        )
    )
    goals = [
        {
            "title": str(goal.get("title", ""))[:160],
            "category": goal.get("category", "Personal"),
            "status": goal.get("status", "Active"),
            "progress_percentage": int(goal.get("progress_percentage", 0)),
            "target_date": str(goal.get("target_date", ""))[:40],
        }
        for goal in raw_goals[:12]
    ]
    routines = [
        {
            "name": str(routine.get("name", ""))[:120],
            "start_time": routine.get("start_time"),
            "end_time": routine.get("end_time"),
            "recurrence_days": routine.get("recurrence_days", []),
            "category": routine.get("category", "Personal"),
            "is_active": bool(routine.get("is_active", True)),
        }
        for routine in raw_routines[:12]
    ]

    preferences = db[USER_PREFERENCES_COLLECTION].find_one({"user_id": user_id}) or {}
    subjects = list(db[STUDY_SUBJECTS_COLLECTION].find({"user_id": user_id})) if include_study else []
    topics = list(db[STUDY_TOPICS_COLLECTION].find({"user_id": user_id})) if include_study else []
    exams = list(db[STUDY_EXAMS_COLLECTION].find({"user_id": user_id})) if include_study else []
    revisions = list(db[STUDY_REVISIONS_COLLECTION].find({"user_id": user_id})) if include_study else []
    week_start = date.fromordinal(today.toordinal() - today.weekday())
    weekly = get_weekly_schedule(db, user_id, week_start)
    schedules = [
        {
            "date": day.schedule_date,
            "status": day.status,
            "scheduled_minutes": day.total_scheduled_minutes,
            "items": [
                {
                    "type": item.item_type,
                    "title": item.title,
                    "start": item.start_utc,
                    "end": item.end_utc,
                }
                for item in day.items[:20]
            ],
        }
        for day in weekly.days
    ]

    statuses = [_compute_effective_status(doc) for doc in raw_tasks]
    completed = sum(status == "Completed" for status in statuses)
    actual_durations = [
        int(doc["actual_duration_minutes"])
        for doc in raw_tasks
        if doc.get("actual_duration_minutes") is not None
    ]
    week_start = date.fromordinal(today.toordinal() - today.weekday())
    productivity_week = analytics_service.get_analytics(
        db,
        user_id,
        AnalyticsRequest(
            start_date=week_start,
            end_date=today,
            compare_previous=True,
        ),
    )
    context = {
        "tasks": task_records[:30],
        "goals": goals,
        "routines": routines,
        "study": {
            "subjects": [
                {
                    "id": str(s["_id"]),
                    "name": str(s.get("name", "")),
                    "difficulty": s.get("difficulty", "Medium"),
                    "confidence": int(s.get("confidence", 50)),
                    "priority": s.get("priority", "Medium"),
                }
                for s in subjects[:20]
            ],
            "topics": [
                {
                    "id": str(t["_id"]),
                    "subject_id": str(t.get("subject_id", "")),
                    "chapter": str(t.get("chapter", "")),
                    "title": str(t.get("title", "")),
                    "status": t.get("status", "Pending"),
                    "progress": int(t.get("progress", 0)),
                    "difficulty": t.get("difficulty", "Medium"),
                    "confidence": int(t.get("confidence", 50)),
                    "needs_review": bool(t.get("needs_review", False)),
                }
                for t in topics[:50]
            ],
            "examinations": [
                {"id": str(e["_id"]), "title": str(e.get("title", "")), "exam_date": str(e.get("exam_date", ""))}
                for e in exams[:20]
            ],
            "revision_sessions": [
                {"topic_id": str(r.get("topic_id", "")), "scheduled_date": str(r.get("scheduled_date", "")),
                 "status": r.get("status", "Scheduled")}
                for r in revisions[:30]
            ],
        },
        "preferences": {
            key: preferences[key]
            for key in (
                "timezone",
                "wake_up_time",
                "sleep_time",
                "daily_work_hours",
                "preferred_break_duration_minutes",
                "preferred_categories",
            )
            if key in preferences
        },
        "saved_schedules_this_week": schedules,
        "measured_productivity_period": productivity_week,
        "productivity_snapshot": {
            "task_count": len(raw_tasks),
            "completed_task_count": completed,
            "overdue_task_count": sum(status == "Overdue" for status in statuses),
            "completion_rate_percent": (
                round(completed / len(statuses) * 100, 1) if statuses else 0
            ),
            "average_recorded_actual_duration_minutes": (
                round(sum(actual_durations) / len(actual_durations), 1)
                if actual_durations
                else None
            ),
            "note": (
                "Calculated from current task records only; no historical productivity "
                "trend records are available to this assistant."
            ),
        },
    }
    if not include_study:
        context.pop("study", None)
    return context


def _is_supported_fallback_request(message: str, previous: Optional[StructuredCommand]) -> bool:
    if previous is not None and previous.needs_clarification:
        return True

    lower = message.lower()
    patterns = (
        r"\b(?:add|create|make)\b.{0,40}\b(?:task|to-do)\b",
        r"\bnew task\b",
        r"\bschedule a\b.{0,30}\b(?:task|meeting|appointment)\b",
        r"\bplan (?:my )?day\b",
        r"\badjust my schedule\b",
        r"\b(?:i have|schedule|add)\b.{0,40}\b(?:meeting|appointment)\b",
        r"\b(?:exam|revision|study plan)\b.{0,60}\b(?:plan|create|make|next|on)\b",
        r"\b(?:plan|create|make)\b.{0,50}\b(?:exam|revision|study plan)\b",
        r"\b(?:move|postpone|reschedule)\b.{0,40}\bunfinished\b",
        r"\b(?:recommend|prioritize|prioritise)\b.{0,40}\b(?:my tasks|today|my goals|workload)\b",
        r"\bwhat should i (?:focus on|prioritize|prioritise)\b.{0,40}\b(?:today|my tasks|this week)\b",
    )
    return any(re.search(pattern, lower) for pattern in patterns)


def _is_informational_message(message: str) -> bool:
    return bool(
        re.match(
            r"^(?:(?:how (?:do|can|should) i|why does|what does|what is|what are|"
            r"what happens|what if|explain|tell me about|describe)\b|"
            r"(?:(?:can|could|would) you\s+)?(?:please\s+)?"
            r"(?:explain|describe|tell me about|tell me how)\b)",
            message.strip().lower(),
        )
    )


def _is_explicit_planner_action_request(
    message: str,
    history: List[Any],
    previous: Optional[StructuredCommand],
) -> bool:
    informational = _is_informational_message(message)
    if previous is not None and previous.needs_clarification and not informational:
        return True

    text = message.strip().lower()
    if informational:
        return False

    explicit_patterns = (
        r"\b(?:add|create|save|remember|log)\b.{0,70}"
        r"\b(?:task|to-do|assignment|study session|reminder)\b",
        r"\b(?:mark|set)\b.{0,80}\b(?:my|the)\s+[\w][\w'-]*"
        r"(?:\s+[\w][\w'-]*){0,5}\s+(?:complete|completed|done|finished)\b",
        r"\b(?:postpone|reschedule|move)\b.{0,80}"
        r"\b(?:until|to|for|tomorrow|next\s+week)\b",
        r"\b(?:set|edit|update|change|delete|remove|complete|finish|mark|move|"
        r"postpone|reschedule)\b.{0,70}"
        r"\b(?:tasks?|assignments?|homework|goals?|routines?|deadlines?|schedule)\b",
        r"\b(?:create|make|plan|schedule|organize|organise|generate|build|prepare)\b.{0,70}"
        r"\b(?:my day|my week|my schedule|a schedule|study plan|revision plan|agenda)\b",
        r"\bi have\s+(?:a|an)\s+(?:meeting|appointment|class|exam)\b",
        r"\b(?:i need|i want|help me|please|can you)\b.{0,50}"
        r"\b(?:a study plan|a revision plan|plan my day|plan my week|"
        r"make time for|schedule time for)\b",
        r"\bwhat should i (?:prioriti[sz]e|focus on)\b.{0,50}"
        r"\b(?:today|this week|my tasks?|first)\b",
        r"\b(?:recommend|prioritize|prioritise)\b.{0,50}"
        r"\bmy\s+(?:tasks?|schedule|goals?|workload)\b",
        r"\b(?:show|get|give me)\b.{0,40}\b(?:planner )?recommendations\b",
    )
    if any(re.search(pattern, text) for pattern in explicit_patterns):
        return True

    ambiguous_imperative = re.match(
        r"^(?:please\s+)?(?:edit|update|change|delete|remove|complete|finish|"
        r"mark|move|postpone|reschedule)\b.{0,35}\b(?:it|that|those|them|one)\b",
        text,
    )
    if ambiguous_imperative:
        return True

    anaphoric_action = re.search(
        r"\b(?:edit|update|change|delete|remove|complete|finish|mark|move|"
        r"postpone|reschedule)\b.{0,30}\b(?:it|that|those|them)\b",
        text,
    )
    planner_history = any(
        re.search(r"\b(?:task|assignment|homework|goal|routine|schedule)\b", turn.content, re.I)
        for turn in history[-6:]
    )
    return bool(anaphoric_action and planner_history)


def get_ai_status(settings: Settings) -> AIStatusResponse:
    configured = settings.is_groq_configured
    semantic = OptionalSemanticSearch(settings)
    if configured:
        message = (
            f"Groq Cloud API key is configured (model: {settings.groq_model}). "
            "Provider reachability is checked when requests are made; unavailable responses "
            "fall back safely. Scheduling decisions remain validated by the deterministic Phase 5 engine."
        )
    else:
        message = (
            "GROQ_API_KEY is not configured. Running in deterministic fallback mode. "
            "All core scheduling and rule-based command parsing remain available."
        )

    return AIStatusResponse(
        configured=configured,
        available=configured,
        provider="groq" if configured else "deterministic-fallback",
        model=settings.groq_model,
        semantic_search_enabled=semantic.enabled,
        fallback_mode="deterministic-rule-based",
        message=message,
    )


def _fallback_reason_from_error(exc: Exception) -> str:
    if isinstance(exc, AINotConfiguredError):
        return "not_configured"
    if isinstance(exc, AIRateLimitError):
        return "rate_limit"
    if isinstance(exc, AIResponseValidationError):
        return "validation_error"
    if "timeout" in str(exc).lower():
        return "timeout"
    return "provider_error"


def _record_ai_metrics(
    *,
    action: str,
    provider: str,
    model: str,
    outcome: str,
    duration_seconds: Optional[float] = None,
    fallback_reason: Optional[str] = None,
) -> None:
    AI_REQUESTS_TOTAL.labels(
        action=action,
        provider=provider,
        outcome=outcome,
    ).inc()
    AI_MODEL_REQUESTS_TOTAL.labels(
        provider=provider,
        model=model,
        action=action,
        outcome=outcome,
    ).inc()
    if duration_seconds is not None:
        AI_REQUEST_DURATION_SECONDS.labels(
            action=action,
            provider=provider,
            outcome=outcome,
        ).observe(duration_seconds)
    if fallback_reason is not None:
        AI_FALLBACKS_TOTAL.labels(
            action=action,
            reason=fallback_reason,
        ).inc()


def parse_command(
    message: str,
    settings: Settings,
    default_date: Optional[date] = None,
    previous_command: Optional[StructuredCommand] = None,
) -> tuple[StructuredCommand, str, bool, Optional[str]]:
    """Parse natural-language command via Groq with safe deterministic fallback."""
    today = default_date or datetime.now(timezone.utc).date()
    client = GroqClient(settings)

    contextual = merge_clarification_context(previous_command, message, today)
    if contextual is not None:
        _record_ai_metrics(
            action="parse_command",
            provider="fallback",
            model="deterministic-rule-based",
            outcome="success",
            fallback_reason="clarification_context",
        )
        return contextual, "fallback", True, "Clarification answer merged using the deterministic parser."

    if client.is_configured:
        started = time.perf_counter()
        try:
            prompt_payload = json.dumps({
                "today": today.isoformat(),
                "user_request": message,
                "previous_command": (
                    previous_command.model_dump(mode="json") if previous_command else None
                ),
            })
            parsed = client.complete_structured(
                system_prompt=COMMAND_PARSER_SYSTEM_PROMPT,
                user_content=prompt_payload,
                response_model=StructuredCommand,
            )
            _record_ai_metrics(
                action="parse_command",
                provider="groq",
                model=settings.groq_model,
                outcome="success",
                duration_seconds=time.perf_counter() - started,
            )
            return parsed, "groq", False, None
        except AIServiceError as exc:
            logger.warning("Groq parse_command fallback triggered: %s", type(exc).__name__)
            _record_ai_metrics(
                action="parse_command",
                provider="groq",
                model=settings.groq_model,
                outcome="fallback",
                duration_seconds=time.perf_counter() - started,
                fallback_reason=_fallback_reason_from_error(exc),
            )
            warning = f"Groq AI unavailable ({exc}). Using deterministic fallback parser."
            return (
                parse_command_fallback(message, today, previous_command),
                "fallback",
                True,
                warning,
            )

    _record_ai_metrics(
        action="parse_command",
        provider="fallback",
        model="deterministic-rule-based",
        outcome="success",
        fallback_reason="not_configured",
    )
    return (
        parse_command_fallback(message, today, previous_command),
        "fallback",
        True,
        "GROQ_API_KEY is not configured; using deterministic fallback parser.",
    )


def get_recommendations(
    db: Any,
    current_user: Dict[str, Any],
    settings: Settings,
) -> AIRecommendationsResponse:
    """Return contextual recommendations grounded strictly in actual DB records."""
    ctx = _get_user_context_summary(db, current_user["_id"])
    client = GroqClient(settings)

    if client.is_configured and ctx["tasks"]:
        started = time.perf_counter()
        try:
            compact = {
                "stats": ctx["stats"],
                "top_tasks": ctx["tasks"][:12],
                "active_goals": [g for g in ctx["goals"] if g["status"] == "Active"][:6],
            }
            payload = client.complete_structured(
                system_prompt=RECOMMENDATIONS_SYSTEM_PROMPT,
                user_content=json.dumps(compact),
                response_model=_RecommendationsPayload,
            )
            _record_ai_metrics(
                action="recommendations",
                provider="groq",
                model=settings.groq_model,
                outcome="success",
                duration_seconds=time.perf_counter() - started,
            )
            return AIRecommendationsResponse(
                source="groq",
                fallback_used=False,
                recommendations=payload.recommendations,
                data_summary=ctx["stats"],
            )
        except AIServiceError as exc:
            logger.warning("Groq recommendations fallback triggered: %s", type(exc).__name__)
            _record_ai_metrics(
                action="recommendations",
                provider="groq",
                model=settings.groq_model,
                outcome="fallback",
                duration_seconds=time.perf_counter() - started,
                fallback_reason=_fallback_reason_from_error(exc),
            )
            warning = f"Groq AI unavailable ({exc}). Showing database-grounded deterministic recommendations."
            return AIRecommendationsResponse(
                source="fallback",
                fallback_used=True,
                recommendations=build_fallback_recommendations(ctx["tasks"], ctx["goals"]),
                data_summary=ctx["stats"],
                warning=warning,
            )

    _record_ai_metrics(
        action="recommendations",
        provider="fallback",
        model="deterministic-rule-based",
        outcome="success",
        fallback_reason="no_tasks" if client.is_configured else "not_configured",
    )
    warning = (
        None
        if ctx["tasks"] and client.is_configured
        else "Showing deterministic recommendations grounded in your actual database records."
    )
    return AIRecommendationsResponse(
        source="fallback",
        fallback_used=True,
        recommendations=build_fallback_recommendations(ctx["tasks"], ctx["goals"]),
        data_summary=ctx["stats"],
        warning=warning,
    )


def _build_preview_candidates(
    structured: StructuredCommand,
    db: Any,
    current_user: Dict[str, Any],
) -> List[CandidateTask]:
    existing_titles = {
        " ".join(str(doc.get("title", "")).casefold().split())
        for doc in db[TASKS_COLLECTION].find({"user_id": current_user["_id"]})
    }
    candidates: List[CandidateTask] = []
    for index, task in enumerate(structured.extracted_tasks):
        if " ".join(task.title.casefold().split()) in existing_titles:
            continue
        deadline = None
        if task.deadline:
            try:
                deadline = datetime.fromisoformat(task.deadline.replace("Z", "+00:00"))
                if deadline.tzinfo is None:
                    deadline = deadline.replace(tzinfo=timezone.utc)
            except ValueError:
                deadline = None

        start_time = None
        if task.start_time:
            try:
                start_time = datetime.fromisoformat(task.start_time.replace("Z", "+00:00"))
                if start_time.tzinfo is None:
                    start_time = start_time.replace(tzinfo=timezone.utc)
            except ValueError:
                start_time = None

        duration = int(task.estimated_duration_minutes or 60)
        if task.start_time and task.end_time:
            try:
                end_time = datetime.fromisoformat(task.end_time.replace("Z", "+00:00"))
                if end_time.tzinfo is None:
                    end_time = end_time.replace(tzinfo=timezone.utc)
                duration = max(5, int((end_time - start_time).total_seconds() // 60))
            except (ValueError, TypeError):
                pass

        candidates.append(
            CandidateTask(
                task_id=f"ai-candidate-{index + 1}",
                title=task.title,
                category=task.category,
                priority=task.priority,
                status="Pending",
                estimated_duration_minutes=duration,
                deadline=deadline,
                start_time=start_time,
                is_fixed=bool(task.is_fixed),
            )
        )
    return candidates


def _build_task_action_preview(
    db: Any,
    current_user: Dict[str, Any],
    structured: StructuredCommand,
    user_message: Optional[str] = None,
) -> Optional[TaskActionPreview]:
    if not structured.target_task_id:
        return None
    try:
        task_oid = parse_object_id(structured.target_task_id)
    except ValueError:
        return None

    doc = db[TASKS_COLLECTION].find_one(
        {"_id": task_oid, "user_id": current_user["_id"]}
    )
    if doc is None:
        return None

    current_fields = (
        "title",
        "description",
        "category",
        "priority",
        "status",
        "deadline",
        "start_time",
        "estimated_duration_minutes",
        "is_fixed",
    )
    current_values: Dict[str, Any] = {}
    for field in current_fields:
        value = doc.get(field)
        current_values[field] = value.isoformat() if isinstance(value, datetime) else value

    is_delete = structured.intent == "delete_task"
    proposed_changes = (
        {}
        if is_delete or structured.task_updates is None
        else structured.task_updates.model_dump(
            mode="json",
            exclude_unset=True,
            exclude_none=True,
        )
    )
    if (
        user_message
        and structured.intent == "update_task"
        and re.search(r"\b(?:reschedule|move)\b", user_message, re.IGNORECASE)
        and not re.search(r"\b(?:deadline|due date|due)\b", user_message, re.IGNORECASE)
        and re.search(
            r"\b\d{1,2}(?::\d{2})?\s*(?:am|pm)\b|\b\d{1,2}:\d{2}\b",
            user_message,
            re.IGNORECASE,
        )
    ):
        proposed_changes.pop("deadline", None)
    return TaskActionPreview(
        action="delete" if is_delete else "update",
        task_id=structured.target_task_id,
        title=str(doc.get("title", "")),
        current_values=current_values,
        proposed_changes=proposed_changes,
    )


def _message_mentions_task_title(message: str, tasks: List[Dict[str, Any]]) -> bool:
    normalized_message = " ".join(message.casefold().split())
    for task in tasks:
        title = " ".join(str(task.get("title", "")).casefold().split())
        if len(title) >= 4 and re.search(
            rf"(?<!\w){re.escape(title)}(?!\w)",
            normalized_message,
        ):
            return True
    return False


def _handle_structured_command(
    db: Any,
    current_user: Dict[str, Any],
    structured: StructuredCommand,
    settings: Settings,
    today: date,
    source: str,
    fallback_used: bool,
    warning: Optional[str],
    assistant_reply: Optional[str] = None,
    user_message: Optional[str] = None,
) -> AIChatResponse:
    if structured.intent == "create_study_plan" and current_user.get("persona") != "student":
        raise AppError(
            "Study planning is available only to student profiles.",
            status_code=403,
            error_code="student_profile_required",
        )
    if any(
        constraint.startswith(AI_NORMALIZATION_PREFIX)
        for constraint in structured.constraints
    ):
        warning = warning or (
            "Groq returned an unsupported task category or priority. A safe default "
            "was used; review the preview before confirming."
        )
    schedule_preview = None
    study_preview = None
    task_action_preview = None
    recommendations: List[RecommendationItem] = []
    response_type = "planner_action"

    if structured.needs_clarification or structured.intent in ("clarification", "unknown"):
        response_type = "clarification"
        reply = structured.clarification_question or assistant_reply or structured.summary
    elif structured.intent in ("plan_day", "adjust_schedule"):
        target = _resolve_target_date(structured.target_date, today)
        schedule_preview = generate_schedule_preview(
            db=db,
            current_user=current_user,
            payload=PlannerGenerateRequest(schedule_date=target),
            extra_candidates=_build_preview_candidates(
                structured,
                db,
                current_user,
            ),
        )
        reply = (
            f"Prepared a deterministic schedule preview for {target.isoformat()} "
            f"({schedule_preview.total_scheduled_minutes} min scheduled, "
            f"{len(schedule_preview.unscheduled)} unscheduled). "
            "Review and approve it below to save."
        )
    elif structured.intent == "create_study_plan":
        target = _resolve_target_date(structured.target_date, today)
        subject = next(
            (
                constraint.removeprefix("Subject: ").strip()
                for constraint in structured.constraints
                if constraint.startswith("Subject: ")
            ),
            None,
        )
        availability = next(
            (
                constraint
                for constraint in structured.constraints
                if constraint.startswith("Daily study availability:")
            ),
            None,
        )
        daily_minutes = 120
        if availability:
            match = re.search(r"(\d+)\s+minutes", availability)
            if match:
                daily_minutes = max(30, min(720, int(match.group(1))))

        days = []
        unscheduled_topics = []
        revision_candidates = []
        if subject:
            subjects = list(
                db[STUDY_SUBJECTS_COLLECTION].find({"user_id": current_user["_id"]})
            )
            wanted = subject.strip().casefold()
            allowed_ids = {
                str(item["_id"])
                for item in subjects
                if str(item.get("name", "")).strip().casefold() == wanted
            }
            topics = list(
                db[STUDY_TOPICS_COLLECTION].find({"user_id": current_user["_id"]})
            )
            topics = [
                topic for topic in topics
                if str(topic.get("subject_id")) in allowed_ids
                and topic.get("status") != "Completed"
                and int(topic.get("progress", 0)) < 100
            ]
            revision_candidates = [
                (str(topic.get("title", "Review topic")), int(topic.get("estimated_duration_minutes", 45)))
                for topic in topics
            ]
            unscheduled_topics = [title for title, _duration in revision_candidates]

        if not revision_candidates:
            revision_candidates = [
                ("Review core concepts", 45),
                ("Practice questions", 60),
                ("Final recall and weak-area review", 15),
            ]

        remaining_topics = list(revision_candidates)
        for offset in range((target - today).days + 1):
            if offset > 13:
                break
            day = today + timedelta(days=offset)
            items = []
            cursor = datetime(day.year, day.month, day.day, 9, 0, tzinfo=timezone.utc)
            remaining = daily_minutes
            while remaining_topics and remaining >= 5:
                title, requested_duration = remaining_topics.pop(0)
                duration = min(max(5, requested_duration), remaining)
                end = cursor + timedelta(minutes=duration)
                items.append({
                    "task_id": "",
                    "title": f"{subject}: {title}" if subject else title,
                    "item_type": "task",
                    "start_utc": cursor.isoformat().replace("+00:00", "Z"),
                    "end_utc": end.isoformat().replace("+00:00", "Z"),
                })
                remaining -= duration
                cursor = end
            if not items:
                break
            days.append({"date": day.isoformat(), "items": items, "conflicts": [], "available_minutes": remaining})

        if revision_candidates and unscheduled_topics:
            reason = f"Saved incomplete syllabus topics are used for {subject or 'this exam'}."
        elif subject:
            reason = (
                f"No saved syllabus topics were found for {subject}. This editable preview "
                "uses a general revision structure and does not claim syllabus completion."
            )
        else:
            reason = "No subject syllabus was supplied. This editable preview uses a general revision structure."

        study_preview = {
            "preview_token": "",
            "subject_name": subject,
            "editable": True,
            "start_date": today.isoformat(),
            "end_date": target.isoformat(),
            "days": days,
            "unscheduled_topics": unscheduled_topics if len(unscheduled_topics) > sum(len(day["items"]) for day in days) else [],
            "revision_sessions": [],
            "summary": {
                "reason": reason,
                "scheduled_items": sum(len(day["items"]) for day in days),
                "revision_sessions": 0,
                "scheduled_minutes": sum(
                    int(
                        (
                            datetime.fromisoformat(item["end_utc"].replace("Z", "+00:00"))
                            - datetime.fromisoformat(item["start_utc"].replace("Z", "+00:00"))
                        ).total_seconds()
                        // 60
                    )
                    for day in days
                    for item in day["items"]
                ),
            },
        }

        reply = (
            f"Prepared a {subject or 'exam'} revision-plan preview for "
            f"{today.isoformat()} through {target.isoformat()}. "
            "No study sessions or calendar records were saved; review and approve below."
        )
    elif structured.intent == "create_task":
        if structured.extracted_tasks:
            task = structured.extracted_tasks[0]
            duration_text = (
                f"{task.estimated_duration_minutes} min"
                if task.estimated_duration_minutes
                else "duration needed"
            )
            reply = (
                f"I extracted a task candidate: '{task.title}' "
                f"({task.category}, {task.priority}, {duration_text}). "
                "Review it and confirm before saving."
            )
        else:
            response_type = "clarification"
            reply = assistant_reply or "Please specify the task title and estimated duration."
    elif structured.intent == "postpone_unfinished":
        context = _get_user_context_summary(db, current_user["_id"])
        if user_message and _message_mentions_task_title(user_message, context["tasks"]):
            return AIChatResponse(
                source=source,
                fallback_used=fallback_used,
                response_type="clarification",
                reply=(
                    "This was interpreted as postponing all unfinished tasks, but your "
                    "message names a specific task. No preview was prepared. Please "
                    "clarify whether you mean that task only or all unfinished tasks."
                ),
                warning=warning,
            )
        unfinished = sum(
            1 for task in context["tasks"] if task["effective_status"] != "Completed"
        )
        target = _resolve_target_date(structured.target_date, today)
        schedule_preview = generate_schedule_preview(
            db=db,
            current_user=current_user,
            payload=PlannerGenerateRequest(schedule_date=target),
        )
        reply = (
            f"Found {unfinished} unfinished task(s). No tasks were moved automatically—"
            f"a preview was prepared for {target.isoformat()} for your approval."
        )
    elif structured.intent == "recommendations":
        rec_response = get_recommendations(
            db=db,
            current_user=current_user,
            settings=settings,
        )
        recommendations = rec_response.recommendations
        reply = (
            f"Generated {len(recommendations)} recommendation(s) grounded in your "
            "actual task and goal records."
        )
        if rec_response.warning:
            warning = rec_response.warning
    elif structured.intent in ("update_task", "delete_task"):
        if (
            structured.intent == "update_task"
            and structured.task_updates is not None
            and user_message
            and re.search(r"\bpostpone\b", user_message, re.IGNORECASE)
        ):
            updates = structured.task_updates.model_copy(update={"status": "Postponed"})
            structured = structured.model_copy(update={"task_updates": updates})
        task_action_preview = _build_task_action_preview(
            db,
            current_user,
            structured,
            user_message,
        )
        if task_action_preview is None:
            return AIChatResponse(
                source=source,
                fallback_used=fallback_used,
                response_type="clarification",
                reply="I couldn't match that to one of your tasks. Which task did you mean?",
                warning=warning,
            )
        if structured.intent == "delete_task":
            reply = (
                f"Preview: delete “{task_action_preview.title}”. "
                "Nothing has been deleted; confirm below to continue."
            )
        else:
            reply = (
                f"Preview: update “{task_action_preview.title}” with the changes shown below. "
                "Nothing has been changed; confirm below to continue."
            )
    else:
        response_type = "clarification"
        reply = assistant_reply or structured.summary

    return AIChatResponse(
        source=source,
        fallback_used=fallback_used,
        response_type=response_type,
        reply=reply,
        structured_command=structured,
        schedule_preview=schedule_preview,
        study_preview=study_preview,
        task_action_preview=task_action_preview,
        recommendations=recommendations,
        warning=warning,
    )


def _require_explicit_task_duration(
    turn: AssistantTurn,
    user_message: str,
) -> AssistantTurn:
    structured = turn.structured_command
    if structured is None or structured.intent != "create_task" or not structured.extracted_tasks:
        return turn

    explicit_duration = extract_duration_minutes(user_message)
    tasks = structured.extracted_tasks
    if explicit_duration is None:
        tasks = [
            task.model_copy(update={"estimated_duration_minutes": None})
            for task in tasks
        ]
        question = (
            structured.clarification_question
            or "How many minutes should I estimate for this task?"
        )
        command = structured.model_copy(
            update={
                "needs_clarification": True,
                "proposed_action": "ask_clarification",
                "clarification_question": question,
                "extracted_tasks": tasks,
            }
        )
        return turn.model_copy(
            update={
                "response_type": "clarification",
                "reply": question,
                "structured_command": command,
            }
        )

    if len(tasks) == 1 and tasks[0].estimated_duration_minutes != explicit_duration:
        tasks = [
            tasks[0].model_copy(
                update={"estimated_duration_minutes": explicit_duration}
            )
        ]
        structured = structured.model_copy(update={"extracted_tasks": tasks})
        return turn.model_copy(update={"structured_command": structured})
    return turn


def handle_ai_chat(
    db: Any,
    current_user: Dict[str, Any],
    payload: AIChatRequest,
    settings: Settings,
) -> AIChatResponse:
    """Answer general questions and route explicit planner actions through validated previews."""
    today = _resolve_target_date(payload.schedule_date, datetime.now(timezone.utc).date())
    if (
        payload.previous_command
        and payload.previous_command.needs_clarification
        and not _is_informational_message(payload.message)
    ):
        clarified = merge_clarification_context(
            payload.previous_command,
            payload.message,
            today,
        )
        if clarified is not None:
            _record_ai_metrics(
                action="chat",
                provider="fallback",
                model="deterministic-rule-based",
                outcome="success",
                fallback_reason="clarification_context",
            )
            return _handle_structured_command(
                db=db,
                current_user=current_user,
                structured=clarified,
                settings=settings,
                today=today,
                source="fallback",
                fallback_used=True,
                warning="Clarification merged using the deterministic planner parser.",
                user_message=payload.message,
            )

    client = GroqClient(settings)
    if client.is_configured:
        action_request = _is_explicit_planner_action_request(
            payload.message,
            payload.history,
            payload.previous_command,
        )
        planner_context = (
            _get_chat_planner_context(
                db,
                current_user["_id"],
                today,
                include_study=current_user.get("persona") == "student",
            )
            if _planner_context_is_relevant(payload.message, payload.history)
            else None
        )
        prompt_payload = json.dumps(
            {
                "today": today.isoformat(),
                "user_message": payload.message,
                "conversation_history": [
                    turn.model_dump() for turn in payload.history[-10:]
                ],
                "planner_context": planner_context,
                "previous_command": (
                    payload.previous_command.model_dump(mode="json")
                    if payload.previous_command
                    else None
                ),
            }
        )
        started = time.perf_counter()
        try:
            if not action_request:
                answer = client.complete_structured(
                    system_prompt=GENERAL_CONVERSATION_SYSTEM_PROMPT,
                    user_content=prompt_payload,
                    response_model=ConversationAnswer,
                )
                _record_ai_metrics(
                    action="chat",
                    provider="groq",
                    model=settings.groq_model,
                    outcome="success",
                    duration_seconds=time.perf_counter() - started,
                )
                return AIChatResponse(
                    source="groq",
                    fallback_used=False,
                    response_type="conversation",
                    reply=answer.reply,
                )

            turn = client.complete_structured(
                system_prompt=GENERAL_ASSISTANT_SYSTEM_PROMPT,
                user_content=prompt_payload,
                response_model=AssistantTurn,
            )
            turn = _require_explicit_task_duration(turn, payload.message)
            _record_ai_metrics(
                action="chat",
                provider="groq",
                model=settings.groq_model,
                outcome="success",
                duration_seconds=time.perf_counter() - started,
            )
            if turn.response_type == "conversation":
                return AIChatResponse(
                    source="groq",
                    fallback_used=False,
                    response_type="conversation",
                    reply=turn.reply,
                )
            if (
                turn.response_type == "clarification"
                and turn.structured_command is not None
                and not turn.structured_command.needs_clarification
            ):
                return AIChatResponse(
                    source="groq",
                    fallback_used=False,
                    response_type="clarification",
                    reply=turn.reply,
                )
            if turn.structured_command is None:
                return AIChatResponse(
                    source="groq",
                    fallback_used=False,
                    response_type="clarification",
                    reply=turn.reply,
                )
            return _handle_structured_command(
                db=db,
                current_user=current_user,
                structured=turn.structured_command,
                settings=settings,
                today=today,
                source="groq",
                fallback_used=False,
                warning=None,
                assistant_reply=turn.reply,
                user_message=payload.message,
            )
        except AIServiceError as exc:
            logger.warning("Groq chat request failed; fallback considered: %s", exc)
            _record_ai_metrics(
                action="chat",
                provider="groq",
                model=settings.groq_model,
                outcome="fallback",
                duration_seconds=time.perf_counter() - started,
                fallback_reason=_fallback_reason_from_error(exc),
            )
            warning = f"Groq AI unavailable ({exc})."
    else:
        warning = (
            "GROQ_API_KEY is not configured; general-purpose answers require Groq. "
            "Supported planner requests can still use deterministic fallback."
        )

    if _is_supported_fallback_request(payload.message, payload.previous_command):
        structured = parse_command_fallback(
            payload.message,
            today,
            payload.previous_command,
        )
        if structured.intent not in ("clarification", "unknown"):
            if not client.is_configured:
                _record_ai_metrics(
                    action="chat",
                    provider="fallback",
                    model="deterministic-rule-based",
                    outcome="success",
                    fallback_reason="not_configured",
                )
            return _handle_structured_command(
                db=db,
                current_user=current_user,
                structured=structured,
                settings=settings,
                today=today,
                source="fallback",
                fallback_used=True,
                warning=warning,
                user_message=payload.message,
            )

    _record_ai_metrics(
        action="chat",
        provider="fallback",
        model="deterministic-rule-based",
        outcome="fallback",
        fallback_reason="provider_unavailable" if client.is_configured else "not_configured",
    )
    unavailable_reply = (
        "I can answer general questions when the Groq assistant is available. It isn't "
        "available right now, so I can't provide a reliable general-purpose answer. "
        "Supported task extraction and deterministic schedule previews remain available."
    )
    return AIChatResponse(
        source="fallback",
        fallback_used=True,
        response_type="conversation",
        reply=unavailable_reply,
        warning=warning,
    )
