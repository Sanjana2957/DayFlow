# System Architecture

## Architectural Principles

1. **Modular Monolith Backend:** FastAPI routes stay thin and delegate business logic to dedicated services (`auth`, `tasks`, `goals`, `scheduler`, `ai`, `study_planner`, `analytics`, `notifications`).
2. **Deterministic Scheduling Guardrail:** The AI (Groq Cloud API) suggests intents, priorities, task extractions, and candidate time slots using structured JSON validated by Pydantic. The deterministic Python **Scheduling Engine** always validates conflicts, protects fixed commitments/completed items, inserts breaks, and produces feasible preview schedules for user approval before persistence.
3. **Strict User Data Isolation:** Every database query is scoped by authenticated `user_id` (`ObjectId`).
4. **UTC Storage, Local Display:** All timestamps are stored in UTC in MongoDB Atlas and converted to/from the user's configured IANA timezone at the API/UI boundary.
5. **Graceful Degradation:** If Groq API or optional Hugging Face/FAISS services are unavailable or unconfigured, the planner falls back to the deterministic scheduling engine and rule-based prioritization.

## High-Level Architecture Diagram

```mermaid
flowchart LR
    U[User: Browser / Mobile] --> FE[React + Vite Frontend]
    FE -->|HTTPS + JWT / REST| API[FastAPI Backend]

    subgraph Backend[FastAPI Application]
        direction TB
        RT[API Routes] --> SVC[Domain Services]
        SVC --> SCH[Deterministic Scheduling Engine]
        SVC --> AI[AI Service Layer]
        SVC --> NOTIF[APScheduler Notification Worker]
        API --> MON[Prometheus /metrics & /health]
    end

    SVC --> DB[(MongoDB Atlas)]
    AI -->|Structured JSON| GROQ[Groq Cloud API]
    AI -.->|Optional Embeddings| HF[Hugging Face + FAISS]
    MON --> PROM[Prometheus] --> GRAF[Grafana]
```

## Module Responsibilities

| Backend Module | Path | Responsibility |
| --- | --- | --- |
| Routes | `backend/app/routes/` | FastAPI endpoints, request validation, auth dependencies |
| Models | `backend/app/models/` | MongoDB document builders, collection constants, indexes |
| Schemas | `backend/app/schemas/` | Pydantic v2 request/response and AI structured-output schemas |
| Services | `backend/app/services/` | Core business logic and DB orchestration |
| Scheduler | `backend/app/scheduler/` | Deterministic prioritization, slot allocation, conflict detection, breaks, rescheduling |
| AI | `backend/app/ai/` | Groq client, prompt templates, NL parser, fallback engine, optional embeddings/FAISS |
| Database | `backend/app/database/` | MongoDB Atlas connection lifecycle and index initialization |
| Monitoring | `backend/app/monitoring/` | Prometheus metrics, structured logging, health checks |
| Utils | `backend/app/utils/` | Password hashing, JWT helpers, timezone conversion, ObjectId helpers |

## Deployment Topology

- **Frontend:** Vercel (static SPA build from `frontend/dist`)
- **Backend:** Render (Dockerized FastAPI + Uvicorn service)
- **Database:** MongoDB Atlas (managed replica set)
- **Monitoring:** Prometheus scraping `/metrics` + Grafana dashboard (Docker Compose for local/ops)

## Environment Note (Local Dev)

Local environment detected during Phase 1:
- Python `3.14.6`
- Node.js `v24.18.0`
- npm `11.16.0`
- Git `2.52.0.windows.1`

For Docker/Render deployment and optional ML wheels (`faiss-cpu`, `sentence-transformers`), Python **3.11 or 3.12** is recommended for maximum prebuilt wheel compatibility.
