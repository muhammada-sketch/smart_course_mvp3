# SmartCourse — System Architecture

> Week 1 Deliverable | Last updated: 2026-02

---

## 1. High-Level Architecture

SmartCourse follows a **microservices architecture** with event-driven communication and workflow orchestration. Every service owns its own database and communicates through well-defined contracts — either HTTP APIs or Kafka events. No service shares a database with another.

```mermaid
%%{init: {'theme': 'default', 'flowchart': {'curve': 'linear'}}}%%
graph TD
    classDef svc fill:#dbeafe,stroke:#3b82f6,color:#1e3a5f
    classDef db  fill:#fef9c3,stroke:#ca8a04,color:#713f12
    classDef bus fill:#dcfce7,stroke:#16a34a,color:#14532d
    classDef wf  fill:#ede9fe,stroke:#7c3aed,color:#4c1d95

    Client(["API Client  ·  Student / Instructor / Admin"])

    %% ── ① Application Services ───────────────────────────────────────────
    US["user-service :8000\nAuth & Identity"]:::svc
    CS["course-service :8001\nCourses & Modules"]:::svc
    ES["enrollment-service :8002\nEnrollment & Progress"]:::svc
    AS["analytics-service :8003\nMetrics  admin-only\nconsumes all 3 Kafka topics"]:::svc

    %% ── ② Service Databases ──────────────────────────────────────────────
    PGU[("postgres-users :5432")]:::db
    PGC[("PG-courses :5433\n+ Redis :6379")]:::db
    T[("Temporal :7233\nTask Queues")]:::wf
    PGE[("PG-enrollment :5434")]:::db
    KAFKA[["Kafka :9092\nuser.registered · course.published · enrollment.created"]]:::bus
    PGA[("PG-analytics :5435")]:::db

    %% ── ④ Temporal Orchestration ─────────────────────────────────────────
    CO["course-orchestrator\n7-step Publishing Saga"]:::wf
    EO["enrollment-orchestrator\n6-step Enrollment Saga"]:::wf

    %% ── HTTP: Client → services ──────────────────────────────────────────
    Client -->|"HTTP + JWT"| US & CS & ES & AS

    %% ── DB ownership  (undirected = bounded — no cross-service DB access) ─
    US --- PGU
    CS --- PGC
    CS & ES ==>|"start workflow"| T
    ES --- PGE
    T -->|"dispatch"| CO & EO

    %% ── Kafka: async event emission (dashed = async / fire-and-forget) ───
    US & CS & ES -.->|"emit"| KAFKA

    %% ── Analytics DB ownership ───────────────────────────────────────────
    AS --- PGA
```

> **Color key:** blue = services · yellow = databases · green = Kafka event bus · purple = Temporal orchestration
>
> `analytics-service` consumes all 3 Kafka events (`user.registered`, `course.published`, `enrollment.created`) for real-time metrics — see **Diagram 7** for the event flow detail. Orchestrators call back to services via `HTTP /internal` endpoints — see **Diagram 9** for the full Temporal workflow detail.

---

## 2. Layered Architecture (Per Service)

Every service follows the same 3-layer internal structure:

```mermaid
%%{init: {'theme': 'default'}}%%
graph LR
    subgraph HTTP["HTTP Layer"]
        Router["Router\nthin wrapper\nFastAPI endpoints"]
    end

    subgraph Business["Business Layer"]
        Service["Service\nbusiness logic\nValidation + rules"]
    end

    subgraph Data["Data Layer"]
        Repo["Repository\ndata access\nSQLAlchemy queries"]
        DB[("PostgreSQL")]
    end

    Router -->|"calls"| Service
    Service -->|"calls"| Repo
    Repo -->|"async SQL"| DB
```

**Rule:** Routers never touch the database. Repositories contain no business logic. Services hold the database session internally — callers only inject the service.

---

## 3. Technology Stack

```mermaid
%%{init: {'theme': 'default'}}%%
graph TB
    subgraph ClientLayer["Client Layer"]
        API["REST API Clients\nSwagger UI / Web App / Mobile"]
    end

    subgraph AppLayer["Application Layer"]
        FastAPI["FastAPI\nPython 3.11\nAsync ASGI"]
        Pydantic["Pydantic v2\nRequest/Response validation"]
        JWT["python-jose\nJWT HS256 auth"]
    end

    subgraph DataLayer["Data Layer"]
        SQLAlchemy["SQLAlchemy 2.0\nAsync ORM"]
        AsyncPG["asyncpg\nPostgreSQL driver"]
        AIORedis["redis-py async\nCache client"]
        AIOKafka["aiokafka\nKafka producer/consumer"]
    end

    subgraph InfraLayer["Infrastructure Layer"]
        PG["PostgreSQL 16\nx4 instances"]
        Redis["Redis 7\nWrite-through cache"]
        Kafka["Kafka 7.5\n+ Zookeeper"]
        Temporal["Temporal 1.24\nWorkflow engine"]
    end

    subgraph DevOps["DevOps Layer"]
        Docker["Docker\nContainer runtime"]
        Compose["Docker Compose\nLocal orchestration"]
    end

    ClientLayer --> AppLayer
    AppLayer --> DataLayer
    DataLayer --> InfraLayer
    InfraLayer --> DevOps
```

---

## 4. Authentication & Authorization Flow

JWT tokens are issued by user-service and validated **locally** by every other service using the shared secret. There are no runtime auth calls to user-service.

```mermaid
%%{init: {'theme': 'default'}}%%
sequenceDiagram
    participant C as Client
    participant US as user-service
    participant CS as course-service
    participant ES as enrollment-service

    C->>US: POST /auth/login
    US->>US: verify password (bcrypt)
    US-->>C: access_token JWT

    Note over C: Token payload: user_id, email, role

    C->>CS: GET /courses/ + Bearer token
    CS->>CS: verify_token() - local, no network call
    CS-->>C: course list

    C->>ES: POST /enrollments/ + Bearer token
    ES->>ES: verify_token() - local, no network call
    ES-->>C: enrollment created
```

---

## 5. Course Publishing Flow

When an instructor triggers `POST /courses/{id}/publish`, a Temporal saga orchestrates the multi-step process:

```mermaid
%%{init: {'theme': 'default'}}%%
sequenceDiagram
    participant I as Instructor
    participant CS as course-service
    participant T as Temporal
    participant CO as course-orchestrator
    participant K as Kafka
    participant R as Redis
    participant AS as analytics-service

    I->>CS: POST /courses/1/publish
    CS->>CS: validate ownership
    CS->>CS: set status = PUBLISHING
    CS->>T: start CoursePublishingWorkflow
    CS-->>I: status PUBLISHING + workflow_id

    T->>CO: dispatch workflow

    CO->>CS: GET /internal/courses/1/validate
    CS-->>CO: is_valid true, modules 3, lessons 12

    CO->>CS: PATCH /internal/courses/1/status PUBLISHING
    CS-->>CO: OK

    Note over CO: Steps 3-4: chunk content + embeddings (Week 3 placeholders)

    CO->>CS: POST /internal/courses/1/publish-event
    CS->>K: emit course.published
    K->>AS: consume course.published
    AS->>AS: course_stats.total_published++

    CO->>CS: POST /internal/courses/1/cache/refresh
    CS->>R: SET course:1 READY

    CO->>CS: PATCH /internal/courses/1/status READY
    CS-->>CO: OK

    Note over CS,R: Course is now READY and cached
```

**Compensation on failure:** If any step fails after step 2, the orchestrator rolls back in reverse — cache is invalidated, status is reset to DRAFT.

---

## 6. Enrollment Processing Flow

```mermaid
%%{init: {'theme': 'default'}}%%
sequenceDiagram
    participant S as Student
    participant ES as enrollment-service
    participant CS as course-service
    participant T as Temporal
    participant EO as enrollment-orchestrator
    participant K as Kafka
    participant AS as analytics-service

    S->>ES: POST /enrollments/ course_id=1
    ES->>ES: check for existing enrollment (idempotent)

    ES->>CS: GET /internal/courses/1/enrollment-info
    CS-->>ES: status READY, limit 100, prerequisites none

    ES->>ES: validate READY, capacity OK, prerequisites OK
    ES->>ES: create enrollment record status=ENROLLED
    ES->>T: start EnrollmentProcessingWorkflow
    ES-->>S: enrollment created status ENROLLED

    T->>EO: dispatch workflow

    EO->>ES: GET /internal/enrollments/5
    ES-->>EO: is_valid true

    Note over EO: Steps 2-3: prerequisites + capacity (placeholders in orchestrator)

    EO->>ES: POST /internal/enrollments/5/progress/initialize
    ES->>ES: create Progress record per lesson
    ES-->>EO: progress_count 12

    EO->>ES: POST /internal/enrollments/5/emit-event
    ES->>K: emit enrollment.created
    K->>AS: consume enrollment.created
    AS->>AS: enrollment_stats.new_enrollments++

    Note over EO: Step 6: Notification (Week 3 placeholder)
```

---

## 7. Event-Driven Analytics Flow

Analytics-service is a pure Kafka consumer. It never calls other services — all data arrives via events.

```mermaid
%%{init: {'theme': 'default'}}%%
graph LR
    subgraph Producers["Event Producers"]
        US["user-service\nemits: user.registered"]
        CS["course-service\nemits: course.published"]
        ES["enrollment-service\nemits: enrollment.created\nprogress.updated"]
    end

    subgraph Topics["Kafka Topics"]
        T1["user.registered"]
        T2["course.published"]
        T3["enrollment.created"]
        T4["progress.updated"]
        T5["ai.interaction - Week 3"]
    end

    subgraph Consumer["analytics-service Consumer"]
        KC["Kafka Consumer\ngroup: analytics-service-group"]
        AGG["Aggregation Service"]
    end

    subgraph Metrics["postgres-analytics - Metric Tables"]
        US2["user_stats\nsingleton"]
        CS2["course_stats\nsingleton"]
        ES2["enrollment_stats\nper day"]
        CP["course_popularity\nper course"]
        AI["ai_usage_stats\nper day"]
    end

    US -->|"produce"| T1
    CS -->|"produce"| T2
    ES -->|"produce"| T3
    ES -->|"produce"| T4

    T1 --> KC
    T2 --> KC
    T3 --> KC
    T4 --> KC
    T5 --> KC

    KC --> AGG
    AGG --> US2
    AGG --> CS2
    AGG --> ES2
    AGG --> CP
    AGG --> AI
```

**Idempotency:** Each event carries a unique `event_id` (UUID). The consumer skips already-processed IDs. `auto_offset_reset='earliest'` enables full replay from topic start.

---

## 8. Caching Architecture (Redis)

course-service uses a **write-through + cache-aside** strategy:

```mermaid
%%{init: {'theme': 'default'}}%%
graph TD
    subgraph WriteThrough["Write-Through on create or update"]
        W1["POST /courses/ or PUT /courses/id"] --> W2["Write to PostgreSQL"]
        W2 --> W3["Write to Redis\ncourse-id TTL=3600s"]
    end

    subgraph CacheAside["Cache-Aside on read"]
        R1["GET /courses/id"] --> R2{"Redis\ncache hit?"}
        R2 -->|"HIT"| R3["Return from Redis\n~0.1ms"]
        R2 -->|"MISS"| R4["Read from PostgreSQL\n~10ms"]
        R4 --> R5["Populate Redis"]
        R5 --> R3
    end

    subgraph Invalidation["Cache Invalidation on delete"]
        I1["DELETE /courses/id\nor publishing rollback"] --> I2["DELETE course-id from Redis"]
    end

    subgraph EagerRefresh["Orchestrator Eager Refresh"]
        O1["Publishing saga Step 6"] --> O2["POST /internal/courses/id/cache/refresh"]
        O2 --> O3["Repopulate Redis\nwith READY status"]
    end
```

---

## 9. Temporal Workflow Architecture

Both Temporal workers are standalone Docker services with no database and no HTTP server:

```mermaid
%%{init: {'theme': 'default', 'flowchart': {'curve': 'linear'}}}%%
graph LR
    TH[("Temporal Server :7233\nWorkflow History\npostgres-temporal :5436")]

    subgraph CourseLane["Course Publishing Workflow  (course-orchestrator)"]
        direction TB
        CS["course-service :8001"]
        TQC["Task Queue  course-publishing"]
        CW["CoursePublishingWorkflow\n7 steps + compensation"]
        CA["Activities:\nvalidate · set-status · chunk\nembeddings · emit-event · refresh-cache · set-ready"]
    end

    subgraph EnrollLane["Enrollment Processing Workflow  (enrollment-orchestrator)"]
        direction TB
        ES["enrollment-service :8002"]
        TQE["Task Queue  enrollment-processing"]
        EW["EnrollmentProcessingWorkflow\n6 steps + compensation"]
        EA["Activities:\nvalidate · prerequisites · capacity\ninit-progress · emit-event · notify"]
    end

    %% Course workflow: service → queue → workflow → activities → HTTP back
    CS -->|"start workflow"| TQC
    TQC -->|"dispatch"| CW
    CW --> CA
    CA -->|"HTTP /internal\n(7 saga steps)"| CS

    %% Enrollment workflow: service → queue → workflow → activities → HTTP back
    ES -->|"start workflow"| TQE
    TQE -->|"dispatch"| EW
    EW --> EA
    EA -->|"HTTP /internal\n(6 saga steps)"| ES

    %% Temporal history enables crash recovery for both workers
    TH -.->|"replay on crash"| CW
    TH -.->|"replay on crash"| EW
```

**Retry policy:**
- course-orchestrator: 3 attempts, 2x exponential backoff, 30s timeout per activity
- enrollment-orchestrator: 5 attempts, 2x exponential backoff, 30s timeout (60s for progress init)

---

## 10. Network Topology (Docker)

All services run within the `smartcourse-network` Docker bridge network. Internal endpoints are only reachable within this network.

```mermaid
%%{init: {'theme': 'default'}}%%
graph TB
    HOST["localhost - Host Machine"]

    subgraph Network["smartcourse-network - Docker bridge"]
        subgraph PublicServices["Services with exposed ports"]
            US["user-service\n:8000"]
            CS["course-service\n:8001"]
            ES["enrollment-service\n:8002"]
            AS["analytics-service\n:8003"]
            TUI["temporal-ui\n:8088"]
        end

        subgraph InternalOnly["Internal-only - no exposed port"]
            CO["course-orchestrator"]
            EO["enrollment-orchestrator"]
            ZK["zookeeper :2181"]
        end

        subgraph InfraExposed["Infrastructure - debug ports exposed"]
            K["kafka :9092"]
            T["temporal :7233"]
            R["redis :6379"]
            PGU["postgres-users :5432"]
            PGC["postgres-courses :5433"]
            PGE["postgres-enrollment :5434"]
            PGA["postgres-analytics :5435"]
            PGT["postgres-temporal :5436"]
        end
    end

    HOST -->|":8000 to :8003, :8088"| PublicServices
    HOST -->|":9092, :7233, :6379, :5432 to :5436"| InfraExposed
```

**Security note:** In production, infrastructure ports (PostgreSQL, Redis, Kafka) would not be exposed to the host.

---

## 11. Data Isolation Model

```mermaid
%%{init: {'theme': 'default'}}%%
graph LR
    subgraph UB["user-service boundary"]
        PGU[("postgres-users\nsmartcourse_users")]
    end

    subgraph CB["course-service boundary"]
        PGC[("postgres-courses\nsmartcourse_courses")]
        RD[("Redis\ncourse-id cache")]
    end

    subgraph EB["enrollment-service boundary"]
        PGE[("postgres-enrollment\nsmartcourse_enrollment")]
    end

    subgraph AB["analytics-service boundary"]
        PGA[("postgres-analytics\nsmartcourse_analytics")]
    end

    US["user-service"] --> PGU
    CS["course-service"] --> PGC
    CS --> RD
    ES["enrollment-service"] --> PGE
    AS["analytics-service"] --> PGA

    US -. "no direct access" .-> PGC
    US -. "no direct access" .-> PGE
    CS -. "no direct access" .-> PGE
    ES -. "no direct access" .-> PGC
```

Cross-service data access uses only:
- **HTTP APIs** — sync, request-time
- **Kafka events** — async, event-time

Never direct database connections across service boundaries.
