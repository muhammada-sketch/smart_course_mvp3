# SmartCourse — API Contracts

> Week 1 Deliverable | Last updated: 2026-02
> Base URLs: user-service :8000 | course-service :8001 | enrollment-service :8002 | analytics-service :8003
> All protected endpoints require: `Authorization: Bearer <jwt_token>`

---

## Auth Conventions

| Auth Level | Header Required | Roles Allowed |
|---|---|---|
| `public` | None | Anyone |
| `any authenticated` | `Authorization: Bearer <token>` | STUDENT, INSTRUCTOR, ADMIN |
| `instructor` | `Authorization: Bearer <token>` | INSTRUCTOR, ADMIN |
| `admin` | `Authorization: Bearer <token>` | ADMIN only |
| `student` | `Authorization: Bearer <token>` | STUDENT only |

**JWT payload structure:**
```json
{ "user_id": 1, "email": "user@example.com", "role": "student" }
```

---

## USER SERVICE (port 8000)

---

### POST /auth/register

**Auth:** Public
**Purpose:** Register a new user account

**Request Body:**
```json
{
  "email": "student@example.com",
  "name": "Jane Doe",
  "password": "securepass123",
  "role": "student"
}
```

| Field | Type | Required | Validation |
|---|---|---|---|
| `email` | string (EmailStr) | ✅ | Valid email format |
| `name` | string | ❌ | Optional display name |
| `password` | string | ✅ | Min 8 characters |
| `role` | string | ❌ | `student`, `instructor`, `admin`. Default: `student` |

**Response 201 Created:**
```json
{
  "id": 1,
  "email": "student@example.com",
  "name": "Jane Doe",
  "role": "student",
  "created_at": "2026-02-21T09:00:00Z",
  "updated_at": null
}
```

**Error Responses:**
| Status | Detail |
|---|---|
| 400 | `"Email already registered"` |
| 422 | Validation error (invalid email, password too short) |

---

### POST /auth/login

**Auth:** Public
**Purpose:** Authenticate and receive a JWT token

**Request Body:**
```json
{
  "email": "student@example.com",
  "password": "securepass123"
}
```

| Field | Type | Required |
|---|---|---|
| `email` | string (EmailStr) | ✅ |
| `password` | string | ✅ |

**Response 200 OK:**
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "bearer"
}
```

**Error Responses:**
| Status | Detail |
|---|---|
| 401 | `"Incorrect email or password"` |
| 422 | Validation error |

---

### GET /users/me

**Auth:** Any authenticated
**Purpose:** Get current user's profile

**Response 200 OK:**
```json
{
  "id": 1,
  "email": "student@example.com",
  "name": "Jane Doe",
  "role": "student",
  "created_at": "2026-02-21T09:00:00Z",
  "updated_at": null
}
```

**Error Responses:**
| Status | Detail |
|---|---|
| 401 | `"Invalid or expired token"` |

---

### PATCH /users/me

**Auth:** Any authenticated
**Purpose:** Update own display name

**Request Body:**
```json
{
  "name": "Jane Smith"
}
```

| Field | Type | Required |
|---|---|---|
| `name` | string | ❌ (optional) |

**Response 200 OK:** Updated UserOut (same schema as GET /users/me)

**Error Responses:**
| Status | Detail |
|---|---|
| 401 | `"Invalid or expired token"` |
| 422 | Validation error |

---

### PATCH /users/me/password

**Auth:** Any authenticated
**Purpose:** Change own password

**Request Body:**
```json
{
  "current_password": "securepass123",
  "new_password": "newpassword456"
}
```

| Field | Type | Required | Validation |
|---|---|---|---|
| `current_password` | string | ✅ | Must match stored password |
| `new_password` | string | ✅ | Min 8 chars, must differ from current |

**Response 204 No Content**

**Error Responses:**
| Status | Detail |
|---|---|
| 400 | `"Current password is incorrect"` |
| 400 | `"New password must differ from current password"` |
| 401 | `"Invalid or expired token"` |

---

### GET /users/{user_id}

**Auth:** Any authenticated
**Purpose:** Get user metadata by ID (used by other services or admin UI)

**Path Parameters:**
| Param | Type | Description |
|---|---|---|
| `user_id` | integer | Target user's ID |

**Response 200 OK:** UserOut schema

**Error Responses:**
| Status | Detail |
|---|---|
| 401 | `"Invalid or expired token"` |
| 404 | `"User not found"` |

---

### PATCH /users/{user_id}/role

**Auth:** Admin only
**Purpose:** Assign a new role to a user

**Path Parameters:**
| Param | Type | Description |
|---|---|---|
| `user_id` | integer | Target user's ID |

**Request Body:**
```json
{
  "role": "instructor"
}
```

| Field | Type | Required | Validation |
|---|---|---|---|
| `role` | string | ✅ | `student`, `instructor`, `admin` |

**Response 200 OK:** Updated UserOut

**Error Responses:**
| Status | Detail |
|---|---|
| 400 | `"Admin cannot change their own role"` |
| 401 | `"Invalid or expired token"` |
| 403 | `"Admin access required"` |
| 404 | `"User not found"` |

---

## COURSE SERVICE (port 8001)

---

### POST /courses/

**Auth:** Instructor
**Purpose:** Create a new course

**Request Body:**
```json
{
  "title": "Python for Beginners",
  "description": "A complete Python course from scratch",
  "tags": ["python", "programming"],
  "difficulty": "beginner",
  "category": "Programming",
  "enrollment_limit": 100,
  "prerequisite_course_ids": []
}
```

| Field | Type | Required | Validation |
|---|---|---|---|
| `title` | string | ✅ | 3–255 characters |
| `description` | string | ❌ | Free text |
| `tags` | array[string] | ❌ | Default: `[]` |
| `difficulty` | string | ❌ | `beginner`, `intermediate`, `advanced`. Default: `beginner` |
| `category` | string | ❌ | e.g. `Programming`, `Design` |
| `enrollment_limit` | integer | ❌ | ≥ 1. `null` = unlimited |
| `prerequisite_course_ids` | array[integer] | ❌ | Default: `[]` |

**Response 201 Created:**
```json
{
  "id": 1,
  "title": "Python for Beginners",
  "description": "A complete Python course from scratch",
  "tags": ["python", "programming"],
  "difficulty": "beginner",
  "category": "Programming",
  "enrollment_limit": 100,
  "prerequisite_course_ids": [],
  "instructor_id": 5,
  "status": "DRAFT",
  "workflow_id": null,
  "created_at": "2026-02-21T09:00:00Z",
  "updated_at": null,
  "published_at": null
}
```

**Error Responses:**
| Status | Detail |
|---|---|
| 401 | `"Invalid or expired token"` |
| 403 | `"Only instructors can perform this action"` |
| 422 | Validation error |

---

### GET /courses/

**Auth:** Any authenticated
**Purpose:** List courses with optional search and filtering

**Query Parameters:**
| Param | Type | Default | Description |
|---|---|---|---|
| `skip` | integer | `0` | Pagination offset |
| `limit` | integer | `100` | Max results |
| `my_courses` | boolean | `false` | If true, returns only the authenticated instructor's courses |
| `search` | string | `null` | Case-insensitive title substring search |

**Example:** `GET /courses/?search=python&limit=10`

**Response 200 OK:**
```json
[
  {
    "id": 1,
    "title": "Python for Beginners",
    "difficulty": "beginner",
    "category": "Programming",
    "status": "READY",
    ...
  }
]
```

---

### GET /courses/{course_id}

**Auth:** Any authenticated
**Purpose:** Get a single course by ID (Redis cache-first)

**Path Parameters:**
| Param | Type | Description |
|---|---|---|
| `course_id` | integer | Course ID |

**Response 200 OK:** CourseOut (same schema as POST response)

**Error Responses:**
| Status | Detail |
|---|---|
| 401 | `"Invalid or expired token"` |
| 404 | `"Course not found"` |

---

### PUT /courses/{course_id}

**Auth:** Instructor (must own course)
**Purpose:** Update course fields

**Request Body:** All fields optional (partial update)
```json
{
  "title": "Python Advanced",
  "description": "Updated description",
  "tags": ["python", "advanced"],
  "difficulty": "advanced",
  "category": "Programming",
  "enrollment_limit": 50
}
```

**Response 200 OK:** Updated CourseOut

**Error Responses:**
| Status | Detail |
|---|---|
| 401 | `"Invalid or expired token"` |
| 403 | `"You can only update your own courses"` |
| 404 | `"Course not found"` |

---

### DELETE /courses/{course_id}

**Auth:** Instructor (must own course)
**Purpose:** Delete a course and all its modules/lessons

**Response 204 No Content**

**Error Responses:**
| Status | Detail |
|---|---|
| 401 | `"Invalid or expired token"` |
| 403 | `"You can only delete your own courses"` |
| 404 | `"Course not found"` |

---

### POST /courses/{course_id}/publish

**Auth:** Instructor (must own course)
**Purpose:** Trigger course publishing workflow (DRAFT → PUBLISHING → READY)

**Response 200 OK:**
```json
{
  "message": "Course publishing initiated",
  "course_id": 1,
  "workflow_id": "course-publish-1-1708506000",
  "status": "PUBLISHING"
}
```

**Error Responses:**
| Status | Detail |
|---|---|
| 400 | `"Course is already being published"` |
| 400 | `"Course is already published"` |
| 401 | `"Invalid or expired token"` |
| 403 | `"You can only publish your own courses"` |
| 404 | `"Course not found"` |
| 500 | `"Failed to start publishing workflow: ..."` |

---

### POST /courses/{course_id}/modules/

**Auth:** Instructor
**Purpose:** Create a module within a course

**Request Body:**
```json
{
  "title": "Introduction to Python",
  "order": 1
}
```

| Field | Type | Required | Validation |
|---|---|---|---|
| `title` | string | ✅ | 3–255 characters |
| `order` | integer | ❌ | ≥ 0. Default: `0` |

**Response 201 Created:**
```json
{
  "id": 1,
  "course_id": 1,
  "title": "Introduction to Python",
  "order": 1,
  "created_at": "2026-02-21T09:00:00Z",
  "updated_at": null
}
```

**Error Responses:**
| Status | Detail |
|---|---|
| 403 | `"You can only add modules to your own courses"` |
| 404 | `"Course not found"` |

---

### GET /courses/{course_id}/modules/

**Auth:** Any authenticated
**Response 200 OK:** `List[ModuleOut]`

---

### GET /courses/{course_id}/modules/{module_id}

**Auth:** Any authenticated
**Response 200 OK:** `ModuleOut`

**Error Responses:**
| Status | Detail |
|---|---|
| 404 | `"Module not found"` |

---

### PUT /courses/{course_id}/modules/{module_id}

**Auth:** Instructor (must own course)
**Request Body:** `{ "title": "Updated Title", "order": 2 }` (all optional)
**Response 200 OK:** Updated `ModuleOut`

---

### DELETE /courses/{course_id}/modules/{module_id}

**Auth:** Instructor (must own course)
**Response 204 No Content**

---

### POST /courses/{course_id}/modules/{module_id}/lessons/

**Auth:** Instructor
**Purpose:** Create a lesson within a module

**Request Body:**
```json
{
  "title": "Variables and Data Types",
  "content": "## Variables\n\nA variable stores a value...",
  "order": 1,
  "asset_metadata": {
    "pdf_url": "https://cdn.example.com/lesson1.pdf",
    "video_url": "https://cdn.example.com/lesson1.mp4"
  }
}
```

| Field | Type | Required | Validation |
|---|---|---|---|
| `title` | string | ✅ | 3–255 characters |
| `content` | string | ❌ | Markdown text |
| `order` | integer | ❌ | ≥ 0. Default: `0` |
| `asset_metadata` | object | ❌ | Arbitrary key-value pairs for file metadata |

**Response 201 Created:**
```json
{
  "id": 1,
  "module_id": 1,
  "title": "Variables and Data Types",
  "content": "## Variables\n\nA variable stores a value...",
  "order": 1,
  "asset_metadata": { "pdf_url": "...", "video_url": "..." },
  "created_at": "2026-02-21T09:00:00Z",
  "updated_at": null
}
```

---

### GET /courses/{course_id}/modules/{module_id}/lessons/

**Auth:** Any authenticated
**Response 200 OK:** `List[LessonOut]`

---

### GET /courses/{course_id}/modules/{module_id}/lessons/{lesson_id}

**Auth:** Any authenticated
**Response 200 OK:** `LessonOut`

---

### PUT /courses/{course_id}/modules/{module_id}/lessons/{lesson_id}

**Auth:** Instructor (must own course)
**Request Body:** All fields optional
**Response 200 OK:** Updated `LessonOut`

---

### DELETE /courses/{course_id}/modules/{module_id}/lessons/{lesson_id}

**Auth:** Instructor (must own course)
**Response 204 No Content**

---

## ENROLLMENT SERVICE (port 8002)

---

### POST /enrollments/

**Auth:** Student
**Purpose:** Enroll in a course (idempotent — returns existing if already enrolled)

**Request Body:**
```json
{
  "course_id": 1
}
```

| Field | Type | Required | Validation |
|---|---|---|---|
| `course_id` | integer | ✅ | Must exist in course-service and be READY |

**Response 201 Created:**
```json
{
  "id": 1,
  "user_id": 3,
  "course_id": 1,
  "status": "ENROLLED",
  "workflow_id": null,
  "enrolled_at": "2026-02-21T09:05:00Z",
  "completed_at": null,
  "created_at": "2026-02-21T09:05:00Z",
  "updated_at": null
}
```

**Error Responses:**
| Status | Detail |
|---|---|
| 400 | `"Course is not available for enrollment (must be published)"` |
| 400 | `"Course enrollment limit of N has been reached"` |
| 400 | `"Prerequisite course {id} must be completed before enrolling"` |
| 401 | `"Invalid or expired token"` |
| 403 | `"Only instructors can perform this action"` *(if non-student attempts)* |
| 404 | `"Course {id} not found"` |
| 503 | `"Course service is unavailable. Please try again later."` |

---

### GET /enrollments/my

**Auth:** Student
**Purpose:** List all enrollments for the authenticated student

**Query Parameters:**
| Param | Type | Default | Description |
|---|---|---|---|
| `skip` | integer | `0` | Pagination offset |
| `limit` | integer | `100` | Max results |

**Response 200 OK:** `List[EnrollmentOut]`

---

### GET /enrollments/{enrollment_id}

**Auth:** Any authenticated (students: own only; instructor/admin: any)
**Purpose:** Get enrollment detail with progress breakdown and completion percentage

**Response 200 OK:**
```json
{
  "enrollment": {
    "id": 1,
    "user_id": 3,
    "course_id": 1,
    "status": "IN_PROGRESS",
    "enrolled_at": "2026-02-21T09:05:00Z",
    "completed_at": null
  },
  "progress": [
    { "lesson_id": 10, "completed": true, "completed_at": "2026-02-21T09:10:00Z" },
    { "lesson_id": 11, "completed": false, "completed_at": null }
  ],
  "total_lessons": 2,
  "completed_lessons": 1,
  "completion_percentage": 50.0
}
```

**Error Responses:**
| Status | Detail |
|---|---|
| 403 | `"You can only view your own enrollments"` |
| 404 | `"Enrollment not found"` |

---

### PATCH /enrollments/{enrollment_id}/progress/{lesson_id}

**Auth:** Student (must own enrollment)
**Purpose:** Mark a lesson as complete

**Path Parameters:**
| Param | Type | Description |
|---|---|---|
| `enrollment_id` | integer | Enrollment ID |
| `lesson_id` | integer | Lesson ID to mark complete |

**Request Body:**
```json
{
  "completed": true
}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `completed` | boolean | ✅ | Default: `true` |

**Response 200 OK:**
```json
{
  "id": 1,
  "enrollment_id": 1,
  "lesson_id": 10,
  "completed": true,
  "completed_at": "2026-02-21T09:10:00Z",
  "created_at": "2026-02-21T09:10:00Z",
  "updated_at": "2026-02-21T09:10:00Z"
}
```

**Side effects:** First completion transitions enrollment status from `ENROLLED` → `IN_PROGRESS`. Emits `progress.updated` Kafka event.

**Error Responses:**
| Status | Detail |
|---|---|
| 403 | `"You can only update your own progress"` |
| 404 | `"Enrollment not found"` |

---

### POST /enrollments/{enrollment_id}/complete

**Auth:** Student (must own enrollment)
**Purpose:** Mark an entire enrollment as completed

**Response 200 OK:**
```json
{
  "message": "Enrollment completed successfully",
  "enrollment_id": 1,
  "status": "COMPLETED",
  "completed_at": "2026-02-21T10:00:00Z"
}
```

**Error Responses:**
| Status | Detail |
|---|---|
| 400 | `"Enrollment is already completed"` |
| 403 | `"You can only complete your own enrollments"` |
| 404 | `"Enrollment not found"` |

---

## ANALYTICS SERVICE (port 8003)

> All analytics endpoints require **Admin** JWT token.

---

### GET /analytics/overview

**Auth:** Admin
**Purpose:** Full platform metrics overview

**Response 200 OK:**
```json
{
  "user_stats": {
    "total_students": 142,
    "total_instructors": 8,
    "total_admins": 2,
    "last_updated": "2026-02-21T09:28:40Z"
  },
  "course_stats": {
    "total_courses": 25,
    "total_published_courses": 18,
    "total_draft_courses": 7,
    "last_updated": "2026-02-21T08:00:00Z"
  },
  "completion_stats": {
    "total_enrollments": 530,
    "completed_enrollments": 87,
    "in_progress_enrollments": 443,
    "completion_rate": 16.4,
    "average_completion_time_days": null,
    "last_updated": "2026-02-21T09:00:00Z"
  },
  "popular_courses": [
    {
      "course_id": 1,
      "course_title": "Python for Beginners",
      "enrollment_count": 120,
      "completion_count": 45,
      "completion_rate": 37.5,
      "popularity_score": 142.5
    }
  ]
}
```

---

### GET /analytics/enrollments/trends

**Auth:** Admin
**Purpose:** Daily enrollment trend data

**Query Parameters:**
| Param | Type | Default | Description |
|---|---|---|---|
| `days` | integer | `30` | Number of past days to return |

**Response 200 OK:**
```json
[
  {
    "date": "2026-02-21",
    "new_enrollments": 12,
    "total_enrollments": 530,
    "active_enrollments": 443,
    "completed_enrollments": 3
  }
]
```

---

### GET /analytics/courses/popular

**Auth:** Admin
**Purpose:** Top N courses ranked by popularity score

**Query Parameters:**
| Param | Type | Default |
|---|---|---|
| `limit` | integer | `10` |

**Response 200 OK:** `List[CoursePopularityOut]`

---

### GET /analytics/completion-rate

**Auth:** Admin
**Response 200 OK:** `CompletionStatsOut`

---

### GET /analytics/users/stats

**Auth:** Admin
**Response 200 OK:** `UserStatsOut`

---

### GET /analytics/courses/stats

**Auth:** Admin
**Response 200 OK:** `CourseStatsOut`

---

## Common Error Response Format

All error responses follow FastAPI's default format:

```json
{
  "detail": "Human-readable error message"
}
```

For validation errors (422):
```json
{
  "detail": [
    {
      "loc": ["body", "email"],
      "msg": "value is not a valid email address",
      "type": "value_error.email"
    }
  ]
}
```
