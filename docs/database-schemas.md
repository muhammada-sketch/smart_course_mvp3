# SmartCourse — Database Schemas

> Week 1 Deliverable | Last updated: 2026-02
> Source of truth: SQLAlchemy models in each service's `app/models/` directory

Each service owns its own isolated PostgreSQL database. There are **no cross-service foreign keys** — references to entities in other services are stored as plain integers.

---

## 1. user-service — `smartcourse_users`

### ER Diagram

```mermaid
erDiagram
    users {
        INTEGER id PK "Auto-increment primary key"
        VARCHAR email "UNIQUE, indexed, case-insensitive"
        VARCHAR hashed_password "Bcrypt hash, never exposed"
        VARCHAR name "Display name, nullable"
        ENUM role "STUDENT | INSTRUCTOR | ADMIN, default STUDENT"
        TIMESTAMPTZ created_at "Server default now()"
        TIMESTAMPTZ updated_at "Auto on update"
    }
```

### Table: `users`

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `INTEGER` | PK, auto-increment, indexed | Unique user identifier |
| `email` | `VARCHAR` | NOT NULL, UNIQUE, indexed | Login identifier, stored lowercase |
| `hashed_password` | `VARCHAR` | NOT NULL | bcrypt hash via passlib |
| `name` | `VARCHAR` | nullable | Display name shown in UI |
| `role` | `ENUM(userrole)` | NOT NULL, indexed, default `STUDENT` | Values: `STUDENT`, `INSTRUCTOR`, `ADMIN` |
| `created_at` | `TIMESTAMPTZ` | NOT NULL, server_default=`now()` | Registration timestamp |
| `updated_at` | `TIMESTAMPTZ` | nullable, auto on update | Last modification time |

### Indexes
| Index | Column(s) | Type |
|---|---|---|
| `users_pkey` | `id` | PRIMARY KEY |
| `ix_users_email` | `email` | UNIQUE |
| `ix_users_id` | `id` | INDEX |
| `ix_users_role` | `role` | INDEX |

### Enum Types
```sql
CREATE TYPE userrole AS ENUM ('STUDENT', 'INSTRUCTOR', 'ADMIN');
```

---

## 2. course-service — `smartcourse_courses`

### ER Diagram

```mermaid
erDiagram
    courses {
        INTEGER id PK
        VARCHAR title "NOT NULL, indexed"
        TEXT description "nullable"
        INTEGER instructor_id "Logical ref to user-service"
        ARRAY tags "String array, default empty"
        ENUM difficulty "beginner | intermediate | advanced"
        VARCHAR category "nullable, indexed"
        ENUM status "DRAFT | PUBLISHING | READY"
        INTEGER enrollment_limit "nullable = unlimited"
        JSON prerequisite_course_ids "List of course IDs"
        VARCHAR workflow_id "Temporal workflow ID, nullable"
        TIMESTAMPTZ created_at
        TIMESTAMPTZ updated_at
        TIMESTAMPTZ published_at
    }

    modules {
        INTEGER id PK
        INTEGER course_id FK "ondelete CASCADE"
        VARCHAR title "NOT NULL"
        INTEGER order "sort order, default 0"
        TIMESTAMPTZ created_at
        TIMESTAMPTZ updated_at
    }

    lessons {
        INTEGER id PK
        INTEGER module_id FK "ondelete CASCADE"
        VARCHAR title "NOT NULL"
        TEXT content "Markdown content, nullable"
        INTEGER order "sort order, default 0"
        JSON asset_metadata "File refs (mocked)"
        TIMESTAMPTZ created_at
        TIMESTAMPTZ updated_at
    }

    courses ||--o{ modules : "has"
    modules ||--o{ lessons : "has"
```

### Table: `courses`

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `INTEGER` | PK, auto-increment, indexed | Unique course identifier |
| `title` | `VARCHAR(255)` | NOT NULL, indexed | Course name (3–255 chars) |
| `description` | `TEXT` | nullable | Full course description |
| `instructor_id` | `INTEGER` | NOT NULL, indexed | User ID from user-service (no DB FK) |
| `tags` | `ARRAY(VARCHAR)` | default `[]` | Search/filter tags e.g. `['python']` |
| `difficulty` | `ENUM(coursedifficulty)` | NOT NULL, default `beginner` | `beginner`, `intermediate`, `advanced` |
| `category` | `VARCHAR(100)` | nullable, indexed | e.g. `Programming`, `Design` |
| `status` | `ENUM(coursestatus)` | NOT NULL, indexed, default `DRAFT` | `DRAFT`, `PUBLISHING`, `READY` |
| `enrollment_limit` | `INTEGER` | nullable | Max students. `NULL` = unlimited |
| `prerequisite_course_ids` | `JSON` | default `[]` | List of course IDs that must be completed first |
| `workflow_id` | `VARCHAR(100)` | nullable | Temporal workflow ID for publishing |
| `created_at` | `TIMESTAMPTZ` | NOT NULL, server_default=`now()` | Creation timestamp |
| `updated_at` | `TIMESTAMPTZ` | nullable, auto on update | Last modification time |
| `published_at` | `TIMESTAMPTZ` | nullable | Set when status becomes READY |

### Table: `modules`

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `INTEGER` | PK, auto-increment, indexed | Unique module identifier |
| `course_id` | `INTEGER` | NOT NULL, FK → `courses.id` CASCADE, indexed | Parent course |
| `title` | `VARCHAR(255)` | NOT NULL | Module name (3–255 chars) |
| `order` | `INTEGER` | NOT NULL, default `0` | Display order within course |
| `created_at` | `TIMESTAMPTZ` | NOT NULL, server_default=`now()` | Creation timestamp |
| `updated_at` | `TIMESTAMPTZ` | nullable, auto on update | Last modification time |

### Table: `lessons`

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `INTEGER` | PK, auto-increment, indexed | Unique lesson identifier |
| `module_id` | `INTEGER` | NOT NULL, FK → `modules.id` CASCADE, indexed | Parent module |
| `title` | `VARCHAR(255)` | NOT NULL | Lesson name (3–255 chars) |
| `content` | `TEXT` | nullable | Lesson body in Markdown |
| `order` | `INTEGER` | NOT NULL, default `0` | Display order within module |
| `asset_metadata` | `JSON` | default `{}` | File attachment metadata (mocked) e.g. `{"pdf_url": "...", "video_url": "..."}` |
| `created_at` | `TIMESTAMPTZ` | NOT NULL, server_default=`now()` | Creation timestamp |
| `updated_at` | `TIMESTAMPTZ` | nullable, auto on update | Last modification time |

### Indexes
| Index | Table | Column(s) | Type |
|---|---|---|---|
| `courses_pkey` | courses | `id` | PK |
| `ix_courses_id` | courses | `id` | INDEX |
| `ix_courses_title` | courses | `title` | INDEX |
| `ix_courses_instructor_id` | courses | `instructor_id` | INDEX |
| `ix_courses_category` | courses | `category` | INDEX |
| `ix_courses_status` | courses | `status` | INDEX |
| `modules_pkey` | modules | `id` | PK |
| `ix_modules_id` | modules | `id` | INDEX |
| `ix_modules_course_id` | modules | `course_id` | INDEX |
| `lessons_pkey` | lessons | `id` | PK |
| `ix_lessons_id` | lessons | `id` | INDEX |
| `ix_lessons_module_id` | lessons | `module_id` | INDEX |

### Enum Types
```sql
CREATE TYPE coursestatus    AS ENUM ('DRAFT', 'PUBLISHING', 'READY');
CREATE TYPE coursedifficulty AS ENUM ('beginner', 'intermediate', 'advanced');
```

### Relationships
```
courses (1) ──────── (N) modules    [CASCADE DELETE]
modules (1) ──────── (N) lessons    [CASCADE DELETE]
```
Deleting a course cascades to all its modules and lessons.

---

## 3. enrollment-service — `smartcourse_enrollment`

### ER Diagram

```mermaid
erDiagram
    enrollments {
        INTEGER id PK
        INTEGER user_id "Logical ref to user-service"
        INTEGER course_id "Logical ref to course-service"
        ENUM status "ENROLLED | IN_PROGRESS | COMPLETED"
        VARCHAR workflow_id "Temporal workflow ID, nullable"
        TIMESTAMPTZ enrolled_at
        TIMESTAMPTZ completed_at "nullable"
        TIMESTAMPTZ created_at
        TIMESTAMPTZ updated_at
    }

    progress {
        INTEGER id PK
        INTEGER enrollment_id FK "ondelete CASCADE"
        INTEGER lesson_id "Logical ref to course-service"
        BOOLEAN completed "default false"
        TIMESTAMPTZ completed_at "nullable"
        TIMESTAMPTZ created_at
        TIMESTAMPTZ updated_at
    }

    enrollments ||--o{ progress : "tracks"
```

### Table: `enrollments`

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `INTEGER` | PK, auto-increment, indexed | Unique enrollment identifier |
| `user_id` | `INTEGER` | NOT NULL, indexed | User ID from user-service (no DB FK) |
| `course_id` | `INTEGER` | NOT NULL, indexed | Course ID from course-service (no DB FK) |
| `status` | `ENUM(enrollmentstatus)` | NOT NULL, default `ENROLLED` | `ENROLLED`, `IN_PROGRESS`, `COMPLETED` |
| `workflow_id` | `VARCHAR(100)` | nullable | Temporal workflow ID for enrollment processing |
| `enrolled_at` | `TIMESTAMPTZ` | NOT NULL, server_default=`now()` | When student enrolled |
| `completed_at` | `TIMESTAMPTZ` | nullable | Set when status becomes COMPLETED |
| `created_at` | `TIMESTAMPTZ` | NOT NULL, server_default=`now()` | Record creation time |
| `updated_at` | `TIMESTAMPTZ` | nullable, auto on update | Last modification time |

### Table: `progress`

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `INTEGER` | PK, auto-increment, indexed | Unique progress record identifier |
| `enrollment_id` | `INTEGER` | NOT NULL, FK → `enrollments.id` CASCADE, indexed | Parent enrollment |
| `lesson_id` | `INTEGER` | NOT NULL, indexed | Lesson ID from course-service (no DB FK) |
| `completed` | `BOOLEAN` | NOT NULL, default `false` | Whether lesson is completed |
| `completed_at` | `TIMESTAMPTZ` | nullable | When the lesson was completed |
| `created_at` | `TIMESTAMPTZ` | NOT NULL, server_default=`now()` | Record creation time |
| `updated_at` | `TIMESTAMPTZ` | nullable, auto on update | Last modification time |

### Indexes
| Index | Table | Column(s) | Type |
|---|---|---|---|
| `enrollments_pkey` | enrollments | `id` | PK |
| `ix_enrollments_id` | enrollments | `id` | INDEX |
| `idx_user_enrollments` | enrollments | `user_id` | INDEX |
| `idx_course_enrollments` | enrollments | `course_id` | INDEX |
| `idx_user_course` | enrollments | `(user_id, course_id)` | UNIQUE INDEX |
| `progress_pkey` | progress | `id` | PK |
| `ix_progress_id` | progress | `id` | INDEX |
| `ix_progress_enrollment_id` | progress | `enrollment_id` | INDEX |
| `ix_progress_lesson_id` | progress | `lesson_id` | INDEX |
| *(unnamed)* | progress | `(enrollment_id, lesson_id)` | UNIQUE INDEX |

> **Key constraint:** `idx_user_course` (UNIQUE on `user_id, course_id`) enforces idempotent enrollment at the DB level — a student can only enroll in a course once.

### Enum Types
```sql
CREATE TYPE enrollmentstatus AS ENUM ('ENROLLED', 'IN_PROGRESS', 'COMPLETED');
```

### Relationships
```
enrollments (1) ──────── (N) progress    [CASCADE DELETE]
```
Deleting an enrollment removes all its progress records.

---

## 4. analytics-service — `smartcourse_analytics`

### ER Diagram

```mermaid
erDiagram
    user_stats {
        INTEGER id PK
        INTEGER total_students "default 0"
        INTEGER total_instructors "default 0"
        INTEGER total_admins "default 0"
        TIMESTAMPTZ last_updated
        TIMESTAMPTZ created_at
    }

    course_stats {
        INTEGER id PK
        INTEGER total_courses "default 0"
        INTEGER total_published_courses "default 0"
        INTEGER total_draft_courses "default 0"
        TIMESTAMPTZ last_updated
        TIMESTAMPTZ created_at
    }

    enrollment_stats {
        INTEGER id PK
        DATE date "UNIQUE per calendar day"
        INTEGER new_enrollments "default 0"
        INTEGER total_enrollments "default 0"
        INTEGER active_enrollments "default 0"
        INTEGER completed_enrollments "default 0"
        TIMESTAMPTZ created_at
        TIMESTAMPTZ updated_at
    }

    completion_stats {
        INTEGER id PK
        INTEGER total_enrollments "default 0"
        INTEGER completed_enrollments "default 0"
        INTEGER in_progress_enrollments "default 0"
        FLOAT completion_rate "default 0.0"
        FLOAT average_completion_time_days "nullable"
        TIMESTAMPTZ last_updated
        TIMESTAMPTZ created_at
    }

    course_popularity {
        INTEGER id PK
        INTEGER course_id "UNIQUE per course"
        VARCHAR course_title "nullable"
        INTEGER enrollment_count "default 0"
        INTEGER completion_count "default 0"
        FLOAT completion_rate "default 0.0"
        FLOAT popularity_score "default 0.0, indexed"
        TIMESTAMPTZ last_updated
        TIMESTAMPTZ created_at
    }

    ai_usage_stats {
        INTEGER id PK
        DATE date "UNIQUE per day"
        INTEGER total_interactions "default 0"
        INTEGER unique_users "default 0"
        INTEGER total_questions "default 0"
        INTEGER total_summaries "default 0"
        INTEGER total_quizzes "default 0"
        JSONB extra_metadata "nullable"
        TIMESTAMPTZ created_at
        TIMESTAMPTZ updated_at
    }
```

### Table: `user_stats` *(singleton row)*

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `INTEGER` | PK | Singleton — always 1 row |
| `total_students` | `INTEGER` | default `0` | Running count of registered students |
| `total_instructors` | `INTEGER` | default `0` | Running count of registered instructors |
| `total_admins` | `INTEGER` | default `0` | Running count of registered admins |
| `last_updated` | `TIMESTAMPTZ` | auto on update | Last event processed time |
| `created_at` | `TIMESTAMPTZ` | server_default=`now()` | Record creation |

*Populated by:* `user.registered` Kafka events

### Table: `course_stats` *(singleton row)*

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `INTEGER` | PK | Singleton — always 1 row |
| `total_courses` | `INTEGER` | default `0` | All courses (published + draft) |
| `total_published_courses` | `INTEGER` | default `0` | Courses in READY status |
| `total_draft_courses` | `INTEGER` | default `0` | Courses in DRAFT status |
| `last_updated` | `TIMESTAMPTZ` | auto on update | Last event processed time |
| `created_at` | `TIMESTAMPTZ` | server_default=`now()` | Record creation |

*Populated by:* `course.published` Kafka events

### Table: `enrollment_stats` *(one row per day)*

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `INTEGER` | PK | Auto-increment |
| `date` | `DATE` | UNIQUE, indexed | Calendar date (one row per day) |
| `new_enrollments` | `INTEGER` | default `0` | New enrollments on this day |
| `total_enrollments` | `INTEGER` | default `0` | Cumulative total at end of day |
| `active_enrollments` | `INTEGER` | default `0` | Currently in-progress enrollments |
| `completed_enrollments` | `INTEGER` | default `0` | Completions on this day |
| `created_at` | `TIMESTAMPTZ` | server_default=`now()` | Record creation |
| `updated_at` | `TIMESTAMPTZ` | auto on update | Last update |

*Populated by:* `enrollment.created` and `progress.updated` Kafka events

### Table: `completion_stats` *(singleton row)*

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `INTEGER` | PK | Singleton |
| `total_enrollments` | `INTEGER` | default `0` | Lifetime total enrollments |
| `completed_enrollments` | `INTEGER` | default `0` | Lifetime completions |
| `in_progress_enrollments` | `INTEGER` | default `0` | Currently in-progress |
| `completion_rate` | `FLOAT` | default `0.0` | `completed / total * 100` |
| `average_completion_time_days` | `FLOAT` | nullable | Average days to complete |
| `last_updated` | `TIMESTAMPTZ` | auto on update | Last event processed time |
| `created_at` | `TIMESTAMPTZ` | server_default=`now()` | Record creation |

### Table: `course_popularity` *(one row per course)*

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `INTEGER` | PK | Auto-increment |
| `course_id` | `INTEGER` | UNIQUE, indexed | Course ID from course-service |
| `course_title` | `VARCHAR` | nullable | Denormalized title for display |
| `enrollment_count` | `INTEGER` | default `0` | Total enrollments for this course |
| `completion_count` | `INTEGER` | default `0` | Total completions for this course |
| `completion_rate` | `FLOAT` | default `0.0` | `completion / enrollment * 100` |
| `popularity_score` | `FLOAT` | default `0.0`, indexed | Weighted score for ranking |
| `last_updated` | `TIMESTAMPTZ` | auto on update | Last update |
| `created_at` | `TIMESTAMPTZ` | server_default=`now()` | Record creation |

*Populated by:* `enrollment.created` and `progress.updated` events

### Table: `ai_usage_stats` *(one row per day)*

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `INTEGER` | PK | Auto-increment |
| `date` | `DATE` | UNIQUE, indexed | Calendar date |
| `total_interactions` | `INTEGER` | default `0` | All AI interactions |
| `unique_users` | `INTEGER` | default `0` | Distinct users interacting with AI |
| `total_questions` | `INTEGER` | default `0` | Student Q&A interactions |
| `total_summaries` | `INTEGER` | default `0` | Instructor summary generation requests |
| `total_quizzes` | `INTEGER` | default `0` | Quiz generation requests |
| `extra_metadata` | `JSONB` | nullable | Extensible metadata for future AI metrics |
| `created_at` | `TIMESTAMPTZ` | server_default=`now()` | Record creation |
| `updated_at` | `TIMESTAMPTZ` | auto on update | Last update |

*Populated by:* `ai.interaction` Kafka events (once GenAI service is live)

### Indexes
| Index | Table | Column(s) | Type |
|---|---|---|---|
| `idx_enrollment_stats_date` | enrollment_stats | `date` | UNIQUE |
| `idx_course_popularity_score` | course_popularity | `popularity_score` | INDEX |
| `idx_course_popularity_enrollments` | course_popularity | `enrollment_count` | INDEX |
| `idx_ai_usage_date` | ai_usage_stats | `date` | UNIQUE |

---

## Cross-Service Data References

Since services share no databases, cross-service references are **logical** (integer IDs only):

| Field | In Table | Logical Reference To |
|---|---|---|
| `instructor_id` | `courses` | `users.id` in user-service |
| `user_id` | `enrollments` | `users.id` in user-service |
| `course_id` | `enrollments` | `courses.id` in course-service |
| `lesson_id` | `progress` | `lessons.id` in course-service |
| `course_id` | `course_popularity` | `courses.id` in course-service |

> These are **not enforced by database foreign keys**. Consistency is maintained at the application layer through event-driven updates and pre-enrollment validation via HTTP.
