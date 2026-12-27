from datetime import datetime
from typing import List, Set

from app.scheduler.models import CandidateTask

BASE_PRIORITY_WEIGHT = {
    "Critical": 40.0,
    "High": 28.0,
    "Medium": 16.0,
    "Low": 8.0,
}


def score_and_sort_tasks(
    tasks: List[CandidateTask],
    reference_now: datetime,
    active_goal_categories: Set[str] | None = None,
) -> List[CandidateTask]:
    """Deterministically score tasks by urgency, importance, deadlines, postponements, and goals."""
    goal_cats = {c.lower() for c in (active_goal_categories or set())}

    for task in tasks:
        reasons: List[str] = []
        base = BASE_PRIORITY_WEIGHT.get(task.priority, 16.0)
        score = base
        reasons.append(f"{task.priority} priority (+{int(base)})")

        if task.deadline is not None:
            hours_until = (task.deadline - reference_now).total_seconds() / 3600.0
            if hours_until < 0:
                score += 35.0
                reasons.append("overdue (+35)")
            elif hours_until <= 24:
                score += 30.0
                reasons.append("due within 24h (+30)")
            elif hours_until <= 72:
                score += 22.0
                reasons.append("due within 3 days (+22)")
            elif hours_until <= 168:
                score += 12.0
                reasons.append("due within 7 days (+12)")
            else:
                score += 5.0
                reasons.append("upcoming deadline (+5)")
        else:
            reasons.append("no deadline (+0)")

        if task.postpone_count > 0:
            boost = min(task.postpone_count * 6.0, 18.0)
            score += boost
            reasons.append(f"postponed {task.postpone_count}x (+{int(boost)})")

        if task.goal_relevant or task.category.lower() in goal_cats:
            score += 8.0
            reasons.append("aligned with active goal (+8)")

        # Tiny deterministic tie-breaker favoring shorter tasks slightly when scores match
        duration_factor = max(0.0, (180 - min(task.estimated_duration_minutes, 180)) / 180.0)
        score += round(duration_factor * 2.0, 2)

        task.priority_score = round(score, 2)
        task.priority_explanation = ", ".join(reasons)

    return sorted(
        tasks,
        key=lambda t: (
            -t.priority_score,
            t.deadline is None,
            t.deadline.timestamp() if t.deadline else 0.0,
            t.estimated_duration_minutes,
            t.title.lower(),
        ),
    )
