# Data Flow Diagrams (DFD)

## DFD Level 0 (Context Diagram)

```mermaid
flowchart LR
    USER[User] <-->|Tasks, Commands, Preferences / Schedules, Insights, Reminders| SYS((AI Adaptive Daily Life Planner))
    SYS <-->|Prompt & Structured JSON| GROQ[Groq Cloud API]
    SYS <-->|Documents & Queries| DB[(MongoDB Atlas)]
```

## DFD Level 1

```mermaid
flowchart TB
    U[User]
    DB[(MongoDB Atlas)]
    GROQ[Groq Cloud API]

    U -->|Credentials / Profile| P1[1.0 Auth & User Management]
    P1 <--> DB

    U -->|Tasks, Goals, Routines| P2[2.0 Task & Goal Management]
    P2 <--> DB

    U -->|NL Request / Generate| P3[3.0 AI Planning Assistant]
    P3 <--> GROQ
    P3 -->|Validated Draft Intent| P4[4.0 Deterministic Scheduling Engine]

    P2 -->|Pending & Fixed Items| P4
    P4 -->|Draft Schedule & Conflicts| U
    U -->|Approve Schedule| P4
    P4 <--> DB

    U -->|Exam Subject & Topics| P5[5.0 Study Planner]
    P5 --> P4
    P5 <--> DB

    DB -->|Completion & Postpone History| P6[6.0 Analytics & Feedback]
    P6 -->|Reports & Charts| U

    DB -->|Upcoming Deadlines & Blocks| P7[7.0 Notification Worker]
    P7 -->|Reminders| U
```
