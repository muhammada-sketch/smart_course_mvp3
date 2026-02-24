# SmartCourse — Service Boundary Diagram

> Week 1 Deliverable | Last updated: 2026-02

---

## Overview

SmartCourse is composed of 4 core microservices plus 2 standalone Temporal orchestrators.
Each service has a hard boundary: it owns its own database, cache namespace, and Kafka topics.
No service reads another service's database directly.

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         SmartCourse Platform                                 │
│                                                                               │
│  ┌──────────────────┐   ┌──────────────────┐   ┌──────────────────┐         │
│  │   user-service   │   │  course-service  │   │enrollment-service│         │
│  │   :8000          │   │   :8001          │   │   :8002          │         │
│  └────────┬─────────┘   └────────┬─────────┘   └────────┬─────────┘         │
│           │                      │                       │                   │
│  ┌──────────────────┐   ┌──────────────────────────────────────────┐        │
│  │analytics-service │   │             Infrastructure               │        │
│  │   :8003          │   │  Kafka · Redis · Temporal · PostgreSQL   │        │
│  └──────────────────┘   └──────────────────────────────────────────┘        │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 1. user-service (port 8000)

### OWNS
| Resource | Details |
|---|---|
| **Database** | `postgres-users:5432 / smartcourse_users` |
| **Table** | `users` (id, email, hashed_password, name, role, timestamps) |
| **Kafka topic (produce)** | `user.registered` |
| **JWT issuance** | Creates and signs all JWT tokens |

### EXPOSES

**Public endpoints (no auth):**
| Method | Path | Purpose |
|---|---|---|
| POST | `/auth/register` | Register new user |
| POST | `/auth/login` | Login, get JWT token |

**Protected endpoints (any authenticated user):**
| Method | Path | Purpose |
|---|---|---|
| GET | `/users/me` | Get own profile |
| PATCH | `/users/me` | Update own display name |
| PATCH | `/users/me/password` | Change own password |
| GET | `/users/{user_id}` | Get user metadata by ID |

**Admin-only endpoints:**
| Method | Path | Purpose |
|---|---|---|
| PATCH | `/users/{user_id}/role` | Assign role to user |

**No internal endpoints** — other services validate JWT locally using the shared secret.

### DOES NOT OWN
- Course data (owned by course-service)
- Enrollment records (owned by enrollment-service)
- Analytics (owned by analytics-service)
- Any cross-service session state

### CROSS-BOUNDARY RULES
- Other services validate JWTs **locally** using the shared `JWT_SECRET_KEY` — no auth calls to user-service at runtime
- Other services get user metadata by calling `GET /users/{id}` when needed
- `user-service` never calls any other service

---

## 2. course-service (port 8001)

### OWNS
| Resource | Details |
|---|---|
| **Database** | `postgres-courses:5433 / smartcourse_courses` |
| **Tables** | `courses`, `modules`, `lessons` |
| **Redis namespace** | `course:{id}` (TTL 3600s) |
| **Kafka topic (produce)** | `course.published` (via orchestrator) |
| **Publishing state** | DRAFT → PUBLISHING → READY lifecycle |

### EXPOSES

**Protected endpoints (any authenticated user — read):**
| Method | Path | Purpose |
|---|---|---|
| GET | `/courses/` | List/search courses |
| GET | `/courses/{id}` | Get course (cache-first) |
| GET | `/courses/{id}/modules/` | List modules |
| GET | `/courses/{id}/modules/{mid}` | Get module |
| GET | `/courses/{id}/modules/{mid}/lessons/` | List lessons |
| GET | `/courses/{id}/modules/{mid}/lessons/{lid}` | Get lesson |

**Instructor-only endpoints (write):**
| Method | Path | Purpose |
|---|---|---|
| POST | `/courses/` | Create course |
| PUT | `/courses/{id}` | Update course |
| DELETE | `/courses/{id}` | Delete course |
| POST | `/courses/{id}/publish` | Trigger publishing workflow |
| POST/PUT/DELETE | `/courses/{id}/modules/*` | Module CRUD |
| POST/PUT/DELETE | `/courses/{id}/modules/{mid}/lessons/*` | Lesson CRUD |

**Internal endpoints (no auth — Docker network only):**
| Method | Path | Called By |
|---|---|---|
| GET | `/internal/courses/{id}/validate` | course-orchestrator |
| PATCH | `/internal/courses/{id}/status` | course-orchestrator |
| POST | `/internal/courses/{id}/publish-event` | course-orchestrator |
| POST | `/internal/courses/{id}/cache/refresh` | course-orchestrator |
| DELETE | `/internal/courses/{id}/cache` | course-orchestrator (compensation) |
| GET | `/internal/courses/{id}/enrollment-info` | enrollment-service |

### DOES NOT OWN
- User identity (owned by user-service)
- Enrollment/progress records (owned by enrollment-service)
- Analytics aggregation (owned by analytics-service)
- Vector embeddings (future GenAI service)

### CROSS-BOUNDARY RULES
- `instructor_id` stored as a plain integer — no FK join to user-service DB
- enrollment-service calls `GET /internal/courses/{id}/enrollment-info` before enrolling
- course-orchestrator drives the full publishing saga via internal HTTP endpoints
- Redis cache is exclusively managed by course-service

---

## 3. enrollment-service (port 8002)

### OWNS
| Resource | Details |
|---|---|
| **Database** | `postgres-enrollment:5434 / smartcourse_enrollment` |
| **Tables** | `enrollments`, `progress` |
| **Kafka topics (produce)** | `enrollment.created`, `progress.updated` |
| **Enrollment lifecycle** | ENROLLED → IN_PROGRESS → COMPLETED |

### EXPOSES

**Student endpoints:**
| Method | Path | Purpose |
|---|---|---|
| POST | `/enrollments/` | Enroll in a course (idempotent) |
| GET | `/enrollments/my` | My enrollment list |
| GET | `/enrollments/{id}` | Enrollment detail + progress % |
| PATCH | `/enrollments/{id}/progress/{lesson_id}` | Mark lesson complete |
| POST | `/enrollments/{id}/complete` | Mark enrollment complete |

**Internal endpoints (no auth — Docker network only):**
| Method | Path | Called By |
|---|---|---|
| GET | `/internal/enrollments/{id}` | enrollment-orchestrator |
| POST | `/internal/enrollments/{id}/progress/initialize` | enrollment-orchestrator |
| POST | `/internal/enrollments/{id}/emit-event` | enrollment-orchestrator |
| PATCH | `/internal/enrollments/{id}/compensate` | enrollment-orchestrator (compensation) |
| DELETE | `/internal/enrollments/{id}/progress` | enrollment-orchestrator (compensation) |

### DOES NOT OWN
- Course content or metadata (owned by course-service)
- User profiles (owned by user-service)
- Analytics aggregations (owned by analytics-service)

### CROSS-BOUNDARY RULES
- Before enrolling, calls `GET /internal/courses/{id}/enrollment-info` → validates course exists, is READY, checks capacity and prerequisites
- `lesson_id` in progress table is a logical reference to course-service — no direct DB join
- `user_id` and `course_id` are plain integers — no cross-DB foreign keys
- enrollment-orchestrator drives progress initialization via internal HTTP endpoints

---

## 4. analytics-service (port 8003)

### OWNS
| Resource | Details |
|---|---|
| **Database** | `postgres-analytics:5435 / smartcourse_analytics` |
| **Tables** | `user_stats`, `course_stats`, `enrollment_stats`, `completion_stats`, `course_popularity`, `ai_usage_stats` |
| **Kafka topics (consume)** | `enrollment.created`, `progress.updated`, `course.published`, `ai.interaction`, `user.registered` |

### EXPOSES

**Admin-only endpoints:**
| Method | Path | Purpose |
|---|---|---|
| GET | `/analytics/overview` | Full platform overview |
| GET | `/analytics/users/stats` | User counts by role |
| GET | `/analytics/courses/stats` | Total/published course counts |
| GET | `/analytics/enrollments/trends` | Daily enrollment trends |
| GET | `/analytics/courses/popular` | Top courses by popularity |
| GET | `/analytics/completion-rate` | Overall completion rate |

### DOES NOT OWN
- Raw business data (enrollments, courses, users)
- Any Kafka topics that it produces (it is a pure consumer)
- User identity or authentication state

### CROSS-BOUNDARY RULES
- **Read-only consumer** — analytics-service never writes to other services
- All metrics are derived from Kafka events, never from direct DB reads
- analytics-service does not call any other service's HTTP API
- Duplicate events handled via in-memory `processed_events` set (keyed on `event_id`)

---

## 5. course-orchestrator (Temporal worker)

### OWNS
- No database
- No HTTP server
- Temporal task queue: `course-publishing`

### ROLE
Executes the `CoursePublishingWorkflow` saga. Coordinates multiple steps via HTTP calls to course-service's internal endpoints. Handles compensation (rollback) on failure.

### CALLS (HTTP only)
| Call | Endpoint |
|---|---|
| Validate content | `GET course-service /internal/courses/{id}/validate` |
| Set PUBLISHING status | `PATCH course-service /internal/courses/{id}/status` |
| Emit Kafka event | `POST course-service /internal/courses/{id}/publish-event` |
| Refresh cache | `POST course-service /internal/courses/{id}/cache/refresh` |
| Set READY status | `PATCH course-service /internal/courses/{id}/status` |
| Rollback status | `PATCH course-service /internal/courses/{id}/status` |
| Rollback cache | `DELETE course-service /internal/courses/{id}/cache` |

---

## 6. enrollment-orchestrator (Temporal worker)

### OWNS
- No database
- No HTTP server
- Temporal task queue: `enrollment-processing`

### ROLE
Executes the `EnrollmentProcessingWorkflow` saga. Initializes progress records, emits Kafka events, and handles compensation on failure.

### CALLS (HTTP only)
| Call | Endpoint |
|---|---|
| Validate enrollment | `GET enrollment-service /internal/enrollments/{id}` |
| Initialize progress | `POST enrollment-service /internal/enrollments/{id}/progress/initialize` |
| Emit Kafka event | `POST enrollment-service /internal/enrollments/{id}/emit-event` |
| Rollback progress | `DELETE enrollment-service /internal/enrollments/{id}/progress` |
| Rollback enrollment | `PATCH enrollment-service /internal/enrollments/{id}/compensate` |

---

## Cross-Service Communication Summary

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                     Communication Matrix                                     │
│                                                                               │
│  user-service    ──────────────────────────────►  (none)                    │
│                                                                               │
│  course-service  ── Kafka ──────────────────────►  analytics-service         │
│                  ── Temporal (via orchestrator)─►  course-orchestrator       │
│                                                                               │
│  enrollment-svc  ── HTTP ───────────────────────►  course-service (validate) │
│                  ── Kafka ──────────────────────►  analytics-service         │
│                  ── Temporal (via orchestrator)─►  enrollment-orchestrator   │
│                                                                               │
│  analytics-svc   ── Kafka (consume) ───────────◄  all services               │
│                  ──────────────────────────────►  (none, read-only)          │
│                                                                               │
│  course-orch     ── HTTP ───────────────────────►  course-service /internal  │
│  enroll-orch     ── HTTP ───────────────────────►  enrollment-service /int.  │
└─────────────────────────────────────────────────────────────────────────────┘
```

**Rules enforced:**
1. No service reads another service's database
2. Internal endpoints (`/internal/*`) are Docker-network only — no auth, no public exposure
3. JWT validation is local (shared secret) — no runtime calls to user-service for auth
4. Orchestrators are stateless — they drive state transitions via HTTP, never hold state
5. Analytics is a pure consumer — it never writes to or calls other services
