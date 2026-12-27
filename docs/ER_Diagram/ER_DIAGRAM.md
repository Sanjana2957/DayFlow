# Entity-Relationship Diagram & MongoDB Collections

All documents belonging to user data include a `user_id` (`ObjectId`) for strict isolation, plus `created_at` and `updated_at` UTC timestamps.

```mermaid
erDiagram
    USERS ||--|| USER_PREFERENCES : has
    USERS ||--o{ CATEGORIES : configures
    USERS ||--o{ GOALS : sets
    USERS ||--o{ TASKS : owns
    USERS ||--o{ SCHEDULES : generates
    USERS ||--o{ STUDY_PLANS : creates
    USERS ||--o{ NOTIFICATIONS : receives
    USERS ||--o{ PRODUCTIVITY_RECORDS : tracks
    USERS ||--o{ USER_FEEDBACK : submits

    CATEGORIES ||--o{ TASKS : classifies
    GOALS ||--o{ TASKS : links
    SCHEDULES ||--o{ SCHEDULE_ITEMS : contains
    TASKS ||--o{ SCHEDULE_ITEMS : scheduled_as
    STUDY_PLANS ||--o{ TASKS : generates
```

## Planned Collections

1. `users` — Credentials hash, name, email (unique index), role/persona (`student`, `professional`, `general`), timezone, timestamps.
2. `user_preferences` — Work/study hours, preferred break duration & interval, focus periods, notification settings.
3. `categories` — Default (`Academic`, `Professional`, `Personal`, `Health`, `Leisure`) and custom user categories with colors.
4. `goals` — User goals, target dates, progress tracking, category link.
5. `tasks` — Title, description, category, urgency, importance, computed priority score, status (`pending`, `in_progress`, `completed`, `postponed`), deadline, estimated/actual minutes, postpone count, dependencies, `is_fixed` flag for appointments/routines.
6. `schedules` — Versioned daily/weekly schedule headers (`version`, `status`: `draft`/`approved`/`archived`, `date_range`, feasibility summary).
7. `schedule_items` — Individual scheduled blocks (`start_utc`, `end_utc`, `type`: `task`/`break`/`appointment`/`study`/`revision`, `locked`, `explanation`).
8. `study_plans` — Subject, exam date, topics with difficulty and status, available daily hours, revision requirements.
9. `notifications` — Type, message, scheduled time (UTC), read status, deduplication key.
10. `productivity_records` — Aggregated daily completion stats, category breakdown, postponed count, estimated vs. actual minutes.
11. `user_feedback` — Ratings and feedback on AI/scheduler suggestions to inform future personalization.
