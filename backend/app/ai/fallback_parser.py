import re
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional

from app.schemas.ai import ExtractedTask, RecommendationItem, StructuredCommand

WORD_NUMBERS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "half": 0.5,
}


def extract_duration_minutes(text: str) -> Optional[int]:
    lower = text.lower()
    bare_number = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(?:hours?|hrs?)?\s*", lower)
    if bare_number:
        return max(5, min(1440, int(float(bare_number.group(1)) * 60)))
    bare_word = re.fullmatch(r"\s*(one|two|three|four|five|six|half)\s*(?:hours?|hrs?)?\s*", lower)
    if bare_word:
        return max(5, min(1440, int(WORD_NUMBERS[bare_word.group(1)] * 60)))
    # Match e.g. "2 hours", "two-hour", "90 minutes", "30 min"
    hr_num = re.search(r"(\d+(?:\.\d+)?)\s*(?:-|\s)?(?:hours?|hrs?)\b", lower)
    if hr_num:
        return max(5, min(1440, int(float(hr_num.group(1)) * 60)))

    for word, val in WORD_NUMBERS.items():
        if re.search(rf"\b{word}(?:-|\s)(?:hours?|hrs?)\b", lower):
            return max(5, min(1440, int(val * 60)))

    min_num = re.search(r"(\d+)\s*(?:minutes?|mins?)\b", lower)
    if min_num:
        return max(5, min(1440, int(min_num.group(1))))

    return None


def _detect_category(text: str) -> str:
    lower = text.lower()
    if any(k in lower for k in ("study", "exam", "math", "mathematics", "assignment", "revision", "lecture", "class")):
        return "Academic"
    if any(k in lower for k in ("meeting", "work", "project", "client", "report", "standup", "email")):
        return "Professional"
    if any(k in lower for k in ("exercise", "workout", "gym", "run", "jog", "yoga", "meditat", "doctor")):
        return "Health"
    if any(k in lower for k in ("movie", "game", "hobby", "relax", "music", "read")):
        return "Leisure"
    return "Personal"


def _detect_target_date(text: str, today: date) -> Optional[str]:
    lower = text.lower()
    if "tomorrow" in lower:
        return (today + timedelta(days=1)).isoformat()
    if "today" in lower:
        return today.isoformat()
    iso_match = re.search(r"\b(\d{4}-\d{2}-\d{2})\b", lower)
    if iso_match:
        return iso_match.group(1)
    weekdays = {
        "monday": 0,
        "tuesday": 1,
        "wednesday": 2,
        "thursday": 3,
        "friday": 4,
        "saturday": 5,
        "sunday": 6,
    }
    next_match = re.search(r"\bnext\s+(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", lower)
    if next_match:
        weekday = weekdays[next_match.group(1)]
        days_ahead = (weekday - today.weekday()) % 7
        days_ahead = days_ahead or 7
        return (today + timedelta(days=days_ahead)).isoformat()
    in_days = re.search(r"\bin\s+(\d+)\s+days?\b", lower)
    if in_days:
        return (today + timedelta(days=int(in_days.group(1)))).isoformat()
    return None


def _extract_clock_window(text: str, target_date: date) -> tuple[Optional[str], Optional[str]]:
    lower = text.lower()
    match = re.search(r"\bat\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b", lower)
    if not match:
        match = re.search(r"\bat\s+(\d{1,2}):(\d{2})\b", lower)
        if match:
            hour = int(match.group(1))
            minute = int(match.group(2))
            if hour > 23:
                return None, None
            match_suffix = None
        else:
            return None, None
    else:
        hour = int(match.group(1))
        minute = int(match.group(2) or "0")
        match_suffix = match.group(3)
        if match_suffix == "pm" and hour != 12:
            hour += 12
        if match_suffix == "am" and hour == 12:
            hour = 0
    start = datetime(target_date.year, target_date.month, target_date.day, hour, minute)
    duration = extract_duration_minutes(lower) or 60
    end = start + timedelta(minutes=duration)
    return start.isoformat() + "Z", end.isoformat() + "Z"


def _clean_task_title(cleaned: str) -> str:
    title = re.sub(
        r"^(?:please\s+)?(?:add|create(?:\s+(?:a|an))?\s+(?:task|to-do)?|schedule(?:\s+(?:a|an))?)\s*",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    title = re.sub(r"\b(?:for|by)\s+(?:tomorrow|today|next\s+\w+|\d{4}-\d{2}-\d{2})\b", "", title, flags=re.IGNORECASE)
    title = re.sub(r"\b(?:one|two|three|four|five|six|half|\d+(?:\.\d+)?)\s*(?:-|\s)?(?:hours?|hrs?|minutes?|mins?)\b", "", title, flags=re.IGNORECASE)
    title = re.sub(r"\b(?:a|an)\b\s*", "", title, flags=re.IGNORECASE)
    title = re.sub(
        r"^(?:to|called|named)\s+",
        "",
        title.replace("task", "", 1).strip(),
        flags=re.IGNORECASE,
    )
    return " ".join(title.split()).strip(" .:-") or "New task"


def merge_clarification_context(
    previous: Optional[StructuredCommand],
    message: str,
    default_date: date,
) -> Optional[StructuredCommand]:
    if previous is None or not previous.needs_clarification:
        return None

    if re.match(
        r"^(?:what|why|how|where|who|when|tell me|show me|explain)\b",
        message.strip(),
        flags=re.IGNORECASE,
    ):
        return None

    if previous.intent == "adjust_schedule":
        try:
            target = date.fromisoformat((previous.target_date or default_date.isoformat())[:10])
        except ValueError:
            target = default_date
        start_time, end_time = _extract_clock_window(message, target)
        if start_time and end_time:
            duration = int(
                (
                    datetime.fromisoformat(end_time.replace("Z", "+00:00"))
                    - datetime.fromisoformat(start_time.replace("Z", "+00:00"))
                ).total_seconds()
                // 60
            )
            task = ExtractedTask(
                title="Meeting",
                description="Fixed commitment extracted from a clarification answer.",
                category="Professional",
                priority="High",
                estimated_duration_minutes=duration,
                deadline=previous.target_date or target.isoformat(),
                requested_date=previous.target_date or target.isoformat(),
                start_time=start_time,
                end_time=end_time,
                is_fixed=True,
            )
            return StructuredCommand(
                intent="adjust_schedule",
                summary="Fixed meeting time clarified.",
                proposed_action="preview_schedule",
                needs_clarification=False,
                extracted_tasks=[task],
                target_date=previous.target_date or target.isoformat(),
                constraints=["Protect the fixed meeting as a locked appointment."],
                confidence=0.85,
            )

    if previous.intent == "create_study_plan":
        constraints = list(previous.constraints)
        subject = next(
            (
                constraint.removeprefix("Subject: ").strip()
                for constraint in constraints
                if constraint.startswith("Subject: ")
            ),
            None,
        )
        availability = next(
            (
                constraint
                for constraint in constraints
                if constraint.startswith("Daily study availability:")
            ),
            None,
        )

        clarified_date = _detect_target_date(message.lower(), default_date)
        target_date = clarified_date or previous.target_date or default_date.isoformat()

        subject_answer = re.sub(
            r"^(?:it(?:'s| is)?|the subject is|for)\s*",
            "",
            message.strip().rstrip(".!?"),
            flags=re.IGNORECASE,
        )
        subject_names = re.findall(
            r"\b(physics|chemistry|biology|mathematics|math|english|history|geography|computer science|economics|accounting|statistics)\b",
            message,
            flags=re.IGNORECASE,
        )
        if subject_names:
            subject = subject_names[0]
        elif (
            subject is None
            and subject_answer
            and len(subject_answer.split()) <= 5
            and not re.match(r"^(?:what|where|why|how|tell|show|explain|is|are)\b", subject_answer, re.IGNORECASE)
        ):
            subject = subject_answer[:120]

        daily_minutes = extract_duration_minutes(message)
        if daily_minutes is not None:
            availability = f"Daily study availability: {daily_minutes} minutes"

        if subject is None:
            subject_question = "What subject or exam are you preparing for?"
            return StructuredCommand(
                intent="create_study_plan",
                summary="Revision plan needs the exam subject.",
                proposed_action="ask_clarification",
                needs_clarification=True,
                clarification_question=subject_question,
                target_date=target_date,
                constraints=[
                    *[item for item in constraints if not item.startswith(("Subject:", "Daily study availability:"))],
                ],
                confidence=0.78,
            )

        constraints = [
            item for item in constraints
            if not item.startswith(("Subject:", "Daily study availability:"))
        ]
        constraints.append(f"Subject: {subject}")
        if availability:
            constraints.append(availability)

        if daily_minutes is None and availability is None:
            return StructuredCommand(
                intent="create_study_plan",
                summary=f"Revision plan for {subject} needs daily study availability.",
                proposed_action="ask_clarification",
                needs_clarification=True,
                clarification_question=f"How many hours would you like to dedicate to {subject} revision each day?",
                extracted_tasks=[
                    ExtractedTask(
                        title=f"{subject} revision",
                        description=f"Revision plan for {subject}.",
                        category="Academic",
                        priority="High",
                        estimated_duration_minutes=60,
                        deadline=target_date,
                        requested_date=target_date,
                        subject_or_goal=subject,
                    )
                ],
                target_date=target_date,
                constraints=constraints,
                confidence=0.82,
            )

        if availability:
            daily_match = re.search(r"(\d+)\s+minutes", availability)
            daily_minutes = int(daily_match.group(1)) if daily_match else (daily_minutes or 120)
        else:
            daily_minutes = daily_minutes or 120

        revision_tasks = [
            ExtractedTask(
                title=f"{subject}: review core topics",
                description="Review the highest-priority topics for the upcoming exam.",
                category="Academic",
                priority="High",
                estimated_duration_minutes=daily_minutes,
                deadline=target_date,
                requested_date=target_date,
                subject_or_goal=subject,
            ),
            ExtractedTask(
                title=f"{subject}: practice past questions",
                description="Complete timed practice questions and identify weak areas.",
                category="Academic",
                priority="High",
                estimated_duration_minutes=daily_minutes,
                deadline=target_date,
                requested_date=target_date,
                subject_or_goal=subject,
            ),
            ExtractedTask(
                title=f"{subject}: final review",
                description="Revisit difficult topics and prepare concise final notes.",
                category="Academic",
                priority="Medium",
                estimated_duration_minutes=daily_minutes,
                deadline=target_date,
                requested_date=target_date,
                subject_or_goal=subject,
            ),
        ]
        constraints.append("Create revision candidates only; save or approve them explicitly.")
        hours_label = (
            str(daily_minutes // 60)
            if daily_minutes % 60 == 0
            else str(round(daily_minutes / 60, 1))
        )
        return StructuredCommand(
            intent="create_study_plan",
            summary=f"{subject} exam revision plan with {hours_label} hours per day.",
            proposed_action="preview_schedule",
            needs_clarification=False,
            extracted_tasks=revision_tasks,
            target_date=target_date,
            constraints=constraints,
            confidence=0.88,
        )

    previous_task = previous.extracted_tasks[0] if previous.extracted_tasks else None
    if previous.intent != "create_task" or previous_task is None:
        return None

    duration = extract_duration_minutes(message)
    if duration is None:
        return None

    merged_task = previous_task.model_copy(
        update={
            "estimated_duration_minutes": duration,
        }
    )
    return StructuredCommand(
        intent="create_task",
        summary=f"Extracted task suggestion: {merged_task.title}.",
        proposed_action="confirm_task_creation",
        needs_clarification=False,
        clarification_question=None,
        extracted_tasks=[merged_task],
        target_date=previous.target_date or default_date.isoformat(),
        constraints=[],
        confidence=0.82,
    )


def parse_command_fallback(
    message: str,
    default_date: date,
    previous_command: Optional[StructuredCommand] = None,
) -> StructuredCommand:
    """Deterministic natural-language parser used when Groq API is unavailable."""
    merged = merge_clarification_context(previous_command, message, default_date)
    if merged is not None:
        return merged

    cleaned = message.strip()
    lower = cleaned.lower()
    target_date = _detect_target_date(lower, default_date)
    duration = extract_duration_minutes(lower)
    category = _detect_category(lower)

    if any(k in lower for k in ("move", "postpone", "reschedule")) and "unfinished" in lower:
        return StructuredCommand(
            intent="postpone_unfinished",
            summary="Detected request to postpone unfinished tasks.",
            proposed_action="suggest_postpone",
            target_date=target_date or (default_date + timedelta(days=1)).isoformat(),
            constraints=["Preserve completed tasks and fixed commitments."],
            confidence=0.8,
        )

    if any(k in lower for k in ("exam", "revision", "study plan")):
        subject_names = re.findall(
            r"\b(physics|chemistry|biology|mathematics|math|english|history|geography|computer science|economics|accounting|statistics)\b",
            lower,
        )
        subject = subject_names[0] if subject_names else None
        daily_minutes = extract_duration_minutes(lower)

        if subject is None:
            needs_clar = True
            clarification_question = "What subject or exam are you preparing for?"
        elif daily_minutes is None:
            needs_clar = True
            clarification_question = f"How many hours would you like to dedicate to {subject} revision each day?"
        elif target_date is None:
            needs_clar = True
            clarification_question = f"What date is your {subject} exam?"
        else:
            needs_clar = False
            clarification_question = None

        revision_tasks = []
        constraints = ["Create revision candidates only; save or approve them explicitly."]
        if subject:
            constraints.append(f"Subject: {subject}")
        if daily_minutes:
            constraints.append(f"Daily study availability: {daily_minutes} minutes")
        if target_date:
            constraints.append(f"Exam date: {target_date}")
        if not needs_clar:
            revision_tasks = [
                ExtractedTask(
                    title=f"{subject}: review core topics",
                    description="Review the highest-priority topics for the upcoming exam.",
                    category="Academic",
                    priority="High",
                    estimated_duration_minutes=daily_minutes,
                    deadline=target_date,
                    requested_date=target_date,
                    subject_or_goal=subject,
                ),
                ExtractedTask(
                    title=f"{subject}: practice past questions",
                    description="Complete timed practice questions and identify weak areas.",
                    category="Academic",
                    priority="High",
                    estimated_duration_minutes=daily_minutes,
                    deadline=target_date,
                    requested_date=target_date,
                    subject_or_goal=subject,
                ),
                ExtractedTask(
                    title=f"{subject}: final review",
                    description="Revisit difficult topics and prepare concise final notes.",
                    category="Academic",
                    priority="Medium",
                    estimated_duration_minutes=daily_minutes,
                    deadline=target_date,
                    requested_date=target_date,
                    subject_or_goal=subject,
                ),
            ]
        return StructuredCommand(
            intent="create_study_plan",
            summary=f"Detected request for a {subject or 'exam'} revision/study plan.",
            proposed_action="ask_clarification" if needs_clar else "preview_schedule",
            needs_clarification=needs_clar,
            clarification_question=clarification_question,
            target_date=target_date,
            extracted_tasks=revision_tasks,
            constraints=constraints,
            confidence=0.75,
        )

    if any(k in lower for k in ("recommend", "prioritize", "what should i", "focus on")):
        return StructuredCommand(
            intent="recommendations",
            summary="Detected request for prioritized productivity recommendations.",
            proposed_action="show_recommendations",
            confidence=0.85,
        )

    if any(k in lower for k in ("add ", "create task", "new task", "schedule a ")):
        title_clean = _clean_task_title(cleaned)
        needs_clar = duration is None
        return StructuredCommand(
            intent="create_task",
            summary=f"Extracted task suggestion: {title_clean or 'Untitled task'}.",
            proposed_action="ask_clarification" if needs_clar else "confirm_task_creation",
            needs_clarification=needs_clar,
            clarification_question=(
                "How many minutes should I estimate for this task?" if needs_clar else None
            ),
            extracted_tasks=[
                ExtractedTask(
                    title=(title_clean or "New task")[:120],
                    description=f"Parsed from command: {cleaned}",
                    category=category,
                    priority="High" if "urgent" in lower or "important" in lower or "exam" in lower else "Medium",
                    estimated_duration_minutes=duration,
                    deadline=target_date,
                    requested_date=target_date,
                )
            ],
            target_date=target_date or default_date.isoformat(),
            confidence=0.78,
        )

    if any(k in lower for k in ("plan my day", "plan day", "adjust my schedule", "meeting", "appointment", "schedule", "more time")):
        constraints = []
        if duration:
            constraints.append(f"Target focus block: {duration} minutes ({category}).")
        extracted_tasks: List[ExtractedTask] = []
        target = target_date or default_date.isoformat()
        if any(k in lower for k in ("meeting", "appointment")):
            meeting_date = date.fromisoformat(target)
            start_time, end_time = _extract_clock_window(lower, meeting_date)
            if not start_time:
                return StructuredCommand(
                    intent="adjust_schedule",
                    summary="Detected a fixed commitment that needs a specific time.",
                    proposed_action="ask_clarification",
                    needs_clarification=True,
                    clarification_question="What exact time and duration will the meeting or appointment take?",
                    target_date=target,
                    constraints=["Do not overwrite existing fixed commitments."],
                    confidence=0.82,
                )
            meeting_duration = int(
                (datetime.fromisoformat(end_time.replace("Z", "+00:00"))
                 - datetime.fromisoformat(start_time.replace("Z", "+00:00")))
                .total_seconds() // 60
            )
            extracted_tasks.append(
                ExtractedTask(
                    title="Meeting",
                    description="Fixed commitment extracted from the user's command.",
                    category="Professional",
                    priority="High",
                    estimated_duration_minutes=meeting_duration,
                    deadline=target,
                    requested_date=target,
                    start_time=start_time,
                    end_time=end_time,
                    is_fixed=True,
                )
            )
            constraints.append("Protect the fixed meeting as a locked appointment.")
        if "plan my day" in lower or "plan day" in lower:
            if duration:
                extracted_tasks.append(
                    ExtractedTask(
                        title=f"{category} focus block",
                        description="Focus time requested by the user.",
                        category=category,
                        priority="High",
                        estimated_duration_minutes=duration,
                        deadline=target,
                        requested_date=target,
                    )
                )
        return StructuredCommand(
            intent="adjust_schedule" if "meeting" in lower or "adjust" in lower else "plan_day",
            summary="Generated schedule preview using deterministic Phase 5 engine.",
            proposed_action="preview_schedule",
            target_date=target,
            constraints=constraints,
            extracted_tasks=extracted_tasks,
            confidence=0.8,
        )

    return StructuredCommand(
        intent="clarification",
        summary="Could not confidently map request to a single planning action.",
        proposed_action="ask_clarification",
        needs_clarification=True,
        clarification_question=(
            "Would you like me to plan a day, add a specific task (with duration), or recommend priorities?"
        ),
        target_date=default_date.isoformat(),
        confidence=0.4,
    )


def build_fallback_recommendations(
    tasks: List[Dict[str, Any]],
    goals: List[Dict[str, Any]],
) -> List[RecommendationItem]:
    """Build grounded recommendations strictly from actual database records."""
    recs: List[RecommendationItem] = []

    overdue = [t for t in tasks if t.get("effective_status") == "Overdue"]
    if overdue:
        top = overdue[0]
        recs.append(
            RecommendationItem(
                title=f"Address {len(overdue)} overdue task{'s' if len(overdue) != 1 else ''}",
                reason=f"'{top['title']}' is past its deadline and still incomplete.",
                category=top.get("category", "General"),
                priority="Critical",
                action_hint="Complete or explicitly postpone overdue tasks before adding new work.",
                grounded_in=f"{len(overdue)} overdue task(s) in database",
            )
        )

    high_unfinished = [
        t
        for t in tasks
        if t.get("effective_status") not in ("Completed", "Overdue")
        and t.get("priority") in ("Critical", "High")
    ]
    if high_unfinished:
        top = high_unfinished[0]
        recs.append(
            RecommendationItem(
                title=f"Prioritize '{top['title']}'",
                reason=f"It is marked {top['priority']} priority ({top.get('estimated_duration_minutes', 60)} min).",
                category=top.get("category", "General"),
                priority=top.get("priority", "High"),
                action_hint="Generate a daily schedule preview to reserve your earliest focus slot.",
                grounded_in=f"{len(high_unfinished)} unfinished Critical/High task(s)",
            )
        )

    frequently_postponed = sorted(
        [t for t in tasks if t.get("effective_status") != "Completed" and int(t.get("postpone_count", 0)) >= 2],
        key=lambda t: int(t.get("postpone_count", 0)),
        reverse=True,
    )
    if frequently_postponed:
        top = frequently_postponed[0]
        count = int(top.get("postpone_count", 0))
        recs.append(
            RecommendationItem(
                title=f"Break down postponed task '{top['title']}'",
                reason=f"This task has been postponed {count} times.",
                category=top.get("category", "General"),
                priority="High",
                action_hint="Split it into a smaller 30-minute starter block to build momentum.",
                grounded_in=f"postpone_count={count} on '{top['title']}'",
            )
        )

    active_goals = [g for g in goals if g.get("status", "Active") == "Active"]
    if active_goals:
        lowest = min(active_goals, key=lambda g: int(g.get("progress_percentage", 0)))
        recs.append(
            RecommendationItem(
                title=f"Advance goal '{lowest['title']}'",
                reason=f"Currently at {lowest.get('progress_percentage', 0)}% progress (target: {lowest.get('target_date')}).",
                category=lowest.get("category", "General"),
                priority="Medium",
                action_hint=f"Schedule one focused {lowest.get('category', 'Personal')} task this week.",
                grounded_in=f"Goal progress {lowest.get('progress_percentage', 0)}%",
            )
        )

    if not recs:
        recs.append(
            RecommendationItem(
                title="Add tasks to unlock personalized insights",
                reason="There are no unfinished or overdue tasks in your account yet.",
                category="General",
                priority="Low",
                action_hint="Create your first tasks with deadlines and estimated durations.",
                grounded_in=f"total_tasks={len(tasks)}, active_goals={len(active_goals)}",
            )
        )

    return recs[:4]
