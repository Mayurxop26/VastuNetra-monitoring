# VastuNetra API

Base URL: `http://127.0.0.1:5000/api` (the React dev server proxies `/api` to this).
All request and response bodies are JSON.

## Conventions

### Authentication
Send the access token on every protected request:
```
Authorization: Bearer <access_token>
```
Access tokens last 15 minutes; refresh tokens last 7 days (configurable in `.env`).

### Error format
Every error has the same shape:
```json
{ "error": { "code": "VALIDATION_ERROR", "message": "Invalid input data.", "details": { "email": ["Not a valid email address."] } } }
```
`details` is only present for field-level errors.

| HTTP | code | When |
|---|---|---|
| 400 | `INVALID_JSON` | Body missing or not a JSON object |
| 400 | `SELF_MODIFICATION_NOT_ALLOWED` | Changing your own role/status, removing yourself from a project |
| 400 | `INVALID_TOKEN` | Bad refresh token passed to logout |
| 401 | `AUTH_REQUIRED` | No token |
| 401 | `INVALID_TOKEN` | Malformed / tampered token, or wrong token type |
| 401 | `TOKEN_EXPIRED` | Token expired → call `/auth/refresh` |
| 401 | `TOKEN_REVOKED` | Token was logged out |
| 401 | `ACCOUNT_UNAVAILABLE` | User deleted or deactivated after the token was issued |
| 401 | `INVALID_CREDENTIALS` | Wrong email or password |
| 403 | `ACCOUNT_INACTIVE` | Login to a deactivated account |
| 403 | `FORBIDDEN` | Role not allowed |
| 404 | `NOT_FOUND` | Resource missing, or a project you are not a member of |
| 405 | `METHOD_NOT_ALLOWED` | Wrong HTTP method |
| 409 | `EMAIL_EXISTS`, `AREA_EXISTS`, `ALREADY_MEMBER` | Duplicates |
| 422 | `VALIDATION_ERROR` | Invalid input (see `details`) |
| 500 | `INTERNAL_ERROR` | Unexpected server error |

### Pagination
List endpoints accept `?page=1&per_page=20` (max 100) and return:
```json
{ "items": [...], "page": 1, "per_page": 20, "total": 42, "pages": 3 }
```

### Roles
`admin`, `project_manager`, `site_engineer`, `worker`.

---

## Health

### `GET /health`
Public. `200 {"status": "ok", "database": "ok"}` or `503 {"status": "degraded", "database": "unavailable"}`.

---

## Module 1 – Authentication

### `POST /auth/register`
Public. **Always creates a `worker`** (any `role` field is ignored).
```json
{ "name": "Ravi Kumar", "email": "ravi@example.com", "phone": "+91 98765 43210", "password": "Secret123" }
```
- `name` 2–120 chars; `email` valid, unique (case-insensitive); `phone` optional; `password` 8–72 bytes with ≥1 letter and ≥1 number.

`201`
```json
{ "user": { "id": 1, "name": "Ravi Kumar", "email": "ravi@example.com", "phone": "+91 98765 43210",
            "role": "worker", "is_active": true, "created_at": "2026-12-13T10:00:00+00:00" },
  "message": "Registration successful. You can now log in." }
```
Errors: `409 EMAIL_EXISTS`, `422 VALIDATION_ERROR`.

### `POST /auth/login`
```json
{ "email": "ravi@example.com", "password": "Secret123" }
```
`200`
```json
{ "user": { ... }, "access_token": "...", "refresh_token": "...", "token_type": "Bearer" }
```
Errors: `401 INVALID_CREDENTIALS` (same for unknown email and wrong password), `403 ACCOUNT_INACTIVE`.

### `POST /auth/refresh`
Header: `Authorization: Bearer <refresh_token>`.
`200 {"access_token": "...", "token_type": "Bearer"}`.

### `POST /auth/logout`
Header: access token. Optional body `{"refresh_token": "..."}` to revoke the refresh token too.
`200 {"message": "Logged out."}`. The revoked tokens then return `401 TOKEN_REVOKED`.

### `GET /auth/me`
Any logged-in user. `200 {"user": {...}}`.

---

## Module 1 – User management (Admin only)

### `GET /users`
Query: `page`, `per_page`, `search` (name/email), `role`, `is_active` (`true`/`false`). Paginated list of users.

### `POST /users`
Create a user with any role.
```json
{ "name": "Priya", "email": "priya@example.com", "phone": null, "password": "Secret123", "role": "project_manager" }
```
`201 {"user": {...}}`. Errors: `409 EMAIL_EXISTS`, `422`.

### `GET /users/<id>`
`200 {"user": {...}}`, `404`.

### `PATCH /users/<id>/role`
`{"role": "site_engineer"}` → `200 {"user": {...}}`. Cannot change your own role (`400 SELF_MODIFICATION_NOT_ALLOWED`).

### `PATCH /users/<id>/status`
`{"is_active": false}` → `200 {"user": {...}}`. Deactivated users cannot log in and their existing tokens stop working. Cannot deactivate yourself.

---

## Module 2 – Projects

### Access rules
| Action | Admin | Project Manager | Site Engineer | Worker |
|---|---|---|---|---|
| Create project | ✅ | ✅ (auto-added as PM member) | ❌ 403 | ❌ 403 |
| View project | all | member projects | member projects | member projects |
| Edit/cancel project, manage areas, weights, members | ✅ | ✅ if PM member | ❌ 403 | ❌ 403 |
| Update stage status | ✅ | ✅ | ✅ (not to/from `verified`) | ❌ 403 |
| Set / remove `verified` | ✅ | ✅ | ❌ 403 | ❌ 403 |

Non-members always get `404 NOT_FOUND` (project existence is not revealed).
A member's *effective* role is the lower of their system role and their project role.

### Project object
```json
{
  "id": 1, "name": "Green Valley Villa", "client_name": "Sharma Family", "location": "Pune, Maharashtra",
  "start_date": "2026-01-10", "end_date": "2026-12-20", "budget": "4500000.00", "status": "active",
  "created_by": 3, "created_at": "...", "updated_at": "...",
  "area_count": 2, "member_count": 3,
  "stage_summary": { "not_started": 13, "in_progress": 1, "completed": 1, "verified": 1 },
  "progress_percent": 12.5,
  "progress_source": "manual_stage_status",
  "my_role": "project_manager",
  "permissions": { "can_view": true, "can_manage": true, "can_update_stages": true, "can_verify_stages": true },
  "areas": [ /* detail responses only: area objects */ ]
}
```
`progress_percent` is `null` when the project has no areas.

**Progress formula (manually reported – not AI):**
area % = Σ (stage weight × factor), factor: `not_started` 0, `in_progress` 0.5, `completed` 1, `verified` 1.
project % = average of its areas' %.

Statuses: `planning`, `active`, `on_hold`, `completed`, `cancelled`.

### `GET /projects/meta`
Any logged-in user. Option lists for forms:
```json
{ "project_statuses": [...], "area_types": [...], "stage_statuses": [...],
  "stages": [ { "stage": "excavation", "label": "Excavation", "default_weight": 5 }, ... ] }
```

### `GET /projects`
Query: `page`, `per_page`, `search` (name, client, location), `status`.
Cancelled projects are hidden unless `status=cancelled`. Admin sees all; others see their member projects.

### `POST /projects` (Admin, PM)
```json
{ "name": "Green Valley Villa", "client_name": "Sharma Family", "location": "Pune",
  "start_date": "2026-01-10", "end_date": "2026-12-20", "budget": "4500000", "status": "planning" }
```
`end_date` optional (must be ≥ `start_date`); `budget` ≥ 0; `status` defaults to `planning`.
`201 {"project": {...}}`.

### `GET /projects/<id>`
`200 {"project": {... with "areas"}}`.

### `PATCH /projects/<id>` (manager)
Any subset of the create fields. `200 {"project": {...}}`.

### `DELETE /projects/<id>` (manager)
Soft delete: sets `status` to `cancelled`. `200 {"project": {...}, "message": "..."}`.

---

## Module 2 – Site areas & stages

### Area object
```json
{ "id": 1, "project_id": 1, "name": "Ground Floor - Bedroom 1", "area_type": "room",
  "progress_percent": 25.0, "progress_source": "manual_stage_status", "created_at": "...",
  "stages": [
    { "id": 1, "stage": "excavation", "label": "Excavation", "position": 0, "status": "verified",
      "weight_percent": 5, "updated_by": 3, "updated_at": "..." }
  ] }
```
Area types: `room`, `bathroom`, `kitchen`, `staircase`, `exterior`, `common`, `other`.
Stages (in order): `excavation`, `foundation`, `rcc_structure`, `brickwork`, `plastering`, `flooring`, `painting`, `finishing`.
Default weights: 5, 10, 20, 15, 15, 12, 13, 10.

### `GET /projects/<id>/areas`
`200 {"items": [area, ...]}`.

### `POST /projects/<id>/areas` (manager)
```json
{ "name": "Ground Floor - Bedroom 1", "area_type": "room", "weights": null }
```
All 8 stages are created automatically (`not_started`). Optional `weights` object must contain all 8 stages as whole numbers 0–100 totalling exactly 100.
`201 {"area": {...}}`. `409 AREA_EXISTS` if the name already exists in the project (case-insensitive).

### `GET /areas/<id>`
`200 {"area": {...}}`.

### `PATCH /areas/<id>` (manager)
`{"name": "...", "area_type": "..."}` → `200 {"area": {...}}`.

### `DELETE /areas/<id>` (manager)
Deletes the area and its stages. `200 {"message": "Area deleted."}`.

### `GET /areas/<id>/stages`
`200 {"items": [stage, ...], "progress_percent": 25.0, "progress_source": "manual_stage_status"}`.

### `PATCH /areas/<id>/stages/<stage>` (Admin, PM, Site Engineer members)
`{"status": "in_progress"}` → `200 {"stage": {...}, "area_progress_percent": 7.5}`.
Only Admin/PM may set `verified` or change a stage that is already `verified` (`403`).
Unknown stage → `404`.

### `PUT /areas/<id>/stage-weights` (manager)
```json
{ "weights": { "excavation": 5, "foundation": 10, "rcc_structure": 20, "brickwork": 15,
               "plastering": 15, "flooring": 12, "painting": 13, "finishing": 10 } }
```
All 8 stages, whole numbers 0–100, total exactly 100 – otherwise `422`.
`200 {"area": {...}}`.

---

## Module 2 – Members

### Member object
```json
{ "user_id": 4, "project_id": 1, "project_role": "site_engineer", "assigned_at": "...",
  "user": { "id": 4, "name": "Anil", "email": "anil@example.com", "role": "site_engineer", "is_active": true } }
```

### `GET /projects/<id>/members`
Any member. `200 {"items": [member, ...]}`.

### `POST /projects/<id>/members` (manager)
`{"user_id": 4, "project_role": null}` – `project_role` defaults to the user's system role and may not be higher than it.
Rejected (`422`): admins (they already see everything), deactivated users, a role above the user's system role.
`409 ALREADY_MEMBER`, `404` unknown user. `201 {"member": {...}}`.

### `DELETE /projects/<id>/members/<user_id>` (manager)
`200 {"message": "Member removed."}`. You cannot remove yourself (`400`).

### `GET /projects/<id>/assignable-users?search=` (manager)
Active, non-admin users who are not yet members (max 20).
`200 {"items": [{"id", "name", "email", "role"}]}`.
