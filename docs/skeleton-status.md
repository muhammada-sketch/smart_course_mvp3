# SmartCourse — Service Skeleton Status

> Week 1 Deliverable | Last updated: 2026-02
> Audited against: SmartCourse_description.txt functional requirements

---

## Summary

| Service | Week 1 Status | Week 2 Status | Notes |
|---|---|---|---|
| user-service | ✅ Complete | ✅ Complete | Profile management, password change, Kafka events |
| course-service | ✅ Complete | ✅ Complete | Full CRUD + publish workflow + Redis cache |
| enrollment-service | ✅ Complete | ✅ Complete | Enrollment lifecycle, progress, prerequisites, Temporal |
| analytics-service | ✅ Complete | ✅ Complete | All 5 Kafka topics consumed, 6 dashboard endpoints |
| course-orchestrator | ✅ Complete | ✅ Complete | Full Saga with compensation |
| enrollment-orchestrator | ✅ Complete | ✅ Complete | Full Saga with compensation |

---

## user-service

### Required per spec
- User registration
- Role management (student / instructor / admin)
- Authentication & authorization
- Expose user metadata to other services

### Implementation Status

| Feature | Status | Location |
|---|---|---|
| POST `/auth/register` — register user | ✅ | `routers/auth.py` → `services/auth_service.py` |
| POST `/auth/login` — get JWT | ✅ | `routers/auth.py` → `services/auth_service.py` |
| JWT token generation (HS256) | ✅ | `core/security.py` → `create_access_token()` |
| JWT token validation (shared) | ✅ | `core/security.py` → `verify_token()` |
| GET `/users/me` — own profile | ✅ | `routers/users.py` |
| PATCH `/users/me` — update name | ✅ | `routers/users.py` → `services/user_service.py` |
| PATCH `/users/me/password` — change password | ✅ | `routers/users.py` → `services/user_service.py` |
| GET `/users/{id}` — metadata for other services | ✅ | `routers/users.py` |
| PATCH `/users/{id}/role` — admin role assignment | ✅ | `routers/users.py` → `services/user_service.py` |
| Role enum: STUDENT / INSTRUCTOR / ADMIN | ✅ | `models/user.py` |
| Password hashing (bcrypt) | ✅ | `core/security.py` |
| CORS middleware | ✅ | `main.py` |
| Request logging middleware | ✅ | `core/middleware.py` |
| Kafka: emit `user.registered` on register | ✅ | `core/kafka.py` + `services/auth_service.py` |
| Repository pattern (`repository/`) | ✅ | `repository/user_repository.py` |
| Service layer (business logic in service) | ✅ | `services/auth_service.py`, `services/user_service.py` |

### Known Limitations / Out of Scope for Week 1
| Item | Notes |
|---|---|
| `is_active` flag on users | Spec mentioned as future — all users currently active |
| Email verification | Not in spec MVP |
| OAuth / social login | Not in spec |
| Token refresh endpoint | Not in spec (30-min expiry acceptable for MVP) |

---

## course-service

### Required per spec
- Course creation and updates
- Module & lesson management
- Content storage (Markdown)
- Course publishing workflow initiation

### Implementation Status

| Feature | Status | Location |
|---|---|---|
| POST `/courses/` — create course | ✅ | `routers/courses.py` → `services/course_service.py` |
| GET `/courses/` — list courses | ✅ | `routers/courses.py` |
| GET `/courses/?search=` — title search | ✅ | `routers/courses.py` → `services/course_service.py` → `repository/course_repository.py` |
| GET `/courses/{id}` — get course (cache-first) | ✅ | `services/course_service.py` (Redis cache-aside) |
| PUT `/courses/{id}` — update course | ✅ | `routers/courses.py` → `services/course_service.py` |
| DELETE `/courses/{id}` — delete course | ✅ | `routers/courses.py` → `services/course_service.py` |
| POST `/courses/{id}/publish` — trigger workflow | ✅ | `services/course_service.py` → `services/publishing.py` |
| Course status: DRAFT → PUBLISHING → READY | ✅ | `models/course.py` |
| Module CRUD (5 endpoints) | ✅ | `routers/modules.py` → `services/module_service.py` |
| Lesson CRUD (5 endpoints) | ✅ | `routers/lessons.py` → `services/lesson_service.py` |
| Markdown content on lessons | ✅ | `models/lesson.py` (`content` TEXT column) |
| Asset metadata on lessons (mocked) | ✅ | `schemas/lesson.py` (`asset_metadata` dict) |
| `enrollment_limit` field | ✅ | `models/course.py` |
| `prerequisite_course_ids` field | ✅ | `models/course.py` |
| RBAC: students read-only, instructors write own | ✅ | `dependencies.py` |
| Redis write-through cache | ✅ | `repository/course_cache.py` |
| Redis cache invalidation on update/delete | ✅ | `services/course_service.py` |
| Internal API for orchestrator (`/internal/*`) | ✅ | `routers/internal.py` |
| Internal API: enrollment-info for enrollment-service | ✅ | `routers/internal.py` |
| Kafka: emit `course.published` (via orchestrator) | ✅ | `routers/internal.py` → `services/course_service.py` → `services/events.py` |
| Repository pattern | ✅ | `repository/` directory |
| Service layer (3-layer separation) | ✅ | `services/` directory |
| Request logging, CORS middleware | ✅ | `core/middleware.py` |

### Known Limitations / Out of Scope for Week 1
| Item | Notes |
|---|---|
| Full-text search (PostgreSQL FTS / vector) | Title substring search implemented; FTS is Week 3 (GenAI) |
| Actual file upload/storage | `asset_metadata` is a JSON dict — file storage is mocked per spec |
| Content chunking for embeddings | Placeholder in course-orchestrator — Week 3 |

---

## enrollment-service

### Required per spec
- Student enrollment into courses
- Enrollment validation (duplicates, limits, prerequisites)
- Progress tracking initialization
- Completion tracking

### Implementation Status

| Feature | Status | Location |
|---|---|---|
| POST `/enrollments/` — enroll (idempotent) | ✅ | `routers/enrollments.py` → `services/enrollment.py` |
| GET `/enrollments/my` — own enrollments | ✅ | `routers/enrollments.py` |
| GET `/enrollments/{id}` — with progress % | ✅ | `services/enrollment.py` |
| PATCH `/enrollments/{id}/progress/{lesson_id}` — mark complete | ✅ | `services/enrollment.py` |
| POST `/enrollments/{id}/complete` — complete enrollment | ✅ | `services/enrollment.py` |
| Duplicate prevention (UNIQUE index on user_id, course_id) | ✅ | `models/enrollment.py` |
| Enrollment status: ENROLLED → IN_PROGRESS → COMPLETED | ✅ | `models/enrollment.py` |
| Enrollment limit validation (HTTP to course-service) | ✅ | `services/enrollment.py` → `_validate_course_for_enrollment()` |
| Prerequisite validation (HTTP to course-service) | ✅ | `services/enrollment.py` → `_validate_course_for_enrollment()` |
| Course READY status check before enrolling | ✅ | `services/enrollment.py` → `_validate_course_for_enrollment()` |
| Progress tracking (lesson-level) | ✅ | `repository/progress.py` |
| Completion percentage calculation | ✅ | `services/enrollment.py` → `get_enrollment_with_progress()` |
| Enrollment timestamps (`enrolled_at`, `completed_at`) | ✅ | `models/enrollment.py` |
| Temporal workflow: start EnrollmentProcessingWorkflow | ✅ | `services/enrollment.py` → `start_enrollment_workflow()` |
| Internal API for orchestrator (`/internal/*`) | ✅ | `routers/internal.py` |
| Kafka: emit `enrollment.created` (via orchestrator) | ✅ | `routers/internal.py` → `services/enrollment.py` → `services/events.py` |
| Kafka: emit `progress.updated` on lesson complete | ✅ | `services/enrollment.py` → `services/events.py` |
| Repository pattern | ✅ | `repository/` directory |
| Service layer (3-layer separation) | ✅ | `services/enrollment.py` |
| httpx for inter-service HTTP calls | ✅ | `requirements.txt` |
| RBAC: only students can enroll | ✅ | `dependencies.py` |

### Known Limitations / Out of Scope for Week 1
| Item | Notes |
|---|---|
| Instructor/admin view of all enrollments | Not in spec for Week 1 |
| Enrollment cancellation / unenroll | Not in spec |
| Certificate generation | Future feature (Week 3+) |
| Notification delivery | Placeholder in orchestrator — Week 3 |

---

## analytics-service

### Required per spec
- Consume events from other services
- Maintain metrics: total students/instructors, published courses, enrollments over time, completion rate, popular courses, AI usage
- Maintain analytics-ready data models
- Support dashboards and metrics queries

### Implementation Status

| Feature | Status | Location |
|---|---|---|
| Kafka consumer (aiokafka) | ✅ | `consumers/event_consumer.py` |
| Consume `enrollment.created` | ✅ | `consumers/event_consumer.py` |
| Consume `progress.updated` | ✅ | `consumers/event_consumer.py` |
| Consume `course.published` | ✅ | `consumers/event_consumer.py` |
| Consume `ai.interaction` | ✅ | `consumers/event_consumer.py` |
| Consume `user.registered` | ✅ | `consumers/event_consumer.py` |
| Duplicate event prevention (in-memory set on `event_id`) | ✅ | `consumers/event_consumer.py` |
| Replayability (`auto_offset_reset='earliest'`) | ✅ | `consumers/event_consumer.py` |
| Metric: total_students / total_instructors / total_admins | ✅ | `models/metrics.py` → `UserStats` |
| Metric: total published courses | ✅ | `models/metrics.py` → `CourseStats` |
| Metric: enrollments over time (daily) | ✅ | `models/metrics.py` → `EnrollmentStats` |
| Metric: completion rate | ✅ | `models/metrics.py` → `CompletionStats` |
| Metric: popular courses | ✅ | `models/metrics.py` → `CoursePopularity` |
| Metric: AI usage counts | ✅ | `models/metrics.py` → `AIUsageStats` |
| GET `/analytics/overview` | ✅ | `routers/analytics.py` |
| GET `/analytics/users/stats` | ✅ | `routers/analytics.py` |
| GET `/analytics/courses/stats` | ✅ | `routers/analytics.py` |
| GET `/analytics/enrollments/trends` | ✅ | `routers/analytics.py` |
| GET `/analytics/courses/popular` | ✅ | `routers/analytics.py` |
| GET `/analytics/completion-rate` | ✅ | `routers/analytics.py` |
| Admin-only access to all analytics endpoints | ✅ | `dependencies.py` |
| Aggregation service (update metrics from events) | ✅ | `services/aggregation.py` |
| Repository pattern | ✅ | `repository/analytics.py` |
| Upsert with ON CONFLICT for idempotency | ✅ | `repository/analytics.py` |

### Known Limitations / Out of Scope for Week 1
| Item | Notes |
|---|---|
| PostgreSQL materialized views | Aggregation-on-write used instead (equivalent result); spec says "where applicable" |
| Timescale DB / Redshift-like modeling | Standard PostgreSQL used; Timescale is optional per spec |
| AI usage metrics populated | Waiting on GenAI service (Week 3) — table and handler exist |
| CDC (Debezium) | Spec says "conceptual or optional" — manual Kafka events used instead |

---

## course-orchestrator (Temporal Worker)

### Required per spec
- Temporal workflow for course publishing
- Saga pattern for distributed writes
- Partial failures must not corrupt state
- Workflow must be resumable and observable

### Implementation Status

| Feature | Status | Location |
|---|---|---|
| Temporal worker registration | ✅ | `main.py` |
| `CoursePublishingWorkflow` (7 steps) | ✅ | `workflows/course_workflow.py` |
| Step 1: Validate course content | ✅ | `activities/course_activities.py` |
| Step 2: Set status to PUBLISHING | ✅ | `activities/course_activities.py` |
| Step 3: Chunk content | ✅ (placeholder) | `activities/course_activities.py` |
| Step 4: Generate embeddings | ✅ (placeholder) | `activities/course_activities.py` |
| Step 5: Emit course.published event | ✅ | `activities/course_activities.py` |
| Step 6: Refresh Redis cache | ✅ | `activities/course_activities.py` |
| Step 7: Set status to READY | ✅ | `activities/course_activities.py` |
| Compensation (reverse rollback) | ✅ | `workflows/course_workflow.py` → `_compensate()` |
| Retry policy (3 attempts, 2× backoff) | ✅ | Activity configs |
| HTTP-only to course-service (no direct DB) | ✅ | `activities/course_activities.py` (httpx) |
| Separate Docker service | ✅ | `docker-compose.yml` |

### Placeholders (Week 3)
| Step | Notes |
|---|---|
| Content chunking | Returns mock chunk data; will call GenAI service |
| Embedding generation | Returns mock result; will call vector DB |

---

## enrollment-orchestrator (Temporal Worker)

### Required per spec
- Temporal workflow for enrollment processing
- High throughput, idempotent operations
- Event-driven design

### Implementation Status

| Feature | Status | Location |
|---|---|---|
| Temporal worker registration | ✅ | `main.py` |
| `EnrollmentProcessingWorkflow` (6 steps) | ✅ | `workflows/enrollment_workflow.py` |
| Step 1: Validate enrollment | ✅ | `activities/enrollment_activities.py` |
| Step 2: Check prerequisites | ✅ (placeholder) | `activities/enrollment_activities.py` |
| Step 3: Check capacity | ✅ (placeholder) | `activities/enrollment_activities.py` |
| Step 4: Initialize progress records | ✅ | `activities/enrollment_activities.py` |
| Step 5: Emit enrollment.created event | ✅ | `activities/enrollment_activities.py` |
| Step 6: Send notification | ✅ (placeholder) | `activities/enrollment_activities.py` |
| Compensation (reverse rollback) | ✅ | `workflows/enrollment_workflow.py` → `_compensate()` |
| Retry policy (5 attempts, 2× backoff) | ✅ | Activity configs |
| HTTP-only to enrollment-service (no direct DB) | ✅ | `activities/enrollment_activities.py` (httpx) |
| Separate Docker service | ✅ | `docker-compose.yml` |

### Placeholders (Week 3)
| Step | Notes |
|---|---|
| Prerequisite check (in orchestrator) | Enforced in enrollment-service before workflow starts; orchestrator step is placeholder |
| Capacity check (in orchestrator) | Enforced in enrollment-service before workflow starts; orchestrator step is placeholder |
| Notification delivery | Week 3 — requires Notification Service |

---

## Docker Compose Infrastructure

| Component | Status | Port |
|---|---|---|
| postgres-users | ✅ | 5432 |
| postgres-courses | ✅ | 5433 |
| postgres-enrollment | ✅ | 5434 |
| postgres-analytics | ✅ | 5435 |
| postgres-temporal | ✅ | 5436 |
| redis | ✅ | 6379 |
| kafka | ✅ | 9092 |
| zookeeper | ✅ | 2181 (internal) |
| temporal | ✅ | 7233 |
| temporal-ui | ✅ | 8088 |
| user-service | ✅ | 8000 |
| course-service | ✅ | 8001 |
| enrollment-service | ✅ | 8002 |
| analytics-service | ✅ | 8003 |
| course-orchestrator | ✅ | (no port — Temporal worker) |
| enrollment-orchestrator | ✅ | (no port — Temporal worker) |

---

## Pending — Future Weeks

| Item | Week | Notes |
|---|---|---|
| GenAI service (RAG Q&A, summaries, quizzes) | Week 3 | Entire service missing |
| Streaming responses (SSE/WebSocket) | Week 3 | Required for AI Q&A |
| Vector DB integration | Week 3 | Required for RAG |
| Content chunking in course-orchestrator | Week 3 | Currently placeholder |
| OpenTelemetry tracing | Week 4 | Distributed tracing across services |
| Prometheus metrics | Week 4 | HTTP metrics, queue depths |
| Grafana dashboards | Week 4 | System health, enrollment trends |
| Jaeger tracing | Week 4 | Trace visualization |
| Notification service | Week 3+ | Email/push on enrollment |
| Search service | Week 3+ | Semantic search, vector indexing |
| Visual architecture diagrams | Week 1 | PlantUML file created; render with PlantUML |
| Sequence diagrams | Week 1 | To be added to docs/ |
| Load tests | Week 4 | SLO documentation |
