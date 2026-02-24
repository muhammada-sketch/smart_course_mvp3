# SmartCourse — Bounded Context Definitions

> Week 1 Deliverable | Last updated: 2026-02
> Based on Domain-Driven Design (DDD) principles

---

## Overview

A **bounded context** is a specific area of the domain where a particular domain model applies. Each context has its own **ubiquitous language** — the terms used in that context have precise meanings that may differ from the same word in another context.

For example, the word **"user"** means different things across contexts:
- In **Identity & Access**: a `User` is a record with credentials, name, and role
- In **Course Management**: a `User` is just an `instructor_id` integer — we don't care about their name or password
- In **Learning & Enrollment**: a `User` is a `student` with an enrollment history

This is intentional. Each context models only what it needs.

---

## Context Map

```
┌─────────────────────────────────────────────────────────────────────┐
│                                                                       │
│   ┌──────────────────┐          ┌──────────────────────────────┐    │
│   │  Identity &       │          │     Course Management         │    │
│   │  Access           │          │                               │    │
│   │  (user-service)   │          │     (course-service +         │    │
│   │                   │          │      course-orchestrator)      │    │
│   └────────┬──────────┘          └──────────────┬───────────────┘    │
│            │                                     │                    │
│            │  JWT token (user_id, role)           │  Kafka: course.published │
│            ▼                                     ▼                    │
│   ┌──────────────────────────────────────────────────────────────┐   │
│   │     Learning & Enrollment                                     │   │
│   │     (enrollment-service + enrollment-orchestrator)            │   │
│   └──────────────────────────────┬───────────────────────────────┘   │
│                                  │                                    │
│                                  │  Kafka: enrollment.created         │
│                                  │  Kafka: progress.updated           │
│                                  ▼                                    │
│   ┌──────────────────────────────────────────────────────────────┐   │
│   │     Analytics & Reporting                                     │   │
│   │     (analytics-service)                                       │   │
│   └──────────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────┘
```

**Relationship types:**
- **Upstream/Downstream via events:** Course Management and Learning emit events; Analytics consumes them
- **Customer/Supplier via HTTP:** Learning calls Course Management's internal API before enrolling
- **Shared kernel:** JWT secret is shared across all contexts for token validation

---

## 1. Identity & Access Context

**Service:** `user-service`

### Core Domain Concept
Managing who can enter the system and what they are allowed to do.

### Ubiquitous Language

| Term | Meaning in this context |
|---|---|
| `User` | A person who has registered with the platform |
| `Email` | The unique identifier for a user; always stored lowercase |
| `Password` | A bcrypt-hashed secret; never stored or transmitted in plaintext |
| `Role` | A label that determines capability: `STUDENT`, `INSTRUCTOR`, or `ADMIN` |
| `Token` | A signed JWT string that proves identity for 30 minutes |
| `Registration` | The act of creating a new User record |
| `Login` | The act of authenticating and receiving a Token |
| `Profile` | The publicly visible attributes of a User: name and email |

### Aggregate Roots
- **User** — the only aggregate. It owns: credentials, role, profile, timestamps.

### Domain Events Produced
| Event | Kafka Topic | When |
|---|---|---|
| UserRegistered | `user.registered` | Immediately after a new User is persisted |

### Domain Events Consumed
*(None — this context does not consume events)*

### What this context does NOT care about
- Whether a user has any courses or enrollments
- Course content or publishing status
- Analytics or reporting
- Progress records

---

## 2. Course Management Context

**Services:** `course-service`, `course-orchestrator`

### Core Domain Concept
Structuring, storing, and publishing educational content.

### Ubiquitous Language

| Term | Meaning in this context |
|---|---|
| `Course` | The top-level container for educational content, owned by one Instructor |
| `Instructor` | The creator/owner of a Course (represented only as an integer `instructor_id`) |
| `Module` | A logical grouping of Lessons within a Course |
| `Lesson` | The smallest unit of content; carries Markdown text and optional asset metadata |
| `Content` | Markdown text in a Lesson |
| `Asset` | File metadata (PDF, video URL) attached to a Lesson (mocked in MVP) |
| `Draft` | Initial Course status — content is being authored, not visible to students |
| `Publishing` | Transient status — Temporal workflow is running |
| `Ready` | Final published status — Course is available for enrollment |
| `Publishing Workflow` | The Temporal saga that transitions a Course from Draft to Ready |
| `Validation` | Checking a Course has at least one Module and one Lesson |
| `Cache` | Redis storage for fast Course reads (write-through, TTL 3600s) |
| `Enrollment Info` | Constraints exposed to Enrollment context: capacity limit, prerequisites |

### Aggregate Roots
- **Course** — owns its Modules and Lessons. Cascade delete applies.

### Domain Events Produced
| Event | Kafka Topic | When |
|---|---|---|
| CoursePublished | `course.published` | When course-orchestrator emits after successful publish saga |

### Domain Events Consumed
*(None — this context does not consume events)*

### What this context does NOT care about
- Who is enrolled in a course
- Progress records or completion state
- User credentials or authentication
- Analytics aggregations

---

## 3. Learning & Enrollment Context

**Services:** `enrollment-service`, `enrollment-orchestrator`

### Core Domain Concept
Managing the relationship between a student and a course over time — from first enrollment through completion.

### Ubiquitous Language

| Term | Meaning in this context |
|---|---|
| `Student` | A User with role=STUDENT who can enroll in courses |
| `Enrollment` | The relationship between a Student and a Course |
| `Enrolled` | Initial enrollment state — student is registered but hasn't started |
| `In Progress` | Student has completed at least one Lesson |
| `Completed` | Student has explicitly marked the enrollment as finished |
| `Progress` | Per-lesson completion state for a specific Enrollment |
| `Lesson Completion` | The act of marking a specific Lesson as done within an Enrollment |
| `Completion Percentage` | `completed_lessons / total_lessons * 100` for a given Enrollment |
| `Idempotent Enrollment` | Re-enrolling in an already-enrolled course returns the existing Enrollment |
| `Enrollment Limit` | Maximum number of students that can enroll in a Course (from Course context) |
| `Prerequisite` | A Course that must be Completed before enrolling in another |
| `Enrollment Workflow` | Temporal saga: validate → initialize progress → emit event → notify |
| `Progress Initialization` | Creating one Progress record per Lesson when enrollment is processed |

### Aggregate Roots
- **Enrollment** — owns its Progress records. Cascade delete applies.

### Domain Events Produced
| Event | Kafka Topic | When |
|---|---|---|
| EnrollmentCreated | `enrollment.created` | After enrollment-orchestrator processes the enrollment |
| ProgressUpdated | `progress.updated` | When a student marks a lesson complete |

### Domain Events Consumed
*(None — this context does not consume events)*

### External Dependencies (Customer relationship)
- Calls **Course Management** at `GET /internal/courses/{id}/enrollment-info` to validate before enrolling

### What this context does NOT care about
- Course content (titles, descriptions, Markdown)
- Who the instructor is
- How courses are published
- Analytics aggregations
- User credentials

---

## 4. Analytics & Reporting Context

**Service:** `analytics-service`

### Core Domain Concept
Aggregating domain events into metrics that support business decisions and platform monitoring.

### Ubiquitous Language

| Term | Meaning in this context |
|---|---|
| `Metric` | A single aggregated measurement (e.g. `total_students = 142`) |
| `Enrollment Trend` | Daily count of new and cumulative enrollments |
| `Completion Rate` | `completed_enrollments / total_enrollments * 100` |
| `Popularity Score` | A weighted score combining enrollment count and completion rate for a course |
| `User Stats` | Counts of registered users by role (students, instructors, admins) |
| `Course Stats` | Total courses and published vs draft breakdown |
| `AI Usage` | Daily counts of AI interactions by type (Q&A, summary, quiz) |
| `Event` | A Kafka message from another context that triggers a metric update |
| `Idempotency` | Processing the same event_id twice must not double-count |
| `Dashboard` | A set of query endpoints that serve aggregated metrics |

### Aggregate Roots
- **UserStats** (singleton) — total registered users by role
- **CourseStats** (singleton) — total courses and published breakdown
- **CompletionStats** (singleton) — overall completion rate
- **EnrollmentStats** (per day) — daily enrollment activity
- **CoursePopularity** (per course) — popularity ranking
- **AIUsageStats** (per day) — AI interaction counts

### Domain Events Consumed
| Event | Source Topic | What it updates |
|---|---|---|
| UserRegistered | `user.registered` | UserStats: increment by role |
| EnrollmentCreated | `enrollment.created` | EnrollmentStats, CompletionStats, CoursePopularity |
| ProgressUpdated | `progress.updated` | CompletionStats, CoursePopularity |
| CoursePublished | `course.published` | CourseStats: total_published_courses++ |
| AIInteraction | `ai.interaction` | AIUsageStats: increment by type |

### Domain Events Produced
*(None — this context is a pure consumer)*

### What this context does NOT care about
- How enrollments are created (Temporal workflows, HTTP, etc.)
- Who the instructor is or their credentials
- Lesson-level content
- Authentication or authorization
- Sending notifications

---

## 5. Course Orchestration Context

**Service:** `course-orchestrator` (Temporal worker)

### Core Domain Concept
Executing the course publishing saga reliably with failure recovery.

### Ubiquitous Language

| Term | Meaning in this context |
|---|---|
| `Workflow` | A durable, resumable execution of the publishing saga |
| `Activity` | A single step in the workflow (e.g. validate, update status) |
| `Saga` | A sequence of steps where each has a corresponding compensation |
| `Compensation` | The rollback action taken when a later step fails |
| `Task Queue` | `course-publishing` — Temporal's queue for this worker |
| `Workflow ID` | Unique ID (`course-publish-{id}-{timestamp}`) used for deduplication |
| `Validation Result` | Outcome of checking a course has ≥1 module and ≥1 lesson |
| `Chunk` | A subdivision of course content for future embedding generation |
| `Embedding` | Vector representation of content for semantic search (Week 3 placeholder) |

### What this context does NOT own
- No database
- No HTTP server (does not receive external requests)
- Course data is owned by Course Management context

### What this context does NOT care about
- Who the student is
- Enrollment records
- Analytics

---

## 6. Enrollment Orchestration Context

**Service:** `enrollment-orchestrator` (Temporal worker)

### Core Domain Concept
Executing the enrollment processing saga reliably with failure recovery.

### Ubiquitous Language

| Term | Meaning in this context |
|---|---|
| `Workflow` | A durable, resumable execution of the enrollment processing saga |
| `Activity` | A single step in the workflow |
| `Saga` | Sequence with compensation for failure recovery |
| `Task Queue` | `enrollment-processing` — Temporal's queue for this worker |
| `Workflow ID` | `enroll-{enrollment_id}-{timestamp}` |
| `Progress Initialization` | Creating one Progress record per Lesson in the enrolled Course |
| `Capacity Check` | Verifying enrollment limit has not been exceeded (placeholder in orchestrator, enforced in enrollment-service) |
| `Prerequisite Check` | Verifying student completed required courses (placeholder in orchestrator, enforced in enrollment-service) |
| `Notification` | Placeholder for Week 3 — email/push notification on enrollment |

### What this context does NOT own
- No database
- No HTTP server
- Enrollment and progress data is owned by Learning & Enrollment context

### What this context does NOT care about
- Course content structure
- Analytics
- Authentication

---

## Context Relationships Summary

```
Context                     ──produces──►  Context
─────────────────────────────────────────────────────
Identity & Access           ──► [user.registered]  ──► Analytics & Reporting
Course Management           ──► [course.published] ──► Analytics & Reporting
Learning & Enrollment       ──► [enrollment.created, progress.updated] ──► Analytics & Reporting
Learning & Enrollment       ──► HTTP /internal/courses/{id}/enrollment-info ──► Course Management
Course Management           ──► Temporal workflow trigger ──► Course Orchestration
Course Orchestration        ──► HTTP /internal/courses/{id}/* ──► Course Management
Learning & Enrollment       ──► Temporal workflow trigger ──► Enrollment Orchestration
Enrollment Orchestration    ──► HTTP /internal/enrollments/{id}/* ──► Learning & Enrollment
```
