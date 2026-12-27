from typing import Dict, List

from pymongo import ASCENDING, DESCENDING, IndexModel

# All collections required by the AI Adaptive Daily Life Planner
USERS_COLLECTION = "users"
USER_PREFERENCES_COLLECTION = "user_preferences"
TASKS_COLLECTION = "tasks"
CATEGORIES_COLLECTION = "categories"
GOALS_COLLECTION = "goals"
ROUTINES_COLLECTION = "routines"
SCHEDULES_COLLECTION = "schedules"
SCHEDULE_ITEMS_COLLECTION = "schedule_items"
NOTIFICATIONS_COLLECTION = "notifications"
PRODUCTIVITY_RECORDS_COLLECTION = "productivity_records"
USER_FEEDBACK_COLLECTION = "user_feedback"
STUDY_PLANS_COLLECTION = "study_plans"
STUDY_SUBJECTS_COLLECTION = "study_subjects"
STUDY_TOPICS_COLLECTION = "study_topics"
STUDY_EXAMS_COLLECTION = "study_exams"
STUDY_SESSIONS_COLLECTION = "study_sessions"
STUDY_REVISIONS_COLLECTION = "study_revisions"
GOAL_MILESTONES_COLLECTION = "goal_milestones"
HABIT_RECORDS_COLLECTION = "habit_records"

ALL_COLLECTIONS: List[str] = [
    USERS_COLLECTION,
    USER_PREFERENCES_COLLECTION,
    TASKS_COLLECTION,
    CATEGORIES_COLLECTION,
    GOALS_COLLECTION,
    ROUTINES_COLLECTION,
    SCHEDULES_COLLECTION,
    SCHEDULE_ITEMS_COLLECTION,
    NOTIFICATIONS_COLLECTION,
    PRODUCTIVITY_RECORDS_COLLECTION,
    USER_FEEDBACK_COLLECTION,
    STUDY_PLANS_COLLECTION,
    STUDY_SUBJECTS_COLLECTION,
    STUDY_TOPICS_COLLECTION,
    STUDY_EXAMS_COLLECTION,
    STUDY_SESSIONS_COLLECTION,
    STUDY_REVISIONS_COLLECTION,
    GOAL_MILESTONES_COLLECTION,
    HABIT_RECORDS_COLLECTION,
]

DEFAULT_CATEGORIES = [
    {"name": "Academic", "color": "#4F46E5", "is_default": True},
    {"name": "Professional", "color": "#0EA5E9", "is_default": True},
    {"name": "Personal", "color": "#10B981", "is_default": True},
    {"name": "Health", "color": "#EF4444", "is_default": True},
    {"name": "Leisure", "color": "#F59E0B", "is_default": True},
]

COLLECTION_INDEXES: Dict[str, List[IndexModel]] = {
    USERS_COLLECTION: [
        IndexModel([("email", ASCENDING)], unique=True, name="uniq_users_email"),
        IndexModel([("created_at", DESCENDING)], name="idx_users_created_at"),
    ],
    USER_PREFERENCES_COLLECTION: [
        IndexModel([("user_id", ASCENDING)], unique=True, name="uniq_user_preferences_user_id"),
    ],
    CATEGORIES_COLLECTION: [
        IndexModel(
            [("user_id", ASCENDING), ("name", ASCENDING)],
            unique=True,
            name="uniq_categories_user_name",
        ),
    ],
    TASKS_COLLECTION: [
        IndexModel([("user_id", ASCENDING), ("status", ASCENDING)], name="idx_tasks_user_status"),
        IndexModel([("user_id", ASCENDING), ("category", ASCENDING)], name="idx_tasks_user_category"),
        IndexModel([("user_id", ASCENDING), ("priority", ASCENDING)], name="idx_tasks_user_priority"),
        IndexModel([("user_id", ASCENDING), ("deadline", ASCENDING)], name="idx_tasks_user_deadline"),
        IndexModel([("user_id", ASCENDING), ("created_at", DESCENDING)], name="idx_tasks_user_created"),
    ],
    GOALS_COLLECTION: [
        IndexModel([("user_id", ASCENDING), ("target_date", ASCENDING)], name="idx_goals_user_target"),
        IndexModel([("user_id", ASCENDING), ("status", ASCENDING)], name="idx_goals_user_status"),
    ],
    ROUTINES_COLLECTION: [
        IndexModel([("user_id", ASCENDING), ("is_active", ASCENDING)], name="idx_routines_user_active"),
    ],
    SCHEDULES_COLLECTION: [
        IndexModel(
            [("user_id", ASCENDING), ("schedule_date", ASCENDING), ("version", DESCENDING)],
            name="idx_schedules_user_date_version",
        ),
    ],
    SCHEDULE_ITEMS_COLLECTION: [
        IndexModel(
            [("user_id", ASCENDING), ("schedule_id", ASCENDING), ("start_utc", ASCENDING)],
            name="idx_schedule_items_user_sched_start",
        ),
    ],
    NOTIFICATIONS_COLLECTION: [
        IndexModel(
            [("user_id", ASCENDING), ("dedup_key", ASCENDING)],
            unique=True,
            sparse=True,
            name="uniq_notifications_user_dedup",
        ),
        IndexModel(
            [("user_id", ASCENDING), ("is_read", ASCENDING), ("scheduled_for", ASCENDING)],
            name="idx_notifications_user_read_time",
        ),
    ],
    PRODUCTIVITY_RECORDS_COLLECTION: [
        IndexModel(
            [("user_id", ASCENDING), ("record_date", ASCENDING)],
            unique=True,
            name="uniq_productivity_user_date",
        ),
    ],
    USER_FEEDBACK_COLLECTION: [
        IndexModel([("user_id", ASCENDING), ("created_at", DESCENDING)], name="idx_feedback_user_created"),
    ],
    STUDY_PLANS_COLLECTION: [
        IndexModel([("user_id", ASCENDING), ("exam_date", ASCENDING)], name="idx_study_plans_user_exam"),
    ],
    STUDY_SUBJECTS_COLLECTION: [
        IndexModel([("user_id", ASCENDING), ("name", ASCENDING)], unique=True, name="uniq_study_subject_user_name"),
        IndexModel([("user_id", ASCENDING), ("priority", ASCENDING)], name="idx_study_subject_user_priority"),
    ],
    STUDY_TOPICS_COLLECTION: [
        IndexModel([("user_id", ASCENDING), ("subject_id", ASCENDING), ("status", ASCENDING)], name="idx_study_topic_user_subject_status"),
        IndexModel([("user_id", ASCENDING), ("target_date", ASCENDING)], name="idx_study_topic_user_target"),
    ],
    STUDY_EXAMS_COLLECTION: [
        IndexModel([("user_id", ASCENDING), ("exam_date", ASCENDING)], name="idx_study_exam_user_date"),
    ],
    STUDY_SESSIONS_COLLECTION: [
        IndexModel([("user_id", ASCENDING), ("scheduled_date", ASCENDING), ("status", ASCENDING)], name="idx_study_session_user_date_status"),
        IndexModel([("user_id", ASCENDING), ("topic_id", ASCENDING)], name="idx_study_session_user_topic"),
    ],
    STUDY_REVISIONS_COLLECTION: [
        IndexModel([("user_id", ASCENDING), ("scheduled_date", ASCENDING), ("status", ASCENDING)], name="idx_study_revision_user_date_status"),
        IndexModel([("user_id", ASCENDING), ("topic_id", ASCENDING)], name="idx_study_revision_user_topic"),
    ],
    GOAL_MILESTONES_COLLECTION: [
        IndexModel([("user_id", ASCENDING), ("goal_id", ASCENDING), ("target_date", ASCENDING)], name="idx_goal_milestone_user_goal"),
    ],
    HABIT_RECORDS_COLLECTION: [
        IndexModel([("user_id", ASCENDING), ("routine_id", ASCENDING), ("record_date", ASCENDING)], unique=True, name="uniq_habit_user_routine_date"),
    ],
}
