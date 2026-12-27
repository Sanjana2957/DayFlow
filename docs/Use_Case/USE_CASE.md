# Use-Case Diagram

```mermaid
flowchart LR
    User([User: Student / Professional / Individual])

    subgraph Planner[AI Adaptive Daily Life Planner]
        UC1(Register / Login / Reset Password)
        UC2(Manage Profile & Preferences)
        UC3(CRUD Tasks, Goals & Routines)
        UC4(Generate Daily / Weekly Schedule)
        UC5(Review & Approve Draft Schedule)
        UC6(Chat with AI Planner via NL)
        UC7(Auto-Reschedule Postponed Tasks)
        UC8(Create Exam Study Plan)
        UC9(View Calendar & Conflicts)
        UC10(Track Productivity Analytics)
        UC11(Receive & Manage Reminders)
    end

    User --> UC1
    User --> UC2
    User --> UC3
    User --> UC4
    User --> UC5
    User --> UC6
    User --> UC7
    User --> UC8
    User --> UC9
    User --> UC10
    User --> UC11
```
