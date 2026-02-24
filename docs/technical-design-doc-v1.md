# SmartCourse — Technical Design Document v1

> Week 1 Deliverable | Last updated: 2026-02
> Status: Live (Week 1 & 2 fully implemented)

---

## 1. System Overview

### What is SmartCourse?

SmartCourse is an intelligent learning management platform (LMS) backend. It enables:
- **Instructors** to create, structure, and publish courses with modules and lessons
- **Students** to browse courses, enroll, track lesson-by-lesson progress, and complete courses
- **Admins** to manage roles and access platform-wide analytics
- **Platform operators** to observe system health, enrollment trends, and publishing workflows

### High-Level Architecture

```
┌──────────────┐    HTTP/JWT     ┌─────────────────────────────────────────────┐
│  API Clients │ ──────────────► │              Service Layer                   │
│  (web/mobile)│                 │                                               │
└──────────────┘                 │  user-service   course-service               │
                                 │  :8000          :8001                         │
                                 │                                               │
                                 │  enrollment-svc  analytics-service           │
                                 │  :8002           :8003                        │
                                 └────────┬──────────────┬────────────────────┘
                                          │              │
                          ┌───────────────▼──┐  ┌───────▼────────────────────┐
                          │  Async Workers   │  │     Infrastructure          │
                          │  (Temporal)      │  │  PostgreSQL × 4             │
                          │  course-orch     │  │  Redis                      │
                          │  enrollment-orch │  │  Kafka                      │
                          └──────────────────┘  └────────────────────────────┘
```

### Tech Stack

| Layer | Technology | Why |
|---|---|---|
| **API Framework** | FastAPI (Python 3.11) | Async-native, auto-docs, Pydantic validation |
| **Database** | PostgreSQL 16 (asyncpg) | ACID guarantees, JSON columns, array types |
| **ORM** | SQLAlchemy 2.0 async | Async sessions, type-safe queries |
| **Cache** | Redis 7 | Sub-millisecond course reads, write-through |
| **Messaging** | Kafka (Confluent 7.5) | Durable, replayable event stream |
| **Workflow** | Temporal 1.24 | Durable, resumable sagas with compensation |
| **Auth** | JWT (HS256, python-jose) | Stateless, shared secret across services |
| **Container** | Docker Compose | Local dev parity, service isolation |

---

## 2. Service Responsibilities

### user-service
**Primary responsibility:** Issue JWT tokens and manage user identity and roles.

| Owns | Does NOT do |
|---|---|
| `users` table | Course data |
| JWT token creation | Enrollment records |
| Role assignment | Analytics |
| Password hashing | Any cross-service auth calls |

At runtime, other services **never call user-service** to validate a token — they verify the JWT locally using the shared `JWT_SECRET_KEY`. user-service is only called for registration, login, and profile management.

---

### course-service
**Primary responsibility:** Manage course content (courses, modules, lessons) and drive the publishing workflow.

| Owns | Does NOT do |
|---|---|
| `courses`, `modules`, `lessons` tables | Track who enrolled |
| Redis cache for course reads | Generate analytics |
| Publishing state machine (DRAFT → PUBLISHING → READY) | User identity management |
| Internal HTTP endpoints for orchestrator | Process Temporal workflow steps internally |

---

### enrollment-service
**Primary responsibility:** Manage student enrollment lifecycle and lesson-level progress tracking.

| Owns | Does NOT do |
|---|---|
| `enrollments`, `progress` tables | Store course content |
| Enrollment state machine (ENROLLED → IN_PROGRESS → COMPLETED) | Issue JWT tokens |
| Prerequisite and capacity validation (via HTTP to course-service) | Generate analytics |
| Progress initialization (via Temporal orchestrator) | Store user profiles |

---

### analytics-service
**Primary responsibility:** Consume domain events and maintain aggregated metrics for dashboards.

| Owns | Does NOT do |
|---|---|
| `user_stats`, `course_stats`, `enrollment_stats`, `completion_stats`, `course_popularity`, `ai_usage_stats` tables | Store raw business data |
| All Kafka event consumption | Call other services' APIs |
| Dashboard query endpoints | Produce Kafka events |
| Idempotent event processing | Authentication |

---

### course-orchestrator *(Temporal worker)*
**Primary responsibility:** Execute the CoursePublishingWorkflow saga.

Steps it drives: validate → set PUBLISHING → chunk content (Week 3) → generate embeddings (Week 3) → emit Kafka event → refresh cache → set READY.
Handles compensation (rollback) on any step failure.

---

### enrollment-orchestrator *(Temporal worker)*
**Primary responsibility:** Execute the EnrollmentProcessingWorkflow saga.

Steps it drives: validate enrollment → check prerequisites → check capacity → initialize progress records → emit enrollment.created Kafka event → send notification (Week 3).
Handles compensation (rollback) on any step failure.

---

## 3. Sync vs Async Decisions

### Decision Framework

| Pattern | Use when | Avoid when |
|---|---|---|
| **Sync HTTP** | Caller needs an immediate answer to continue its flow | Operation is slow, non-critical, or can be decoupled |
| **Async Kafka** | Consumer(s) can process later, multiple consumers possible | Caller needs confirmation to continue |
| **Async Temporal** | Multi-step distributed transaction with failure recovery | Simple single-step operations |

---

### SYNC (HTTP) — Chosen Paths

#### User login → user-service
**Why sync:** The client cannot proceed until it has a JWT token. The login response IS the precondition for all subsequent requests. Blocking is acceptable because it's a fast, single-DB lookup.

#### Get course details → course-service
**Why sync:** The client is waiting to render a course page. The response is needed immediately. Latency is mitigated by Redis cache (cache-hit ≈ sub-millisecond).

#### Enrollment validation → course-service (before enrolling)
**Why sync:** enrollment-service calls `GET /internal/courses/{id}/enrollment-info` before creating an enrollment record. This is a **guard check** — if the course is full or not READY, the enrollment must be rejected immediately with an error. An async check would allow invalid enrollments to be created and then rolled back, which is more complex.

#### course-orchestrator → course-service internal endpoints
**Why sync:** Each activity in the publishing workflow is a step in a saga. The orchestrator must know whether step N succeeded before attempting step N+1. Temporal wraps each HTTP call with retry logic, making it reliable without sacrificing the sequential guarantee.

#### enrollment-orchestrator → enrollment-service internal endpoints
**Why sync:** Same reason as above — progress initialization must complete before emitting the Kafka event. Sequential saga steps require synchronous confirmation.

---

### ASYNC (Kafka events) — Chosen Paths

#### Enrollment created → analytics-service
**Why async:** analytics-service does not need to respond to the enrollment. It updates counters in the background. Decoupling means a slow analytics DB does not block student enrollment. Multiple consumers (future: notification service) can independently subscribe to `enrollment.created`.

#### Course published → analytics-service
**Why async:** The course is already READY when the event is emitted. The analytics counter update (`total_published_courses++`) is a background bookkeeping task — it does not affect the course's availability to students.

#### Progress updated → analytics-service
**Why async:** Marking a lesson complete is student-facing and should feel instant. Analytics aggregation (completion rate, popular courses) is best-effort background work. Students should not experience latency from analytics writes.

#### User registered → analytics-service
**Why async:** Registration completes when the user row is inserted and JWT returned. Updating `total_students` is an internal metric that does not affect the user's experience. If Kafka is down at registration time, the event is lost — acceptable for analytics (non-critical) but unacceptable for the registration itself.

---

### ASYNC (Temporal workflows) — Chosen Paths

#### Course publishing workflow
**Why Temporal:** Publishing is a **multi-step distributed write** across the course DB, Redis cache, and Kafka. Any step can fail independently. Temporal provides:
- **Durability:** If the worker crashes mid-publish, Temporal replays from the last checkpoint
- **Compensation:** If step 5 (emit event) fails after step 4 (cache), step 4 is rolled back
- **Observability:** Every step is visible in Temporal UI with full history
- **Retries:** Each activity has configurable retry policy (3 attempts, 2× backoff)

A simple HTTP call chain would have no recovery mechanism on partial failure.

#### Enrollment processing workflow
**Why Temporal:** Enrollment processing involves: creating progress records for every lesson in the course (potentially 50+ DB writes), emitting a Kafka event, and future notification delivery. This is too long for a synchronous request. Temporal provides:
- **High throughput:** Enrollment creation returns immediately; workflow runs async
- **Idempotency:** Workflow ID is deterministic (`enroll-{id}-{timestamp}`) — re-triggers are safe
- **Backpressure:** Temporal queues work; workers process at their own pace
- **Compensation:** Progress records are deleted and enrollment rolled back on failure

---

## 4. RBAC Matrix

All services share JWT tokens with the same payload: `{ user_id, email, role }`.

### user-service

| Endpoint | STUDENT | INSTRUCTOR | ADMIN | Public |
|---|---|---|---|---|
| POST `/auth/register` | — | — | — | ✅ |
| POST `/auth/login` | — | — | — | ✅ |
| GET `/users/me` | ✅ | ✅ | ✅ | — |
| PATCH `/users/me` | ✅ | ✅ | ✅ | — |
| PATCH `/users/me/password` | ✅ | ✅ | ✅ | — |
| GET `/users/{id}` | ✅ | ✅ | ✅ | — |
| PATCH `/users/{id}/role` | ❌ | ❌ | ✅ | — |

### course-service

| Endpoint | STUDENT | INSTRUCTOR | ADMIN | Public |
|---|---|---|---|---|
| GET `/courses/` | ✅ | ✅ | ✅ | — |
| GET `/courses/{id}` | ✅ | ✅ | ✅ | — |
| POST `/courses/` | ❌ | ✅ | ✅ | — |
| PUT `/courses/{id}` | ❌ | ✅ (own) | ✅ | — |
| DELETE `/courses/{id}` | ❌ | ✅ (own) | ✅ | — |
| POST `/courses/{id}/publish` | ❌ | ✅ (own) | ✅ | — |
| GET `/courses/{id}/modules/*` | ✅ | ✅ | ✅ | — |
| POST/PUT/DELETE modules | ❌ | ✅ (own) | ✅ | — |
| GET `/courses/{id}/modules/{mid}/lessons/*` | ✅ | ✅ | ✅ | — |
| POST/PUT/DELETE lessons | ❌ | ✅ (own) | ✅ | — |
| `/internal/*` | N/A | N/A | N/A | Docker network only |

### enrollment-service

| Endpoint | STUDENT | INSTRUCTOR | ADMIN | Public |
|---|---|---|---|---|
| POST `/enrollments/` | ✅ | ❌ | ❌ | — |
| GET `/enrollments/my` | ✅ | ❌ | ❌ | — |
| GET `/enrollments/{id}` | ✅ (own) | ✅ | ✅ | — |
| PATCH `/enrollments/{id}/progress/{lid}` | ✅ (own) | ❌ | ❌ | — |
| POST `/enrollments/{id}/complete` | ✅ (own) | ❌ | ❌ | — |
| `/internal/*` | N/A | N/A | N/A | Docker network only |

### analytics-service

| Endpoint | STUDENT | INSTRUCTOR | ADMIN | Public |
|---|---|---|---|---|
| GET `/analytics/*` | ❌ | ❌ | ✅ | — |

> **Own** = instructor must own the course to write to it. Ownership is checked in the service layer by comparing `instructor_id` on the Course record against the JWT `user_id`.

---

## 5. Middleware Decisions

All 4 services apply the same two middleware layers (added in reverse evaluation order):

### RequestLoggingMiddleware
**Location:** `app/core/middleware.py` in each service

**Why:** Structured request/response logging with timing. Captures method, path, status code, and duration on every request. This is essential for:
- Debugging in development (see exactly what's happening)
- Performance profiling (identify slow endpoints)
- Audit trail (who called what, when)

Applied **outermost** so it measures total request lifecycle including all other middleware.

### CORSMiddleware
**Location:** FastAPI built-in

**Why:** The frontend (or Swagger UI) runs on a different origin than the API. Without CORS headers, browsers refuse the response. Currently configured with `allow_origins=["*"]` for development — should be restricted in production.

Applied **inside** RequestLoggingMiddleware so CORS preflight responses are also logged.

---

## 6. Data Ownership Rules

### Principle: Single Writer per Table

Each table has exactly one service that writes to it. No two services write to the same table.

| Table | Owner | Other services access via |
|---|---|---|
| `users` | user-service | JWT claims (user_id, email, role) |
| `courses` | course-service | HTTP GET /courses/{id} or /internal/courses/{id}/enrollment-info |
| `modules` | course-service | HTTP GET /courses/{id}/modules/ |
| `lessons` | course-service | HTTP (lesson IDs stored in progress as logical refs) |
| `enrollments` | enrollment-service | Internal HTTP endpoints (by orchestrator) |
| `progress` | enrollment-service | Internal HTTP endpoints (by orchestrator) |
| `user_stats` | analytics-service | HTTP GET /analytics/users/stats |
| `course_stats` | analytics-service | HTTP GET /analytics/courses/stats |
| `enrollment_stats` | analytics-service | HTTP GET /analytics/enrollments/trends |
| `completion_stats` | analytics-service | HTTP GET /analytics/completion-rate |
| `course_popularity` | analytics-service | HTTP GET /analytics/courses/popular |
| `ai_usage_stats` | analytics-service | HTTP GET /analytics/overview |

### Cross-Service Data Access Rules

1. **Never read another service's database directly.** All cross-service data access goes through HTTP APIs.
2. **Internal endpoints (`/internal/*`) are network-restricted.** They have no auth — security relies on Docker network isolation. Only trusted services within `smartcourse-network` can reach them.
3. **Denormalized data is acceptable in analytics.** `course_popularity.course_title` duplicates data from course-service. This is intentional — analytics queries should not need to call course-service at read time.
4. **Logical foreign keys (integer IDs) are stored, not enforced.** E.g., `enrollments.course_id` is an integer that refers to `courses.id`, but there is no database-level FK constraint. The application layer ensures validity before writing.
5. **JWT claims carry user identity.** Services extract `user_id`, `email`, and `role` from the JWT payload without querying user-service. This is safe because the JWT is signed — tampering is detectable.

---

## 7. Caching Strategy

### Redis — Write-Through Cache for Courses

**Why write-through?** Course reads vastly outnumber writes. Once published, a course is read by potentially thousands of students. Redis write-through ensures the cache is always populated on first write — there is no cold-start cache miss for recently created/updated courses.

**Pattern:**
```
CREATE course → write to PostgreSQL → write to Redis (key: course:{id})
GET course    → check Redis first  → if miss: read PostgreSQL + populate Redis
UPDATE course → write to PostgreSQL → overwrite Redis
DELETE course → delete from PostgreSQL → invalidate Redis key
```

**TTL:** 3600 seconds (1 hour). After expiry, next read repopulates from DB.

**Publishing:** When course-orchestrator completes the publishing saga, it calls `POST /internal/courses/{id}/cache/refresh` to eagerly populate the cache with the READY status before students start reading it.

---

## 8. Failure Handling Strategy

### Temporal Saga Compensation

Both workflows follow the Saga pattern — each step tracks its own compensation action. On failure, compensation runs in reverse order:

```
Course Publishing:
  Step 7 (set READY)         → compensate: reset to PUBLISHING
  Step 6 (refresh cache)     → compensate: invalidate cache
  Step 5 (emit Kafka event)  → no compensation (event already sent; immutable)
  Step 4 (generate embeddings) → no compensation (placeholder)
  Step 3 (chunk content)     → no compensation (placeholder)
  Step 2 (set PUBLISHING)    → compensate: reset to DRAFT
  Step 1 (validate)          → no compensation (read-only)
```

### Kafka Event Failures

Kafka emission failures are **non-blocking** in all services:
- user-service: if `user.registered` fails to emit, registration still succeeds
- enrollment-service: if `enrollment.created` fails, enrollment is recorded; orchestrator retries the emit activity
- course-service: emit is handled by orchestrator with Temporal retries

### Service Unavailability

- enrollment-service calls course-service synchronously before enrolling. If course-service is down, enrollment returns HTTP 503 (not a silent failure)
- Analytics consumer continues processing from Kafka offset on restart — no data loss
- Redis unavailability: course-service falls back to PostgreSQL reads gracefully

---

## 9. Concurrency & Performance Considerations

### Duplicate Enrollment Prevention
Two concurrent enrollment requests for the same `(user_id, course_id)` are handled at the DB level via a **UNIQUE INDEX** on `(user_id, course_id)` in the `enrollments` table. If both requests pass the application-level idempotency check simultaneously, one will fail with a DB constraint violation, which the service catches and handles gracefully.

### Course Read Scalability
Redis cache absorbs the vast majority of `GET /courses/{id}` traffic. PostgreSQL only handles writes and cache misses. This allows the course-service to scale reads horizontally without DB bottleneck.

### Async Processing
Long-running operations (publishing, progress initialization) run in Temporal workers. The HTTP response to the client is fast (acknowledgement only). The actual work happens asynchronously.

### Kafka Consumer Backpressure
The analytics Kafka consumer uses `consumer_timeout_ms=1000` and processes one message at a time within a DB session. Under high load, Kafka buffers unconsumed messages. The consumer processes at its own pace without loss.

---

## 10. Why Specific Data Stores Were Chosen

### PostgreSQL — Primary Database (× 4 instances)

**Why PostgreSQL over MySQL / MongoDB:**

| Need | How PostgreSQL satisfies it |
|---|---|
| ACID transactions | Enrollment + progress writes must be atomic; partial writes corrupt learner state |
| ARRAY and JSON columns | `courses.tags` (ARRAY), `courses.prerequisite_course_ids` (JSON) without a separate table |
| UNIQUE constraints | `(user_id, course_id)` UNIQUE on enrollments prevents duplicates at the DB layer |
| Async driver | `asyncpg` is a first-class native async driver; not available for all databases |
| Schema evolution | ALTER TABLE migrations are well-understood; Alembic tooling is mature |

**Why one database per service (not shared):**
Each service owns its schema exclusively. No service can issue a JOIN across service boundaries. This enforces bounded contexts at the infrastructure level, not just application convention.

---

### Redis — Write-Through Cache

**Why Redis over Memcached / in-process LRU:**

| Need | How Redis satisfies it |
|---|---|
| Persistence across restarts | Redis RDB/AOF means cache survives container restarts; Memcached is purely in-memory |
| Structured data | Course objects serialized as JSON strings; Redis `GET`/`SET` is sufficient |
| TTL per key | Built-in `EXPIRE` on course keys (3600s); no manual expiry logic needed |
| Horizontal scalability | Redis can be promoted to Redis Cluster or Redis Sentinel without application changes |
| Sub-millisecond latency | A cache hit on `GET course:{id}` costs ~0.1ms vs ~10ms PostgreSQL round-trip |

**Why not in-process LRU (e.g., `functools.lru_cache`):**
Each service runs in Docker with potentially multiple worker processes. An in-process cache is not shared across processes — every worker would have its own stale copy. Redis is a single shared source of truth.

---

### Kafka — Event Bus

**Why Kafka over RabbitMQ / direct HTTP callbacks:**

| Need | How Kafka satisfies it |
|---|---|
| Replayability | Consumers can reset offset to `earliest` and replay all events from the start |
| Multiple consumers | `enrollment.created` can be consumed by analytics-service AND a future notification service simultaneously without any producer change |
| Durability | Messages are persisted to disk; a consumer restart does not lose unprocessed events |
| Throughput | Kafka handles millions of messages/sec; enrollment spikes during course launches are absorbed |
| Decoupling | Producers (user-service, enrollment-service, course-service) do not know who consumes their events |

**Why not direct HTTP callbacks:**
If enrollment-service called analytics-service directly on each enrollment, a slow analytics DB would block enrollment. Also, any new consumer (notifications, search indexing) would require changing enrollment-service code.

---

### Temporal — Workflow Engine

**Why Temporal over cron jobs / raw Celery / custom sagas:**

| Need | How Temporal satisfies it |
|---|---|
| Durable execution | Workflow state is persisted in `postgres-temporal`; worker crash = replay from last checkpoint |
| Saga compensation | `_compensate()` runs in reverse order; partial failures never leave data inconsistent |
| Observability | Temporal UI shows live workflow state, activity history, and failure reasons |
| Retries with backoff | Per-activity retry policy (3–5 attempts, 2× exponential backoff) is declarative |
| Long-running workflows | Progress initialization may involve 50+ DB writes; Temporal queues this without blocking HTTP |

**Why not Celery:**
Celery has no built-in saga/compensation pattern. A failed Celery task can be retried but cannot automatically roll back previous steps. Custom compensation logic in Celery means re-implementing what Temporal provides natively.

---

## 11. Scaling Strategy

### Current Architecture (Week 1–2 MVP)

All services run as single Docker containers on one host. This is intentional for development — the design choices made now enable horizontal scaling without code changes.

### How Each Component Scales

#### HTTP Services (user, course, enrollment, analytics)
**Strategy: Horizontal scaling with load balancer**

Each FastAPI service is stateless — JWT verification uses no shared memory, and all state lives in PostgreSQL or Redis. Scaling steps:
1. Run N replicas of each service behind a load balancer (Nginx / AWS ALB)
2. All replicas share the same PostgreSQL and Redis connections
3. No sticky sessions needed — any replica can handle any request

```
                 ┌─────────────────┐
Load Balancer ──►│ course-service  │──► PostgreSQL (primary)
                 │ replica 1       │──► Redis
                 ├─────────────────┤
                 │ course-service  │
                 │ replica 2       │
                 └─────────────────┘
```

#### PostgreSQL — Database Scaling
**Strategy: Read replicas + connection pooling**

- **Write traffic:** All writes go to the primary. Each service currently writes to its own isolated DB — no cross-service write contention.
- **Read traffic:** Add read replicas; route `SELECT` queries to replicas for analytics-heavy reads.
- **Connection pooling:** Use PgBouncer in front of each PostgreSQL instance to handle connection limits under high concurrency.

#### Redis — Cache Scaling
**Strategy: Redis Cluster for course data**

- Under heavy student load, `GET /courses/{id}` hits Redis. A single Redis node handles ~100K ops/sec — sufficient for MVP.
- At scale: promote to Redis Cluster (horizontal sharding by course_id hash) with no application code changes (redis-py supports Cluster mode).

#### Kafka — Event Throughput Scaling
**Strategy: Partition-based parallelism**

- Each Kafka topic currently has 1 partition. Under load, add partitions per topic.
- Add more analytics-service consumer instances (same `group_id`) — Kafka distributes partitions across instances automatically.
- Kafka itself is horizontally scalable by adding brokers.

#### Temporal Workers — Workflow Throughput Scaling
**Strategy: Add more worker replicas**

- Temporal workers are stateless — they pull tasks from the Temporal server task queue.
- Under high enrollment load: run N `enrollment-orchestrator` replicas; Temporal distributes workflow executions across available workers automatically.

### Bottlenecks and Mitigations

| Bottleneck | Current Mitigation | At-Scale Mitigation |
|---|---|---|
| Course reads under spikes | Redis write-through cache | Redis Cluster + CDN for static content |
| Enrollment DB write contention | UNIQUE index (one write per user-course pair) | Shard `enrollments` table by `user_id` range |
| Analytics consumer lag | Single consumer processes one event at a time | Add consumer instances + increase Kafka partitions |
| Temporal worker saturation | Single worker per orchestrator | Multiple worker replicas on same task queue |
| PostgreSQL connection limits | asyncpg connection pool (5–20 per service) | PgBouncer pooler in front of each DB |

### Week 3–4 Planned Additions

| Week | Addition | Scaling Consideration |
|---|---|---|
| Week 3 | GenAI service (RAG Q&A, streaming) | LLM calls are I/O-bound — async streaming via SSE handles concurrent users without blocking |
| Week 3 | Vector DB | Dedicated vector index (e.g., pgvector or Qdrant) isolated from relational DB |
| Week 4 | OpenTelemetry + Prometheus + Grafana | Observability stack adds minimal overhead; trace sampling rate configurable |
| Week 4 | Jaeger tracing | Distributed trace correlation across all 4 services + 2 orchestrators |
