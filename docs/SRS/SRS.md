# Software Requirements Specification (SRS)

## 1. Project Abstract

The **AI Adaptive Daily Life Planner** is a full-stack intelligent productivity web application designed to help students, working professionals, and general users organize their daily and weekly lives. Unlike static calendar tools, it combines a deterministic Python scheduling engine with Generative AI (Groq Cloud API) to prioritize tasks, recommend time slots, detect conflicts, preserve commitments, generate exam study plans, and dynamically adapt schedules when tasks change or are postponed.

## 2. Problem Statement

People routinely struggle to balance academic, professional, personal, health, and leisure responsibilities. Fixed schedules break down as soon as unexpected events arise, tasks overrun, or deadlines shift. Without intelligent adaptation and history-backed insights, users repeatedly postpone important tasks and lose momentum.

## 3. Objectives

1. Generate personalized, conflict-free daily and weekly schedules.
2. Automatically prioritize tasks using urgency, importance, deadlines, and postponement history.
3. Adapt schedules cleanly when tasks are added, postponed, or completed.
4. Support natural-language planning via Groq Cloud API with strict schema validation and deterministic fallback.
5. Provide exam-focused study planning with topic prioritization and revision blocks.
6. Track real task completion and productivity metrics without fabricating history.
7. Deliver timely, deduplicated reminders respecting user preferences and timezone.

## 4. Scope

- **In Scope:** Web application (desktop/tablet/mobile), REST API, MongoDB Atlas persistence, deterministic scheduler, Groq AI integration, optional Hugging Face/FAISS semantic retrieval, study planner, analytics dashboard, notifications, automated tests, Docker & deployment configs, Prometheus/Grafana monitoring.
- **Out of Scope (v1):** Native iOS/Android binaries, paid SMS/push provider integration (in-app notifications implemented), two-way external Google/Outlook calendar sync (future enhancement).

## 5. Functional Requirements

| ID | Feature | Description |
| --- | --- | --- |
| FR-01 | Authentication & Profile | Register, login (JWT), profile update, password reset flow, preferences & timezone. |
| FR-02 | Task Management | Create, read, update, delete, complete, and postpone tasks with categories, priority, urgency, importance, deadline, estimated/actual duration, and dependencies. |
| FR-03 | Goals & Routines | Manage long-term goals and recurring fixed routines/appointments. |
| FR-04 | Scheduling Engine | Deterministic daily & weekly schedule generation, conflict detection, break insertion, infeasibility explanations, and preview-before-save approval. |
| FR-05 | Adaptive Rescheduling | Reorganize unfinished and postponed tasks while preserving completed tasks and fixed commitments. |
| FR-06 | AI Planner & NL Chat | Understand natural-language instructions, extract tasks, recommend slots/priorities, explain decisions, and fall back gracefully if AI is unavailable. |
| FR-07 | Study Planner | Generate topic-prioritized study and revision plans from subject, topics, difficulty, exam date, and available hours. |
| FR-08 | Calendar Visualization | FullCalendar daily/weekly/monthly schedule view with category color-coding. |
| FR-09 | Analytics & Reports | Daily, weekly, and monthly productivity stats, category breakdowns, postponed-task detection, and estimated vs. actual time. |
| FR-10 | Notifications | Background reminder generation with deduplication, mark-as-read, and preference enforcement. |
| FR-11 | Observability | `/health` connectivity check and `/metrics` Prometheus endpoint. |

## 6. Non-Functional Requirements

- **Security:** Argon2/bcrypt password hashing, JWT auth, strict per-user data isolation, env-based secrets, sanitized logging (no passwords/keys/PII).
- **Reliability:** Zero silent overwrites of fixed commitments or completed items; safe fallback when external AI is unreachable.
- **Performance:** Sub-300ms typical CRUD API response; non-blocking UI feedback and clear error handling.
- **Usability:** Responsive layout across desktop, tablet, and mobile with accessible contrast and clear navigation.
- **Maintainability:** Modular architecture, Pydantic v2 validation, automated Pytest & Vitest suites, GitHub Actions CI.
- **Timezone Correctness:** UTC storage in MongoDB; localized display using IANA timezones.
