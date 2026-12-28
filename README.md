# AI Adaptive Daily Life Planner

An intelligent, full-stack daily life planning application that organizes tasks and routines into deterministic, conflict-checked schedule previews, helps users understand their dashboard and schedules, and preserves real user data. The assistant can propose planner changes for explicit confirmation; broader general conversation is an additional capability.

---

## Key Features

- **Authentication & Preferences:** Registration, JWT login, profile management, local timezone support, working hours, and break preferences.
- **Profession-Based Personalization:** Registration and Settings support Student, Working Professional, Freelancer, Entrepreneur / Business Owner, Self-employed, and Other. Student navigation and academic dashboard features are shown only for student profiles; profiles without a saved persona safely resolve to Other.
- **Profession-Aware Calendar:** Every account sees its owned scheduled tasks and due dates; Students also see their examination dates. Routines, goals, milestones, and study topics remain available in their respective planner features but are not Calendar events.
- **Task Management:** CRUD for tasks with categories (`Academic`, `Professional`, `Personal`, `Health`, `Leisure`), urgency, importance, deadlines, estimated durations, and dependencies.
- **Deterministic Scheduling Engine:** Python-based slot allocation, conflict detection, break insertion, preservation of completed tasks and fixed commitments, and preview-before-save approval.
- **Advanced Study Planning:** Owned subjects, chapters/topics/subtopics, difficulty/confidence/priority, examinations, revisions, missed-session redistribution previews, and database-grounded study analytics.
- **Advanced Life Planning:** Goal milestones and recurring habit/routine check-ins extend the existing goals and routines APIs without duplicating them.
- **Notifications and Reports:** Persisted task create/update/complete/reschedule/delete activity, deduplicated task deadline/due-today/overdue/start reminders, unread/read history, quiet hours, productivity analytics, date comparisons, study integration, and CSV report export.
- **Dashboard:** Authenticated task/deadline summaries, date-filtered productivity trends, real planner activity and notifications, goal/category progress, task search, and a persistent light/dark theme.
- **Public Landing Page:** Responsive full-screen hero with left-side planner branding and a right-side Sign In/Create Account card. The requested Stacker photograph is shown only in the local Vite development preview; both choices use the existing authentication routes, and registration continues to collect profession/persona.
- **Typography:** A consistent Inter font stack with system fallbacks is used throughout the application; appearance settings remain focused on the existing light/dark theme.
- **AI Assistant (Groq):** Dashboard and daily/weekly schedule explanations, task priorities and deadlines, available-time and conflict awareness, planner-data-grounded recommendations, bounded conversational context, and schedule/task proposals requiring explicit confirmation before changes are applied. Broader conversation features may also be available.
- **Revision-Plan Clarification:** Exam revision requests preserve subject, exam date, and daily study availability across follow-up turns. Completing the clarification generates an editable study preview without saving sessions until approval.
- **Semantic Search (Optional):** Hugging Face embeddings + FAISS for context retrieval over user history and tasks.
- **Later phases:** Advanced study and life planning (Phase 8); notifications, analytics, and reports (Phase 9); final integration and deployment preparation (Phase 10).
- **Observability:** Health checks (`/health`), Prometheus metrics (`/metrics`), Grafana dashboards, and structured logging.

### Profession-based experience

Choose a profession during registration and change it later in **Settings → Profile Settings**. Student accounts retain access to Study Planner, academic dashboard progress, exam/study reminders, and study analytics. Other professions use the general task, goals, routines, calendar, notifications, analytics, and AI planner experience; student-only study APIs and study reports are also restricted by the backend. Calendar requests are filtered by the authenticated persona: non-students receive task events only, while students also receive examination dates. Calendar verification passed with the safe backend suite (**81 passed, 1 MongoDB-required test deselected**), frontend tests (**39 passed across 11 files**), and a successful production build.


Existing accounts are not bulk-updated. A missing or unrecognized persona is presented as **Other** without rewriting the stored user document; legacy `professional` and `general` values remain supported and are returned as Working Professional and Other, respectively. Changing profession never deletes study records, tasks, or notifications. Existing study records are hidden from non-student experiences and become available again if the account is changed back to Student.

The landing-page preview uses the exact [Stacker-hosted coffee photograph](https://images.stacker.com/w/918/images/stories/2026/12/22/Flavia-The-daily-coffee.png?v=v3) only when running the Vite development server. The reviewed [Stacker Terms of Service](https://stacker.com/terms) describe article-specific distribution licenses and do not establish permission for general reuse of this image. Public use is therefore not authorized by this implementation; the production build excludes the image URL. The preview falls back to a dark background if the image fails to load.

Verification for this enhancement: safe backend tests **80 passed, 1 MongoDB-required test deselected**; frontend tests **36 passed across 10 files**; `npm run build` succeeded. The live MongoDB-backed account was not modified as part of these changes.

---

## Tech Stack

| Layer | Technologies |
| --- | --- |
| **Frontend** | React 18, Vite, React Markdown, Tailwind CSS, Custom CSS, Axios, React Router, FullCalendar, Recharts, Lucide Icons |
| **Backend** | Python, FastAPI, Pydantic v2, PyMongo, APScheduler, JWT (`pyjwt`), Argon2/bcrypt |
| **Database** | MongoDB (local or Atlas) |
| **AI / ML** | Groq Cloud API, Hugging Face Embeddings (`sentence-transformers`, optional), FAISS (optional) |
| **Monitoring** | Prometheus, Grafana, Python logging |
| **Testing** | Pytest, Vitest, React Testing Library, Playwright (E2E where useful), Postman |
| **Deployment** | Vercel (Frontend), Render (Backend), MongoDB Atlas (DB), Docker, GitHub Actions |

---

## Project Structure

```text
AI-Adaptive-Daily-Life-Planner/
├── frontend/                  # React + Vite + Tailwind CSS client
│   ├── public/
│   ├── src/
│   │   ├── assets/
│   │   ├── components/
│   │   ├── pages/
│   │   ├── layouts/
│   │   ├── services/
│   │   ├── hooks/
│   │   ├── context/
│   │   └── utils/
│   ├── package.json
│   └── vite.config.js
├── backend/                   # FastAPI modular backend
│   ├── app/
│   │   ├── routes/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── services/
│   │   ├── ai/
│   │   ├── scheduler/
│   │   ├── database/
│   │   ├── monitoring/
│   │   └── utils/
│   ├── tests/
│   └── requirements.txt
├── monitoring/                # Prometheus & Grafana configs
│   ├── prometheus.yml
│   └── grafana/
├── docs/                      # SRS, Architecture, ER, DFD, Use Case, Testing, Deployment
├── .github/workflows/         # CI/CD workflows (deployment preparation)
├── .env.example
├── .gitignore
└── README.md
```

---

## Environment Setup

For a fresh setup, copy the example env files to the corresponding `.env` files. Do not overwrite an existing `backend/.env`; never commit `.env` files or API keys to source control.

Required external credentials for full functionality:
- `MONGODB_URI` — local MongoDB or MongoDB Atlas connection string
- `JWT_SECRET_KEY` — Strong random secret for signing JWT tokens
- `GROQ_API_KEY` — Groq Cloud API key (optional; scheduler fallback works without it)
- `HF_API_TOKEN` — Optional, only if using Hugging Face inference API

To enable live Groq requests, set `GROQ_API_KEY=<your-real-key>` in `backend/.env` and restart the backend. Keep the key backend-only; do not put it in `frontend/.env` or any `VITE_*` variable. The configured model is `openai/gpt-oss-20b`, using Groq's OpenAI-compatible chat-completions endpoint and JSON Object Mode ([model details](https://console.groq.com/docs/model/openai/gpt-oss-20b)). Without Groq, general answers are unavailable; supported planner commands use deterministic fallback.

### MongoDB setup

For MongoDB Atlas, set these variables in `backend/.env`:

```text
MONGODB_URI=mongodb+srv://<database-user>:<percent-encoded-password>@<cluster-host>/<database>?retryWrites=true&w=majority
MONGODB_DATABASE=ai_daily_planner
MONGODB_SERVER_SELECTION_TIMEOUT_MS=5000
```

- Create a database user in MongoDB Atlas and restrict access to the required cluster/database.
- Add the backend host address to the Atlas Network Access allowlist.
- Percent-encode special characters in the database password.
- Do not expose database credentials in `VITE_*` frontend variables.
- The backend creates required collections and named indexes during startup.

### Run locally

```powershell
cd backend
python -m uvicorn app.main:app --reload --port 8000
```

```powershell
cd frontend
npm install
npm run dev
```

Verify with `GET http://localhost:8000/health`. It returns HTTP 200 only when MongoDB is connected and the database ping succeeds. It returns HTTP 503 and a degraded database status when MongoDB is missing or unreachable.

### MongoDB verification status

- The configured local MongoDB server at `127.0.0.1:27017` passed a direct ping; the configured database is `ai_daily_planner`.
- A temporary local database passed collection creation, named-index creation, task create/read/update/complete, backend restart, login/read, task deletion, and temporary database cleanup.
- Earlier verification confirmed account/task record counts and ID checksums in `ai_daily_planner` were unchanged. In the latest Phase 7 verification, read-only collection counts before and after the chat/tests matched; no user records were modified.
- Atlas connectivity was not tested; the current local URI is not an Atlas URI.

## Phase 6 Verification

- Backend: `36 passed, 0 failed` (`python -m pytest -q`), including the explicitly marked local MongoDB persistence test.
- Pytest emitted existing pytest-asyncio loop-scope and Starlette TestClient/httpx deprecation notices.
- Frontend baseline: `12 passed, 0 failed` (`npm test -- --run`).
- Frontend production build baseline: successful; the main JavaScript bundle was 1,031.15 KB, above the 500 KB warning threshold.
- Backend unit tests isolate MongoDB connection startup; only the marked persistence integration test requires a running local MongoDB service.
- Groq client tests cover model/request payload, Pydantic validation, malformed responses, HTTP errors, rate limits, and timeouts with mocked provider responses.
- When `GROQ_API_KEY` is missing or Groq is unavailable, command parsing and recommendations use the deterministic fallback.
- AI output never creates tasks, fixed appointments, or schedules directly. Extracted tasks and appointments require explicit user confirmation, and schedules require the existing `/api/planner/approve` workflow.
- A real structured planner request previously succeeded against `https://api.groq.com/openai/v1/chat/completions` with `openai/gpt-oss-20b`; this does not represent a live verification of the new general-assistant flow.

## Phase 7 Verification

### Clarified acceptance criteria

The assistant must help users understand:

1. Their dashboard.
2. Daily and weekly schedules.
3. Tasks, priorities, and deadlines.
4. Available time and scheduling conflicts.
5. Schedule recommendations and their explanations.
6. Scheduling and rescheduling requests, with explicit user confirmation before applying changes.

Study questions, quizzes, exam preparation, and educational tutoring are not required acceptance criteria. These criteria do not add phases or change the existing 10-phase roadmap.

- Backend: `55 passed, 0 failed` (`python -m pytest -q --ignore=tests/test_mongo_persistence.py`). The persistence integration test was excluded because its teardown drops a database. Coverage includes unavailable-database behavior, routing, enum and duration handling, ownership, preview-only behavior, targeted postponement, and schedule deduplication.
- Frontend: `15 passed, 0 failed` across 4 test files (`npx vitest run --maxWorkers=1 --minWorkers=1 --testTimeout=15000`), including Markdown answers, follow-up context transmission, stale-schema rejection, and explicit task update/delete confirmation. The serial run avoids intermittent test timeouts seen under load.
- Production build: successful (`npm run build`). Markdown rendering is lazy-loaded in a separate 120.97 KB chunk; the main bundle is 1,036.65 KB and still triggers Vite's 500 KB advisory.
- Actual live Uvicorn requests captured raw HTTP 200 response fields (`source=groq`, `fallback_used=false`, and the correct `response_type`) for dashboard, daily/weekly schedules, priorities/deadlines, available time/conflicts, recommendations, informational questions during pending clarification, task creation/completion/postponement/rescheduling, and schedule previews. A foreign-task request returned clarification with no preview. The duration follow-up intentionally used the deterministic parser and returned a preview.
- Verified fixes: invalid task category/priority values normalize to allowed defaults with a warning; missing durations are cleared and clarified instead of invented; title-based task actions load the authenticated user's task context; null preview fields are omitted, and a timed reschedule does not silently change the task deadline.
- The temporary test account and synthetic planner records were removed. Snapshots confirmed chat and preview requests did not change those records. No preview was confirmed or approved. Live `/health` returned HTTP 200 with MongoDB connected to `ai_daily_planner`; live OpenAPI properties and category enum match current source.
- Latest MongoDB count is 1 user, 3 tasks, 3 schedules, 6 schedule items, 5 categories, 1 goal, and 1 preferences record; other tracked collections are empty. The prior documented snapshot was 2 schedules/4 items. All current schedules belong to the existing account and none has the synthetic-test marker; this difference was not attributed or altered. No temporary Phase 7 accounts remain.
- The configured Groq model is `openai/gpt-oss-20b`. Pacing live requests avoids occasional provider rate limits. The running process's OS working directory was not re-inspected; live schema and behavior match the current project source.
- Chat history is limited to the most recent 10 turns in the request and is not persisted across browser sessions.
- Planner context is read only from records owned by the authenticated user. Productivity summaries are derived from current task records; historical productivity trends are not implemented.
- `npm audit --omit=dev` reported zero production dependency vulnerabilities. The full development dependency tree reports 8 vulnerabilities (3 moderate, 2 high, 3 critical); see the Phase 10 follow-up below.

## Phase 8 Verification

- Backend: **57 passed, 0 failed** with `python -m pytest -q --ignore=tests/test_mongo_persistence.py`. This includes two isolated Phase 8 ownership, CRUD, preview/apply, revision, milestone, and analytics tests.
- Frontend: **17 passed, 0 failed** across 5 test files, including the new Study Planner and analytics empty-state coverage.
- Production build: successful with `npm run build`. Vite reports the existing 500 KB main-chunk advisory.
- Health check: a temporary Uvicorn server returned HTTP 200 `/health` with MongoDB connected to `ai_daily_planner`; the server was stopped after verification.
- Existing schedules and real MongoDB records were not modified by the test suite. The destructive persistence test remains excluded from the normal suite.

## Phase 9 Verification

- Notification and analytics endpoints use authenticated-user ownership. Reminder generation is record-derived and idempotent, with category preferences, timezone-aware quiet hours, and deduplication keys.
- Startup reminder processing includes task owners even if they do not have a preferences document. Upcoming task deadlines are persisted with their future delivery time; overdue and due-today task reminders are deferred to the end of quiet hours when necessary. Successful task create/update/postpone operations also trigger a per-user reminder check.
- The notification center supports All, Unread, Tasks, Goals, Study, and Reminders filters; read/unread state; soft dismissal that preserves notification history; and navigation metadata for related planner pages.
- Explicit AI recommendations are generated only on user request and are retained only when grounded in an existing owned task or goal. Reminder generation does not invoke Groq.
- Dashboard quick actions create, edit, and complete authenticated-user tasks. Successful task API operations generate a shared toast and a MongoDB notification; failed operations do not emit success toasts. Rescheduling invalidates unread reminders for the prior schedule while retaining dismissed history.
- The application checks notifications on navigation/focus and polls every **15 seconds** while visible. The Notifications page refreshes on shared notification updates and while visible. Toasts wait until `scheduled_for`; delivery is polling-based, not push/WebSocket real-time delivery. Reminder generation runs on startup and on the existing five-minute interval, with idempotent per-user deduplication and preference/quiet-hour handling.
- Reports use actual task, goal, habit, schedule, and study records. Empty periods are reported honestly.
- CSV export is implemented. Browser/PDF delivery is not claimed; PDF requires a future renderer/provider integration.
- **Empty-center diagnosis (2026-12-26):** the authenticated account had existing tasks but no notification records. Its enabled preferences had quiet hours configured for 22:00–07:00 UTC, and the observed check occurred within that window. The previous generator exited before inspecting tasks during quiet hours, startup only registered the periodic scheduler without an initial sweep, and future deadlines were not stored until they entered the 15-minute reminder window.
- **Code fix:** task reminders are now persisted with future `scheduled_for` times, overdue/due-today reminders are deferred to quiet-hours end, startup runs an initial sweep for users with tasks (including users without preference documents), and the Notifications page refreshes on updates/focus/visibility/polling. Shared toasts do not appear before a reminder's scheduled time.
- **Live backend/data verification (2026-12-26):** port 8000 was served by a no-reload Uvicorn process started before the fix. It was restarted from `backend/`; startup logged that the reminder sweep created **5** notifications. A read-only MongoDB check found 7 tasks: 1 overdue, 4 with future deadlines, 2 completed/cancelled, 0 due today, and 0 future task starts. Preferences allowed task reminders; the check occurred during the account's UTC quiet-hours window. The database then contained **5 active unread task reminders**, **0 dismissed**, each with a future `scheduled_for` time. No task records were altered and no synthetic records were created.
- **Authenticated API/browser verification (2026-12-26):** returning to the already-open signed-in Notifications tab triggered its authenticated `GET /api/notifications` refresh (the API request interceptor supplied the existing session token). The page rendered all 5 persisted task reminders, showed **5 unread**, and the global bell badge showed **5**. The API route scopes the list/count to the authenticated user; unread count and rendered cards matched the five active unread MongoDB documents. No reminder-generation POST was triggered during this check, and no task or notification records were changed. All five `scheduled_for` values were in the future, so no reminder toast was due yet.
- Latest isolated automated verification: backend **69 passed, 0 failed, 1 MongoDB-required test deselected** (`python -m pytest -m "not requires_mongodb" -q`); frontend **32 passed, 0 failed** across 10 files (`npm test -- --run`); production build succeeded (`npm run build`). Pytest/Starlette deprecation notices and Recharts jsdom zero-size chart warnings remain.

## Additional Requirements and Discovered Issues

- **Phase 7:** Acceptance criteria are complete and verified through the live Uvicorn endpoint plus automated tests. Educational tutoring is outside the acceptance scope; optional existing features remain.
- **Phase 7:** Recent conversation context is ephemeral and bounded; durable cross-session assistant memory is not implemented.
- **Phase 9:** Historical productivity records and analytics are not generated yet. Current productivity observations use actual task records only.
- **Phase 10:** The production build still has a main-chunk size advisory. The full development dependency audit reports 8 findings, while the production-only audit reports none. Do not treat either item as completed Phase 10 work.
- **Phase 10:** The planned final UI redesign, complete button audit, and deployment preparation have not started. No deployment was performed.

---

## Live Monitoring (Prometheus & Grafana)

The backend exposes a lightweight, unauthenticated Prometheus metrics endpoint at `GET /metrics` (controlled by `ENABLE_PROMETHEUS_METRICS`, enabled by default). It never exposes passwords, emails, JWTs, API keys, or user IDs in labels. Dynamic route parameters are normalized to FastAPI route templates (e.g., `/api/tasks/{task_id}`), and unmatched routes map to `/unmatched` to prevent high-cardinality labels.

### Architecture

- **Backend (Render):** FastAPI middleware and services export custom `planner_*` metrics plus default Python/process metrics at `https://ai-daily-planner-api.onrender.com/metrics`.
- **Prometheus (Docker Desktop on Windows):** Scrapes `/metrics` every 15 seconds. Preserve your existing working Render scrape configuration; a commented production example is included in `monitoring/prometheus.yml`.
- **Grafana (Docker Desktop on Windows):** Imports `monitoring/grafana/dashboards/dayflow-backend-monitoring.json` and connects to your existing Prometheus datasource (`DS_PROMETHEUS`). Provisioning templates live in `monitoring/grafana/provisioning/`.

### Metrics Exported

| Metric | Type | Labels | Description |
| --- | --- | --- | --- |
| `planner_http_requests_total` | Counter | `method`, `path`, `status_code` | Total HTTP requests handled by the API (excluding `/metrics`). |
| `planner_http_request_duration_seconds` | Histogram | `method`, `path` | HTTP request latency buckets (`0.01s`–`10s`). |
| `planner_auth_events_total` | Counter | `action`, `outcome` | Auth events (`register`, `login` with `success`, `failure`, `conflict`, `inactive`). |
| `planner_database_connected` | Gauge | *(none)* | MongoDB Atlas connectivity (`1`=connected, `0`=disconnected). |
| `planner_database_operation_duration_seconds` | Histogram | `operation` | MongoDB `connect` and `ping` latency in seconds. |
| `planner_database_errors_total` | Counter | `operation` | MongoDB failures during `connect`, `ping`, or `request` handling. |
| `planner_ai_requests_total` | Counter | `action`, `provider`, `outcome` | AI assistant requests grouped by action, provider, and outcome. |
| `planner_ai_request_duration_seconds` | Histogram | `action`, `provider`, `outcome` | AI assistant request latency (`0.05s`–`30s`). |
| `planner_ai_errors_total` | Counter | `provider`, `error_type` | Provider errors (`rate_limit`, `http_4xx`, `http_5xx`, `validation_error`, `timeout`, `network_error`, `not_configured`). |
| `planner_ai_fallbacks_total` | Counter | `action`, `reason` | Deterministic fallback invocations by action and reason. |
| `planner_ai_model_requests_total` | Counter | `provider`, `model`, `action`, `outcome` | Requests grouped by provider and model (`openai/gpt-oss-20b` or `deterministic-rule-based`). |
| `planner_llm_tokens_total` | Counter | `provider`, `model`, `token_type` | `input`, `output`, and `total` tokens recorded **only** when Groq returns valid non-negative integer usage counts. |
| `process_cpu_seconds_total` | Counter | *(none)* | Exported automatically by `prometheus_client` on Linux (Render). |
| `process_resident_memory_bytes` | Gauge | *(none)* | Exported automatically by `prometheus_client` on Linux (Render). |

### Unavailable Metrics (Reported Honestly)

- **Estimated LLM API Cost (`planner_llm_estimated_cost_usd_total`):** Intentionally not emitted because authoritative pricing for Groq `openai/gpt-oss-20b` is not configured. The Grafana panel displays **No Data** rather than fabricated numbers.
- **Process CPU/Memory on Windows local runs:** `prometheus_client`'s `ProcessCollector` requires Linux `/proc`; CPU and memory panels populate on Render (Linux) and show **No Data** when scraping a local Windows backend.

### Grafana Dashboard Panels (`DayFlow Backend Monitoring`)

1. Total API Requests — `sum(planner_http_requests_total)`
2. API Requests Per Second — `sum(rate(planner_http_requests_total[5m]))`
3. Average API Response Time — `sum(rate(planner_http_request_duration_seconds_sum[5m])) / sum(rate(planner_http_request_duration_seconds_count[5m]))`
4. P95 API Response Time (with P50 & P99) — `histogram_quantile(0.95, sum by (le) (rate(planner_http_request_duration_seconds_bucket[5m])))`
5. API Error Rate — `100 * (sum(rate(planner_http_requests_total{status_code=~"[45].."}[5m])) or vector(0)) / sum(rate(planner_http_requests_total[5m]))`
6. Backend CPU Usage — `100 * rate(process_cpu_seconds_total[5m])`
7. Backend Memory Usage — `process_resident_memory_bytes / 1024 / 1024`
8. AI Assistant Requests — `sum by (provider, action, outcome) (rate(planner_ai_requests_total[5m]))`
9. AI Success and Failure Rate — `100 * (sum(rate(planner_ai_requests_total{outcome="success"}[5m])) or vector(0)) / sum(rate(planner_ai_requests_total[5m]))`
10. AI Response Time — `sum by (provider, action) (rate(planner_ai_request_duration_seconds_sum[5m])) / sum by (provider, action) (rate(planner_ai_request_duration_seconds_count[5m]))`
11. LLM Token Usage — `sum by (model, token_type) (increase(planner_llm_tokens_total[1h]))`
12. Estimated LLM API Cost — `sum(increase(planner_llm_estimated_cost_usd_total[24h]))` *(No Data until pricing is configured)*
13. Authentication Events — `sum by (action, outcome) (increase(planner_auth_events_total[1h]))`
14. MongoDB Connection Status — `planner_database_connected`
15. API Requests by Route — `sum by (method, path, status_code) (planner_http_requests_total)`
16. Additional panels: HTTP 4xx & 5xx Errors Over Time, AI Fallbacks & Provider Errors, Database Operation Latency & Failures, and Slowest Endpoints (P95 Latency).

### Deployment Instructions

1. Push the backend changes to the branch deployed on Render (`autoDeploy: true` in `render.yaml`). No new environment variables or secret changes are required (`ENABLE_PROMETHEUS_METRICS` is already `"true"`).
2. Confirm `https://ai-daily-planner-api.onrender.com/metrics` returns the new `planner_*` metrics.
3. In Grafana (Docker Desktop), go to **Dashboards → Import**, upload `monitoring/grafana/dashboards/dayflow-backend-monitoring.json`, and select your existing Prometheus datasource.

---

## Documentation Index

- [Software Requirements Specification (SRS)](docs/SRS/SRS.md)
- [System Architecture](docs/Architecture/ARCHITECTURE.md)
- [ER Diagram & Database Design](docs/ER_Diagram/ER_DIAGRAM.md)
- [Data Flow Diagrams (Level 0 & Level 1)](docs/DFD/DFD.md)
- [Use-Case Diagram](docs/Use_Case/USE_CASE.md)

---

## Implementation Roadmap

1. **Phase 1:** Workspace inspection, architecture, folder setup, dependencies, and initial documentation. *(Done)*
2. **Phase 2:** MongoDB connection, FastAPI backend, authentication, user profiles, and database models. *(Done)*
3. **Phase 3:** React frontend, responsive UI, routing, dashboard, and reusable components. *(Done)*
4. **Phase 4:** Task management, goals, routines, calendar, and user preferences. *(Done)*
5. **Phase 5:** Intelligent scheduling engine, prioritization, time-slot allocation, breaks, and conflict detection. *(Done)*
6. **Phase 6:** Groq integration, natural-language commands, Pydantic validation, clarifications, deterministic fallback, AI recommendations, and preview-only scheduling. *(Done)*
7. **Phase 7:** AI Planner Assistant for dashboard, schedules, tasks, priorities, deadlines, conflicts, and confirmation-gated changes. *(Complete; live Groq and automated acceptance checks passed.)*
8. **Phase 8:** Advanced Study and Life Planning. *(Complete: subjects, topics, examinations, revisions, previews, analytics, milestones, and habit tracking.)*
9. **Phase 9:** Notifications, Analytics and Reports. *(Complete: notification center, reminders, preferences, productivity analytics, reports, CSV export.)*
10. **Phase 10:** Final Integration, UI/UX Improvements, Button Audit, Testing and Deployment Preparation. *(Complete; deployment not performed without authorization.)*


### Frontend Visual Design

The frontend uses a Canva-inspired dark/light design system (`frontend/tailwind.config.js`, `frontend/src/index.css`) with teal-blue-purple gradient accents, glassmorphism authentication panels (`AuthBackgroundLayout`, `AuthShell`), a redesigned FullCalendar view, and gradient Recharts analytics visualizations. To display the custom authentication background across Welcome, Sign In, and Create Account, place the image file at `frontend/public/auth-bg.png`.
