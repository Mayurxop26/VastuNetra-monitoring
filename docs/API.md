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
| 409 | `EMAIL_EXISTS`, `AREA_EXISTS`, `ALREADY_MEMBER`, `DUPLICATE_IMAGE`, `AREA_HAS_IMAGES`, `AREA_HAS_TRANSACTIONS`, `TRANSACTION_LOCKED`, `ALREADY_REVIEWED`, `VENDOR_EXISTS` | Duplicates / conflicts |
| 413 | `FILE_TOO_LARGE` | Upload over the size limit |
| 422 | `VALIDATION_ERROR` | Invalid input (see `details`) |
| 422 | `UNSUPPORTED_FILE_TYPE`, `INVALID_IMAGE`, `IMAGE_TOO_SMALL`, `IMAGE_TOO_LARGE`, `SAME_IMAGE`, `GPS_REQUIRED`, `PREVIOUS_NOT_ALLOWED`, `PROJECT_CANCELLED` | Image upload rejected (Module 3) |
| 500 | `INTERNAL_ERROR` | Unexpected server error |

### Pagination
List endpoints accept `?page=1&per_page=20` (max 100) and return:
```json
{ "items": [...], "page": 1, "per_page": 20, "total": 42, "pages": 3 }
```

### Roles
`admin`, `project_manager`, `site_engineer`, `worker`.

---

## Endpoint index

All 89 routes (prefix `/api`). Generated from the Flask URL map; details follow per module.

| Path | Methods | Module |
|---|---|---|
| `/analysis/jobs/<int:job_id>` | GET | 4 AI analysis |
| `/analysis/results/<int:result_id>` | GET | 4 AI analysis |
| `/analysis/results/<int:result_id>/aligned-previous` | GET | 4 AI analysis |
| `/analysis/results/<int:result_id>/heatmap` | GET | 4 AI analysis |
| `/analysis/results/<int:result_id>/segmentation` | GET | 4 AI analysis |
| `/areas/<int:area_id>` | DELETE | 2 Projects |
| `/areas/<int:area_id>` | GET | 2 Projects |
| `/areas/<int:area_id>` | PATCH | 2 Projects |
| `/areas/<int:area_id>/baseline` | GET | 3 Images |
| `/areas/<int:area_id>/comparisons` | GET | 3 Images |
| `/areas/<int:area_id>/images` | GET | 3 Images |
| `/areas/<int:area_id>/images` | POST | 3 Images |
| `/areas/<int:area_id>/stage-weights` | PUT | 2 Projects |
| `/areas/<int:area_id>/stages` | GET | 2 Projects |
| `/areas/<int:area_id>/stages/<stage>` | PATCH | 2 Projects |
| `/areas/<int:area_id>/stages/<stage>/plan` | PATCH | 6 Workflow |
| `/areas/<int:area_id>/timeline` | GET | 6 Workflow |
| `/assistant/ask` | POST | Assistant |
| `/assistant/status` | GET | Assistant |
| `/audit-log` | GET | 5 Authenticity |
| `/auth/login` | POST | 1 Auth |
| `/auth/logout` | POST | 1 Auth |
| `/auth/me` | GET | 1 Auth |
| `/auth/me/preferences` | PATCH | 1 Auth |
| `/auth/refresh` | POST | 1 Auth |
| `/auth/register` | POST | 1 Auth |
| `/authenticity/reports/<int:report_id>` | GET | 5 Authenticity |
| `/authenticity/reports/<int:report_id>/copy-move` | GET | 5 Authenticity |
| `/authenticity/reports/<int:report_id>/ela` | GET | 5 Authenticity |
| `/authenticity/reports/<int:report_id>/review` | POST | 5 Authenticity |
| `/authenticity/review-queue` | GET | 5 Authenticity |
| `/comparisons/<int:comparison_id>` | GET | 3 Images |
| `/comparisons/<int:comparison_id>/analysis` | GET | 4 AI analysis |
| `/comparisons/<int:comparison_id>/analysis` | POST | 4 AI analysis |
| `/dashboard` | GET | Dashboard |
| `/finance/approvals` | GET | 7 Finance |
| `/finance/my-payments` | GET | 7 Finance |
| `/finance/transactions` | GET | 7 Finance |
| `/finance/transactions/<int:txn_id>` | GET | 7 Finance |
| `/finance/transactions/<int:txn_id>` | PATCH | 7 Finance |
| `/finance/transactions/<int:txn_id>/approve` | POST | 7 Finance |
| `/finance/transactions/<int:txn_id>/receipt` | GET | 7 Finance |
| `/finance/transactions/<int:txn_id>/receipt` | POST | 7 Finance |
| `/finance/transactions/<int:txn_id>/reject` | POST | 7 Finance |
| `/finance/transactions/export` | GET | 8 Reports |
| `/health` | GET | Health |
| `/images/<int:image_id>` | GET | 3 Images |
| `/images/<int:image_id>/authenticity` | GET | 5 Authenticity |
| `/images/<int:image_id>/authenticity` | POST | 5 Authenticity |
| `/images/<int:image_id>/file` | GET | 3 Images |
| `/images/<int:image_id>/review` | POST | 6 Workflow |
| `/images/<int:image_id>/status` | PATCH | 3 Images |
| `/images/<int:image_id>/thumbnail` | GET | 3 Images |
| `/images/<int:image_id>/workflow` | GET | 6 Workflow |
| `/images/rules` | GET | 3 Images |
| `/me/submissions` | GET | 6 Workflow |
| `/notifications` | GET | 6 Workflow |
| `/notifications/<int:notification_id>/read` | POST | 6 Workflow |
| `/notifications/read-all` | POST | 6 Workflow |
| `/notifications/unread-count` | GET | 6 Workflow |
| `/projects` | GET | 2 Projects |
| `/projects` | POST | 2 Projects |
| `/projects/<int:project_id>` | DELETE | 2 Projects |
| `/projects/<int:project_id>` | GET | 2 Projects |
| `/projects/<int:project_id>` | PATCH | 2 Projects |
| `/projects/<int:project_id>/analytics` | GET | 8 Reports |
| `/projects/<int:project_id>/areas` | GET | 2 Projects |
| `/projects/<int:project_id>/areas` | POST | 2 Projects |
| `/projects/<int:project_id>/assignable-users` | GET | 2 Projects |
| `/projects/<int:project_id>/audit-log` | GET | 5 Authenticity |
| `/projects/<int:project_id>/budget` | GET | 7 Finance |
| `/projects/<int:project_id>/budget` | PUT | 7 Finance |
| `/projects/<int:project_id>/delays` | GET | 6 Workflow |
| `/projects/<int:project_id>/finance/options` | GET | 7 Finance |
| `/projects/<int:project_id>/finance/summary` | GET | 7 Finance |
| `/projects/<int:project_id>/members` | GET | 2 Projects |
| `/projects/<int:project_id>/members` | POST | 2 Projects |
| `/projects/<int:project_id>/members/<int:user_id>` | DELETE | 2 Projects |
| `/projects/<int:project_id>/progress` | GET | 6 Workflow |
| `/projects/<int:project_id>/reports/<kind>.pdf` | GET | 8 Reports |
| `/projects/<int:project_id>/transactions` | POST | 7 Finance |
| `/projects/meta` | GET | 2 Projects |
| `/reviews/inbox` | GET | 6 Workflow |
| `/users` | GET | 1 Users |
| `/users` | POST | 1 Users |
| `/users/<int:user_id>` | GET | 1 Users |
| `/users/<int:user_id>` | PATCH | 1 Users |
| `/users/<int:user_id>/role` | PATCH | 1 Users |
| `/users/<int:user_id>/status` | PATCH | 1 Users |
| `/vendors` | GET | 7 Finance |
| `/vendors` | POST | 7 Finance |
| `/vendors/<int:vendor_id>` | PATCH | 7 Finance |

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
- `name` 2–120 chars; `email` valid, unique (case-insensitive); `phone` optional, 7–15 digits with an optional leading `+` and spaces, dashes, dots or brackets (e.g. `(+91) 98765-43210`), max 20 characters (same rule for every phone field); `password` 8–72 bytes with ≥1 letter and ≥1 number.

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
Any logged-in user. `200 {"user": {...}}`. Every user object also has `theme`: `"system"` (follow the device),
`"light"` or `"dark"`; new accounts start on `"system"`.

### `PATCH /auth/me/preferences`
Any logged-in user, own account only. Body `{"theme": "system" | "light" | "dark"}`; other fields are ignored.
`200 {"user": {...}}`. Unknown or missing theme → `422 VALIDATION_ERROR` with `details.theme`. The website and the
mobile app both read this value, so a choice on one shows on the other after the next login or reload.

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

### `PATCH /users/<id>`
Edit a user's details. Send only the fields to change; `phone` `null` or `""` clears it. An Admin may also edit
their own details.
```json
{ "name": "Gaurav Pawar", "email": "gaurav@example.com", "phone": "+91 98765 43210" }
```
`200 {"user": {...}}`. Email is trimmed and lower-cased, and becomes the new login. Errors: `409 EMAIL_EXISTS`,
`422 VALIDATION_ERROR` (bad email/phone, or empty body), `404`. Audited as `user.updated` with the changed
field names only (no old or new values).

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
  "latitude": 18.5204, "longitude": 73.8567, "site_radius_m": 500,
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
Module 5: optional `latitude` (−90…90) and `longitude` (−180…180) – both or neither (`null` clears them) – and
`site_radius_m` (50…50000, default 500). Used only by the photo GPS check; entered by hand (no geocoding service).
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
Deletes the area and its stages. `200 {"message": "Area deleted."}`. `409 AREA_HAS_IMAGES` if it has photos (Module 3).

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

---

## Module 3 – Site images

### Access
| Action | Admin | PM member | Site Engineer member | Worker member | Non-member |
|---|---|---|---|---|---|
| Upload, view images/thumbnails/EXIF/history/comparisons | ✅ | ✅ | ✅ | ✅ | `404` |
| Approve / flag an image | ✅ | ✅ | `403` | `403` | `404` |

Image files are **only** served through the authenticated endpoints below (never as public static files).
Browsers must fetch them with the `Authorization` header (the React app loads them as blobs).

### Upload rules
| Check | Rule | Error |
|---|---|---|
| Extension | `.jpg .jpeg .png .webp` | `422 UNSUPPORTED_FILE_TYPE` |
| File size | ≤ `MAX_IMAGE_MB` (default 10 MB) per file | `413 FILE_TOO_LARGE` |
| Request size | ≤ 25 MB per request | `413 FILE_TOO_LARGE` |
| Real image | Fully decoded by Pillow; real format must be JPEG/PNG/WEBP **and match the extension**; empty/truncated/corrupt files rejected | `422 INVALID_IMAGE` |
| Pixel count | ≤ 50 megapixels | `422 IMAGE_TOO_LARGE` |
| Resolution | long side ≥ 640 px and short side ≥ 480 px (configurable) | `422 IMAGE_TOO_SMALL` |
| Location | EXIF must hold GPS latitude/longitude (0,0 counts as missing). On by default; `REQUIRE_PHOTO_GPS=false` in `.env` turns it off. `flask seed-demo` loads its public demo photos (no GPS) with the rule off for the seed only | `422 GPS_REQUIRED` |
| Duplicate | SHA-256 of the original bytes must be new **across the whole system** | `409 DUPLICATE_IMAGE` |
| Same file twice | previous ≠ current | `422 SAME_IMAGE` |
| Project | project must not be `cancelled` | `422 PROJECT_CANCELLED` |

Errors name the offending field in `details` (`current`, `previous`, `stage`).
For duplicates, `details.existing_image_id` / `existing_project_id` are included **only** if you can view that image.
Uploads are all-or-nothing: if either file fails, nothing is stored.

### `GET /images/rules`
Any logged-in user. `{"allowed_extensions": [...], "max_bytes": 10485760, "min_long_side": 640, "min_short_side": 480,
"gps_required": true, "previous_upload_allowed": false}`.

### `POST /areas/<area_id>/images`
`multipart/form-data` fields:
| Field | Required | Notes |
|---|---|---|
| `stage` | yes | stage shown in the current photo (one of the 8 stages) |
| `current` | yes | the current photo |
| `previous` | **refused** | `422 PREVIOUS_NOT_ALLOWED` – the previous photo always comes from the database (below). Only accepted when `ALLOW_UPLOADED_PREVIOUS=true` (off by default; `flask seed-demo` turns it on for its own photo pairs only) |
| `previous_stage` | no | only with an accepted `previous`; defaults to `stage` |

Pairing:
- only `current` (the normal case) → paired with the **latest `approved` image of the same area (any stage)**
  (`paired_with: "latest_approved"`); if none exists, no comparison is created and `comparison_reason` explains why.
  `GET /areas/<id>/baseline` shows that photo beforehand (the website and app show it as the "previous" image).
- `previous` sent while allowed → both images saved, `Comparison(previous → current)` (`paired_with: "uploaded_previous"`).

`201`
```json
{
  "images": [ /* image objects with full "exif", previous first */ ],
  "comparison": { /* comparison object */ } ,
  "comparison_reason": null,
  "paired_with": "latest_approved",
  "analysis_job": { /* Module 4: queued AI job when a comparison was created (and AI_AUTO_ANALYSE=true), else null */ },
  "authenticity_jobs": [ /* Module 5: one queued authenticity job per new image (if AI_AUTO_AUTHENTICITY=true) */ ],
  "warnings": ["current: no EXIF metadata (capture time, camera, GPS unknown)."]
}
```
Warnings never block the upload. A "previous" photo whose EXIF capture time is later than the "current" one
produces a warning ending in "Requires manual verification".

### Image object
```json
{
  "id": 12, "project_id": 1, "area_id": 3, "area_name": "Bedroom 1",
  "stage": "brickwork", "stage_label": "Brickwork",
  "uploaded_by": { "id": 5, "name": "Raju" },
  "original_filename": "IMG_2041.jpg", "mime_type": "image/jpeg", "size_bytes": 2345678,
  "width": 4000, "height": 3000, "sha256": "9f2c…",
  "captured_at": "2026-03-01T10:15:00",
  "uploaded_at": "2026-12-13T10:00:00+00:00",
  "status": "pending_analysis", "status_note": null, "reviewed_by": null, "reviewed_at": null,
  "has_exif": true, "camera": "Canon EOS 90D", "software": "Firmware 1.2",
  "gps": { "latitude": 18.52, "longitude": 73.86, "altitude_m": 560.0 },
  "file_url": "/api/images/12/file", "thumbnail_url": "/api/images/12/thumbnail",
  "authenticity": { "verdict": "suspicious", "verdict_label": "Suspicious", "review_status": "pending",
                    "report_id": 4, "state": "checked" },
  "exif": { /* detail responses only, see below */ }
}
```
- `captured_at` comes **only** from EXIF (`DateTimeOriginal` → `DateTimeDigitized` → `DateTime`), as local camera time without zone; `null` when absent – never guessed.
- Statuses: `pending_analysis` (new), `analysed` (set by the AI pipeline, Module 4), `flagged`, `approved`.

`exif` (stored for Module 5):
```json
{
  "has_exif": true, "captured_at": "2026-03-01T10:15:00", "captured_at_source": "exif", "offset_time": "+05:30",
  "camera_make": "Canon", "camera_model": "EOS 90D", "lens_model": null, "software": "Firmware 1.2",
  "orientation": 1, "gps": { "latitude": 18.52, "longitude": 73.86, "altitude_m": 560.0 },
  "has_icc_profile": false, "has_xmp": false, "format_info": { /* e.g. PNG text chunks */ },
  "image_width": 4000, "image_height": 3000, "format": "JPEG",
  "raw": { "base": { /* IFD0 tags */ }, "exif": { /* Exif IFD tags */ }, "gps": { /* GPS tags */ } }
}
```
Binary values over 256 bytes (e.g. MakerNote) are summarised as `"<N bytes omitted>"`.

### `GET /areas/<area_id>/images`
Query: `page`, `per_page`, `stage`, `status`. Paginated image objects (without `exif`), newest first.

### `GET /areas/<area_id>/baseline`
`{"image": {...} | null, "reason": null | "No approved baseline image for this area yet."}` – the image a single new photo would be paired with.

### `GET /images/<id>`
`{"image": {... with "exif"}, "permissions": {"can_review": true}}`.

### `GET /images/<id>/file` · `GET /images/<id>/thumbnail`
The original file (exact uploaded bytes, original MIME type) or the JPEG thumbnail (longest side 400 px, EXIF rotation applied).
`Cache-Control: private, max-age=3600`. `404 FILE_MISSING` if the file is gone from storage.

### `PATCH /images/<id>/status` (Site Engineer, PM, Admin – Module 6; was Admin / PM)
`{"status": "approved" | "flagged", "note": "optional, ≤500 chars"}` → `200 {"image": {...}}`.
`analysed` cannot be set by people (`422`).
Module 5: approving returns `409 AUTHENTICITY_REVIEW_PENDING` while the photo's latest authenticity report is
waiting for review. Every change is written to the audit log (`image.approved` / `image.flagged`).
Module 6: the normal path is `POST /images/<id>/review`; this endpoint stays for changing an earlier decision.
Flagging notifies the uploader.

### Comparison object
```json
{ "id": 4, "project_id": 1, "area_id": 3, "status": "pending_analysis", "created_by": 5, "created_at": "...",
  "previous_image": { /* image */ }, "current_image": { /* image */ } }
```
Statuses: `pending_analysis`, `analysed`, `failed` (set by Module 4/6).

### `GET /areas/<area_id>/comparisons`
`{"items": [comparison, ...]}`, newest first.

### `GET /comparisons/<id>`
`{"comparison": {...}}`.

### Change to Module 2
`DELETE /areas/<id>` now returns `409 AREA_HAS_IMAGES` when the area has photos.

---

## Module 4 – AI analysis

The AI pipeline (see `docs/AI_PIPELINE.md`) runs in a **separate worker process** (`flask ai-worker`).
The API only queues jobs and reads results, so no request ever waits for a model.

### Access
- Project members (any role) can read jobs, results and heatmaps. Non-members get `404`.
- Starting an analysis needs an effective project role of **Site Engineer or higher** (`403` for Workers).
- Uploads that create a comparison queue a job automatically (`analysis_job` in the upload response).

### Job object
```json
{"id": 3, "comparison_id": 1, "status": "queued", "attempts": 0, "error": null, "requested_by": 2,
 "created_at": "...", "started_at": null, "finished_at": null, "result_id": null,
 "kind": "progress", "image_id": null, "report_id": null}
```
`status`: `queued` → `running` → `completed` | `failed` (`error` holds the reason; a failed job has **no** result).

### Result object
```json
{
  "id": 7, "comparison_id": 1, "job_id": 3,
  "detected_stage": "plastering", "detected_stage_label": "Plastering",
  "previous_detected_stage": "brickwork", "previous_detected_stage_label": "Brickwork",
  "progress_estimate": 57.5, "progress_delta": 15.0,
  "confidence": 0.64, "confidence_threshold": 0.6,
  "needs_manual_review": false,
  "message": "Confidence above threshold.",
  "reasons": [],
  "confidence_components": {"classification": 0.71, "view_agreement": 1.0, "previous_classification": 0.66,
                            "alignment": 0.82, "image_quality": 0.93, "stage_consistency": 1.0},
  "progress_calculation": {
    "rule": "stages before detected stage = 1.0, detected stage = 0.5, later stages = 0; progress = Σ planned weight × factor",
    "current": {"detected_stage": "plastering", "total": 57.5, "formula": "5×1 + 10×1 + 20×1 + 15×1 + 15×0.5 = 57.5",
                "rows": [{"stage": "excavation", "label": "Excavation", "weight": 5, "inferred_status": "completed",
                          "factor": 1.0, "contribution": 5.0}]},
    "previous": {"...": "same shape"}, "progress_estimate": 57.5, "progress_delta": 15.0,
    "stages_advanced": 1, "regressed": false
  },
  "stage_probabilities": {"excavation": 0.01, "plastering": 0.52, "not_construction": 0.02},
  "change_summary": {"ssim_mean": 0.71, "changed_fraction": 0.18, "notes": ["wall: became lighter (L +12.3)."],
                     "alignment_success": true, "alignment_reason": null},
  "change_regions": [{"bbox": {"x": 120, "y": 40, "width": 300, "height": 210},
                      "bbox_relative": {"x": 0.12, "y": 0.05, "width": 0.29, "height": 0.27},
                      "area_fraction": 0.07, "mean_change": 0.41, "dominant_surface": "wall",
                      "surface_share": {"wall": 0.93, "other": 0.07}}],
  "heatmap_url": "/api/analysis/results/7/heatmap",
  "model_versions": {"pipeline": "0.4.0",
                     "segmentation": {"model": "facebook/mask2former-swin-tiny-ade-semantic", "revision": "<commit>"},
                     "classifier": {"model": "openai/clip-vit-base-patch32", "revision": "<commit>"}},
  "progress_source": "ai_estimate",
  "photo_authenticity": {"previous": {"verdict": "authentic", "review_status": "not_required", "...": "..."},
                         "current": {"verdict": "suspicious", "review_status": "rejected", "...": "..."}},
  "warnings": ["The current photo was rejected in the authenticity review - this estimate is not reliable."],
  "created_at": "..."
}
```
The values above only illustrate the shape. When `needs_manual_review` is `true`, `message` is
**"Requires manual verification"** and `reasons` explains why. The AI estimate never changes the
Module 2 stage statuses or `progress_percent`.

### `POST /comparisons/<id>/analysis` (Site Engineer+)
Queue an analysis. `202 {"job": {...}, "created": true}`; if a job is already queued/running for this
comparison: `200 {"job": <that job>, "created": false}`. Re-running a finished analysis keeps the old results.

### `GET /comparisons/<id>/analysis`
Latest job and latest result: `{"comparison_id", "comparison_status", "job": {...}|null, "result": {...}|null}`.

### `GET /analysis/jobs/<id>`
`{"job": {...}}` – poll this (e.g. every 3 s) while `queued`/`running`.

### `GET /analysis/results/<id>`
`{"result": {...}}` – the result object **plus `raw`**: every intermediate number (image quality,
alignment metrics and homography, segmentation fractions, per-surface colour/texture features,
per-view class probabilities, the confidence breakdown and per-step timings).

### `GET /analysis/results/<id>/heatmap`
PNG change heatmap (current photo with the change map overlaid and numbered region boxes).
`404 FILE_MISSING` if the file is gone from storage.

### `GET /analysis/results/<id>/aligned-previous` · `GET /analysis/results/<id>/segmentation` (Module 6)
JPEG: the previous photo warped onto the current photo's frame (slider). PNG: surface groups of the current photo
as a colour overlay. Both have the size in the result's `overlay_size`. `404 NOT_AVAILABLE` for results analysed
before Module 6 (re-run the analysis). The result object gained `aligned_previous_url`, `segmentation_url`
(null when not available), `segmentation_legend` (`{"wall": "#e67e22", ...}`) and `overlay_size` (`[w, h]`).

`kind` is `progress` (Module 4, `comparison_id` set) or `authenticity` (Module 5, `image_id` set).

---

## Module 5 – Image authenticity, review queue, audit log

Every uploaded photo gets an authenticity check in the AI worker (`flask ai-worker`). How the checks work and
their limits: `docs/AI_PIPELINE.md` → *Module 5*.

### Access
- Any project member can read a photo's authenticity report; **Workers get the verdict only**
  (`details_hidden: true`, no signals, `403` for the ELA / copy-move images).
- Re-running a check: effective role Site Engineer or higher. Reviewing: Admin / PM of the project.
- Non-members get `404`.

### Report object
```json
{
  "id": 4, "image_id": 12, "project_id": 1,
  "verdict": "suspicious", "verdict_label": "Suspicious",
  "needs_review": true, "message": "Requires manual verification",
  "review_status": "pending",
  "score": 0.65, "coverage": 1.0, "suspicion": 0.35,
  "triggered": ["noise_inconsistency"], "families_triggered": ["pixel_forensics"], "decisive_signals": [],
  "thresholds": {"likely": 0.7, "suspicious": 0.35, "min_coverage": 0.8, "family_strength": 0.5},
  "signals": [
    {"key": "noise_inconsistency", "family": "pixel_forensics", "label": "Noise inconsistency",
     "status": "triggered", "weight": 0.35, "strength": 0.62, "strong": false,
     "explanation": "One area (12% of the image) is clearly smoother than the rest of the photo – ...",
     "evidence": {"region_bbox": [320, 192, 416, 320], "region_mean_z": -6.1, "direction": "smoother"}},
    {"key": "missing_exif", "status": "clear", "...": "..."}
  ],
  "metadata": {"format": "JPEG", "make": "samsung", "model": "SM-S911B", "software": "...", "gps": [18.52, 73.85]},
  "timings_seconds": {"ela": 0.06, "copy_move": 0.28, "ai_detector": 0.14},
  "ela_url": "/api/authenticity/reports/4/ela", "copymove_url": null,
  "model_versions": {"pipeline": "0.4.0", "ai_detector": {"model": "buildborderless/CommunityForensics-DeepfakeDet-ViT",
                                                         "revision": "ac6ee457bea904a373065754107451793b56db00"}},
  "review_decision": null, "review_note": null, "reviewed_by": null, "reviewed_at": null,
  "created_at": "..."
}
```
Values illustrate the shape only.
- `verdict`: `authentic` (no signs found – not proof) · `suspicious` · `likely_manipulated` · `inconclusive`.
- `review_status`: `not_required` (authentic) · `pending` · `approved` · `rejected` · `superseded` (a newer check replaced it).
- signal `status`: `triggered` · `clear` · `not_applicable` · `error` (check could not run; never a guessed value).

### `GET /images/<id>/authenticity`
`{"image_id", "job": {...}|null, "report": {...}|null, "permissions": {"can_rerun", "can_review", "can_see_details"}}`.

### `POST /images/<id>/authenticity` (Site Engineer+)
Queue a new check. `202 {"job": {...}, "created": true}`; if one is already queued/running: `200 {..., "created": false}`.

### `GET /authenticity/reports/<id>`
`{"report": {...}}`.

### `GET /authenticity/reports/<id>/ela` · `GET /authenticity/reports/<id>/copy-move`
PNG images (not for Workers: `403`). `404 NOT_AVAILABLE` if the report has none (ELA only for JPEG; copy-move only when found).

### `POST /authenticity/reports/<id>/review` (Admin / PM)
`{"decision": "approved" | "rejected", "note": "required for rejected, ≤1000 chars"}` → `200 {"report": {...}}`.
- `rejected` also sets the photo to `flagged` with the note (so it is never used as a baseline).
- `409 NOT_PENDING_REVIEW` if the report is not waiting for review. `422` for a bad decision or missing note.

### `GET /authenticity/review-queue` (Admin, PM)
Query: `status` (default `pending`; also `approved`, `rejected`, …), `verdict`, `project_id`, `page`, `per_page`.
Admin sees all projects; a PM sees projects where they are a PM member. Oldest first.
```json
{"items": [{"report": {...}, "image": {"id": 12, "stage": "brickwork", "area_id": 3, "area_name": "Bedroom 1",
            "status": "pending_analysis", "thumbnail_url": "/api/images/12/thumbnail", "uploaded_at": "...",
            "uploaded_by": {"id": 5, "name": "Ravi"}},
            "project": {"id": 1, "name": "Green Valley Villa"}}],
 "page": 1, "per_page": 20, "total": 1, "pages": 1}
```

### `GET /projects/<id>/audit-log` (Admin / PM of the project)
Newest first, paginated; optional `action` prefix filter (e.g. `action=authenticity.`).
```json
{"items": [{"id": 9, "action": "authenticity.review_rejected", "entity_type": "image", "entity_id": 12,
            "project_id": 1, "actor": {"id": 2, "name": "Priya", "role": "project_manager"},
            "details": {"report_id": 4, "verdict": "suspicious", "note": "Same photo as last month.",
                        "image_status_before": "pending_analysis", "image_status_after": "flagged"},
            "created_at": "..."}], "page": 1, "per_page": 20, "total": 1, "pages": 1}
```
Actions: `authenticity.report_created` (actor "System (AI worker)"), `authenticity.check_requested`,
`authenticity.review_approved`, `authenticity.review_rejected`, `image.approved`, `image.flagged`.
The log is append-only: there is no endpoint to change it, and the database layer refuses updates and deletes.

### `GET /audit-log` (Admin)
The same, across all projects.

---

## Module 6 – Progress monitoring

Flow, formulas, delay rules and notification recipients: `docs/WORKFLOW.md`.

### Changes to earlier modules
- **Workers see only their own photos.** For an effective Worker, `GET /areas/<id>/images` lists only their uploads;
  other photos (`/images/<id>`, file, thumbnail, authenticity, workflow), comparisons and analysis results whose
  photos are not theirs return `404`. `GET /areas/<id>/comparisons` is filtered the same way.
  `GET /areas/<id>/baseline` returns `{"image": {"id": null, "stage", "stage_label", "uploaded_at",
  "thumbnail_url": null, "hidden": true}}` when the baseline is someone else's photo.
- Site Engineers may approve/flag photos (`permissions.can_review` in `GET /images/<id>` follows this).
- Stage objects gained `planned_start`, `planned_end`, `actual_start`, `actual_end` (dates or null) and
  `delay` (`{"state", "delayed", "days", "label"}` – states `no_plan`, `on_track`, `late_start`, `overdue`,
  `completed_late`, `completed_on_time`). Areas and projects gained `verified_progress_percent` and
  `delayed_stage_count`.
- `PATCH /areas/<id>/stages/<stage>` records actual dates and writes `stage.status_changed` to the audit log.
- Audit entries gained `area_id` and `image_id`. New actions: `image.uploaded`, `analysis.completed`,
  `analysis.failed`, `stage.status_changed`, `stage.plan_changed`.

### Workflow object (per photo)
```json
{"step": "site_review", "label": "Waiting for site review", "can_approve": true,
 "steps": [{"key": "uploaded", "label": "Uploaded", "state": "done"},
           {"key": "ai_analysis", "label": "AI analysis", "state": "done", "state_label": "Done"},
           {"key": "authenticity", "label": "Authenticity check", "state": "done", "state_label": "Done"},
           {"key": "site_review", "label": "Site review", "state": "waiting", "state_label": "Waiting"}],
 "ai": {"state": "done", "comparison_id": 4, "result_id": 9, "detected_stage": "plastering",
        "confidence": 0.82, "needs_manual_review": false, "message": "Confidence above threshold."},
 "authenticity": {"verdict": "authentic", "review_status": "not_required", "state": "checked"}}
```
`step`: `ai_analysis`, `authenticity_check`, `authenticity_review`, `site_review`, `approved`, `rejected`.
AI `state`: `queued`, `running`, `done`, `failed`, `not_applicable` (no earlier photo), `not_run`.

### `GET /images/<id>/workflow` (members; Workers only for their own photos)
`{"image_id", "workflow", "ai_suggestion", "stages", "history", "permissions": {"can_review", "can_verify_stages"}}`.
`ai_suggestion` and `stages` are null for people who cannot review. `ai_suggestion`:
```json
{"available": true, "stage": "plastering", "stage_label": "Plastering", "current_status": "not_started",
 "suggested_status": "in_progress", "explanation": "...", "confidence": 0.45, "needs_manual_review": true,
 "message": "Requires manual verification", "declared_stage": "brickwork", "matches_declared_stage": false,
 "result_id": 9}
```
or `{"available": false, "reason": "..."}`. `history` = audit entries for the photo, oldest first (Workers do not
see which authenticity checks fired).

### `POST /images/<id>/review` (effective Site Engineer, PM, Admin)
```json
{"decision": "approved" | "rejected", "note": "required to reject, ≤500",
 "stage_update": {"stage": "plastering", "status": "in_progress"} | null}
```
→ `200 {"image": {...}, "stage": {...} | null, "workflow": {...}}`.
`422` missing note / bad stage / stage update on reject; `403` setting `verified` without PM/Admin (nothing is
applied); `409 AUTHENTICITY_REVIEW_PENDING`; `409 ALREADY_REVIEWED`.

### `GET /reviews/inbox` (Admin, PM, Site Engineer)
Query: `step`, `project_id`, `page`, `per_page`. Photos not yet approved/rejected in projects where the user is an
effective Site Engineer or higher (Admin: all), oldest first.
`{"items": [{"image", "workflow", "project", "ai_suggestion"}], "counts_by_step": {"site_review": 3, ...},
  "page", "per_page", "total", "pages"}`.

### `GET /me/submissions`
The current user's uploads, newest first, paginated: `{"items": [{"image", "workflow", "project"}], ...}`.

### `GET /areas/<id>/timeline?order=asc|desc`
```json
{"area": {"id": 3, "name": "Bedroom 1", "project_id": 1}, "times": "Photo times are ...",
 "items": [
   {"type": "photo", "when": "2026-02-01T09:00", "when_source": "captured", "image": {...}, "workflow": {...}, "project": {...}},
   {"type": "stage_change", "when": "2026-02-02T10:30", "when_source": "event", "stage": "brickwork",
    "stage_label": "Brickwork", "status_before": "not_started", "status_after": "in_progress",
    "via": "photo_review", "image_id": 7, "actor": "Priya"}]}
```
`when` is site-local time without a zone (`captured` = EXIF camera time, `uploaded` = upload time in site time).

### `GET /projects/<id>/progress` (members)
```json
{"project_id": 1,
 "project": {"verified_percent": 2.5, "reported_percent": 12.5, "delayed_stage_count": 1,
             "ai_estimate": {"percent": 57.5, "areas_with_estimate": 1, "area_count": 2, "lowest_confidence": 0.82,
                             "needs_manual_review": true, "message": "Requires manual verification",
                             "reasons": ["Only 1 of 2 areas have an AI estimate."], "source": "ai_estimate"}},
 "areas": [{"id": 3, "name": "Bedroom 1", "reported_percent": 25.0, "verified_percent": 5.0,
            "stages": [{"...stage object", "factor": 0.5, "reported_contribution": 10.0, "verified_contribution": 0.0}],
            "ai_estimate": {"percent": 57.5, "confidence": 0.82, "needs_manual_review": false, "message": "...",
                            "detected_stage": "plastering", "result_id": 9, "comparison_id": 4, "photo_id": 12,
                            "photo_uploaded_at": "...", "analysed_at": "...", "reason": null},
            "delayed_stages": [{"stage": "foundation", "stage_label": "Foundation", "state": "overdue",
                                "delayed": true, "days": 2, "label": "Overdue by 2 days"}]}],
 "formulas": {"reported": "...", "verified": "...", "ai_estimate": "...", "project": "..."}}
```
An area without an AI estimate has `"ai_estimate": {"percent": null, "reason": "..."}`. Values illustrate the shape.

### `GET /projects/<id>/delays` (members)
`{"items": [stage object + "area_id", "area_name"], "total"}` – delayed stages only.

### `PATCH /areas/<id>/stages/<stage>/plan` (Admin / PM)
`{"planned_start": "2026-02-01" | null, "planned_end": "2026-02-20" | null}` → `200 {"stage": {...}}`.
`422` if the end is before the start. Logged as `stage.plan_changed`.

### Notifications (any logged-in user, own notifications only)
- `GET /notifications?unread=true&page&per_page` → `{"items": [notification], ..., "unread_count"}`
- `GET /notifications/unread-count` → `{"unread_count": 3}`
- `POST /notifications/<id>/read` → `{"notification": {...}}` (`404` for someone else's)
- `POST /notifications/read-all` → `{"marked": 2}`

```json
{"id": 4, "kind": "upload_to_review", "title": "New photo to review: Bedroom 1", "body": "...",
 "link": "/reviews?image=12", "project_id": 1, "entity_type": "image", "entity_id": 12,
 "read": false, "read_at": null, "created_at": "..."}
```
Kinds: `upload_to_review`, `suspicious_image`, `stage_delayed`, `photo_rejected`. `link` is a web-app path.

---

## Demo phase – home dashboard

### `GET /dashboard` (any logged-in user)
Everything the role's home screen needs, computed from real rows with the same code as the other endpoints.
Missing data is `null` with a reason, never 0. Projects the user is not a member of are never counted; cancelled
projects are left out.

Worker (system role `worker`):
```json
{"role": "worker",
 "my_photos": {"total": 3, "waiting": 1, "approved": 1, "rejected": 1, "recent": [{"image", "workflow", "project"}]}}
```
Admin / Project Manager / Site Engineer:
```json
{"role": "project_manager",
 "projects": {"total": 1, "active": 1, "delayed_stages": 2,
              "items": [{"id": 1, "name": "...", "status": "active", "location": "...", "area_count": 2,
                         "role": "project_manager", "verified_percent": 15.0, "reported_percent": 33.8,
                         "ai_estimate": {"percent": 56.8, "areas_with_estimate": 2, "area_count": 2,
                                         "lowest_confidence": 0.55, "needs_manual_review": true,
                                         "message": "Requires manual verification", "reasons": ["..."]},
                         "delayed_stage_count": 2}]},
 "review_queue": {"total": 4, "counts_by_step": {"authenticity_review": 4}, "oldest": [{"image", "workflow", "project", "ai_suggestion"}]},
 "flagged_images": {"total": 0, "recent": []},
 "authenticity_queue": {"total": 4, "by_verdict": {"suspicious": 4}, "oldest": [{"report", "image", "project"}]},
 "recent_activity": [{"...audit entry", "project_name": "..."}]}
```
`review_queue` = photos not yet approved/rejected in projects where the user is effectively a Site Engineer or
higher (same as `GET /reviews/inbox`, first 5). `flagged_images` = photos with status `flagged` (rejected).
`authenticity_queue` and `recent_activity` (latest 8 audit entries of projects the user manages; Admin: all) are
`null` for Site Engineers. The `ai_estimate` object is the project roll-up from `GET /projects/<id>/progress`.

### Change: protected image files
`/images/<id>/file`, `/images/<id>/thumbnail`, the analysis heatmap / aligned-previous / segmentation images and the
authenticity ELA / copy-move images are now sent with an `ETag` and `Cache-Control: private, no-cache` (was
`max-age=3600`). The browser always revalidates (cheap `304 Not Modified` when unchanged), so a re-created
database can never show an old picture under a reused id.


---

## Module 7 – Finance
Rules, roles and formulas: [FINANCE.md](FINANCE.md). Money is a string with 2 decimals, currency INR.
"PM" = effective project role PM. Non-members get 404 for every project-scoped call.

### Transaction object
```json
{"id": 5, "project": {"id": 1, "name": "..."}, "area": {"id": 2, "name": "..."} | null,
 "stage": "foundation" | null, "stage_label": "Foundation" | null,
 "category": "material", "category_label": "Material", "description": "Cement 50 bags",
 "vendor": {"id": 3, "name": "..."} | null, "amount": "18500.00", "currency": "INR",
 "payment_mode": "upi", "payment_mode_label": "UPI", "reference_no": "UPI-778812" | null, "txn_date": "2026-12-14",
 "receipt": {"name": "bill.pdf", "mime_type": "application/pdf", "size": 1234, "url": "/api/finance/transactions/5/receipt"} | null,
 "entered_by": {"id": 4, "name": "..."}, "status": "pending" | "approved" | "rejected",
 "approved_by": {"id": 2, "name": "..."} | null, "reviewed_at": "..." | null, "review_note": "..." | null,
 "labour": {"worker": {"id": 7, "name": "..."} | null, "worker_name": "...", "days": "6", "rate": "750.00", "amount": "4500.00"} | null,
 "created_at": "...", "updated_at": "...", "can_edit": true, "can_review": false}
```
`approved_by` is the person who approved **or** rejected it.

### `POST /projects/<id>/transactions` (Admin, PM, Site Engineer) – `multipart/form-data`
Fields: `txn_date` (required, not in the future), `category`, `description` (2–500), `amount` (> 0; not needed for
labour), `payment_mode`, optional `reference_no`, `vendor_id` (active vendor), `area_id` (of this project), `stage`,
`receipt` (file). Labour: `labour_worker_id` (a Worker member) **or** `labour_worker_name`, `labour_days`,
`labour_rate`; amount = days × rate (a different `amount` → 422). → `201 {"transaction"}`, status `pending`.
Errors: 403 Worker, 422 `VALIDATION_ERROR` (details per field), 422 `UNSUPPORTED_FILE_TYPE` / `INVALID_RECEIPT`,
413 `FILE_TOO_LARGE`.

### `GET /finance/transactions`
Visible transactions: Admin all; PM all of their projects; Site Engineer only the ones they entered; Worker 403.
Query: `project_id`, `status`, `category`, `stage`, `area_id`, `vendor_id`, `date_from`, `date_to` (YYYY-MM-DD),
`search` (description, reference, vendor name), `mine=true`, `page`, `per_page`. Newest first.
→ `{"items", "page", "per_page", "total", "pages", "currency": "INR",
"totals": {"pending": {"amount", "count"}, "approved": {...}, "rejected": {...}}}` (totals of the whole filtered list).

### `GET /finance/transactions/<id>` · `PATCH /finance/transactions/<id>` (JSON)
PATCH only while `pending`, by the person who entered it or a PM/Admin. Same fields as create (no receipt).
`409 TRANSACTION_LOCKED` once approved/rejected; `409 LABOUR_CATEGORY_LOCKED` when changing a labour payment's
category. Audited `finance.edited` with the field names.

### `POST /finance/transactions/<id>/receipt` (multipart `receipt`) · `GET /finance/transactions/<id>/receipt`
Attach/replace while pending (same rules as PATCH). GET returns the file (`private, no-cache`); `404 NO_RECEIPT`.

### `POST /finance/transactions/<id>/approve` (Admin, PM) – body optional `{"note"}`
### `POST /finance/transactions/<id>/reject` (Admin, PM) – body `{"note"}` required (3–500)
`403 SELF_APPROVAL_NOT_ALLOWED` when a PM approves their own entry (Admin may). `409 ALREADY_REVIEWED`.
Approval may create `over_budget` notifications; rejection notifies the person who entered it (`expense_rejected`).

### `GET /finance/approvals?project_id=` (Admin, PM)
Pending transactions of the projects the user manages, oldest first, with `totals`. Site Engineer/Worker 403.

### `GET /finance/my-payments` (anyone; meant for Workers)
`{"currency": "INR", "approved_total", "pending_total", "items": [{"id", "date", "project", "days", "rate", "amount", "status", "payment_mode", "payment_mode_label"}]}` – only labour payments linked to the caller's account.

### `GET /projects/<id>/finance/summary` (Admin, PM)
```json
{"project": {...}, "currency": "INR",
 "totals": {"key": "total", "label": "Whole project", "budget", "spent", "pending", "remaining", "percent_used", "status"},
 "allocation": {"project_budget", "allocated", "unallocated", "over_allocated": false},
 "categories": [ {row per category} ], "stages": [ {row per stage}, {"key": null, "label": "Not linked to a stage", ...} ],
 "alerts": [{"scope": "project|category|stage|allocation", "key", "label", "status", "message"}],
 "spend_vs_progress": {"status": "ok|flagged|cannot_check", "flagged", "spent_percent", "verified_percent",
                       "gap_points", "gap_limit_points": 20, "min_spend_percent": 10,
                       "progress_source": "verified_stages", "rule": "...", "explanation": "..."},
 "near_limit_percent": 90}
```
Row `status`: `ok` / `near` (≥ 90 %) / `over` (> 100 %) / `no_budget` (spent without budget) / `none`.

### `GET /projects/<id>/budget` (Admin, PM) · `PUT /projects/<id>/budget` (Admin, PM)
PUT body `{"lines": [{"category": "material", "stage": "foundation" | null, "amount": "100000"}]}` is the **full**
split: lines left out are set to 0 (never deleted). Duplicate category/stage → 422. Each change audited
`budget.changed` with old/new amount. Response: `{"project", "lines", "summary"}`.

### `GET /projects/<id>/finance/options` (Admin, PM, Site Engineer)
`{"project", "areas": [{"id", "name"}], "workers": [{"id", "name"}], "permissions": {...}}` for the add-expense form.

### Vendors
- `GET /vendors?search=&active=true|false` – Admin/PM get full details; Site Engineers get `{"id", "name", "is_active"}` only; Workers 403.
- `POST /vendors` (Admin, PM) `{"name", "phone"?, "gstin"?, "address"?}` → 201. `409 VENDOR_EXISTS` (name, case-insensitive). GSTIN is upper-cased and checked (15 characters, Indian format).
- `PATCH /vendors/<id>` (Admin, PM) – any field, incl. `is_active` (deactivate; no delete).

### Changes to earlier modules
- `DELETE /areas/<id>` also returns `409 AREA_HAS_TRANSACTIONS` when expenses are linked to the area.
- New notification kinds: `expense_submitted`, `expense_rejected`, `over_budget`.

---

## Module 8 – Dashboard, analytics and reports
Every figure is computed from database rows at request time with the same services the screens use. Missing data
is `null` with a reason, never 0. Files are sent with `Content-Disposition: attachment` and
`Cache-Control: private, no-store`.

### Changes to `GET /dashboard`
- Every role except Worker: `my_areas` (areas of the user's projects with `current_stage` = furthest started
  stage, `verified_percent`, `reported_percent`) and `recent_uploads` (latest 5 photos, workflow items).
- Project cards: `finance` = `{"budget", "spent", "pending", "percent_used", "status", "alerts", "spend_vs_progress":
  {"status", "explanation"}}` for projects the user manages (Admin / PM), otherwise `null`.
- `expense_approvals` (Admin / PM): `{"total", "amount", "currency": "INR"}` – pending expenses they may review.
- `users` (Admin only): `{"total", "by_role": {"worker": {"active": 3, "inactive": 1}, ...}}`.
- Worker: `my_payments` = `{"count", "approved_total", "pending_total", "currency"}`.

### `GET /projects/<id>/analytics` (Site Engineer, PM, Admin of the project; Worker 403; non-member 404)
```json
{"project": {"id": 1, "name": "..."},
 "progress_history": {"series": [{"date": "2026-12-14", "reported_percent": 25.6, "verified_percent": 11.2,
                                  "ai_percent": 41.3 | null, "ai_areas": 2, "area_count": 4}],
                      "history_complete": true, "note": null, "source": "...", "empty_reason": null},
 "stage_completion": [{"stage": "excavation", "label": "Excavation", "not_started": 0, "in_progress": 0,
                       "completed": 1, "verified": 3, "areas": 4}],
 "authenticity": {"photos": 4, "checked": 4, "not_checked": 0,
                  "verdicts": [{"verdict": "suspicious", "count": 4}, ...],
                  "review": {"pending": 4, "approved": 0, "rejected": 0, "not_required": 0, "superseded": 0},
                  "rejected_photos": 0},
 "finance": {"budget_vs_actual": {"categories": [...], "stages": [...]},
             "expense_by_category": [{"key": "material", "label": "Material", "spent": "157300.00"}],
             "expense_by_month": [{"month": "2026-11", "spent": "331000.00"}],
             "totals": {...}, "spend_vs_progress": {...}, "currency": "INR", "note": "Spent = approved expenses only."} | null,
 "finance_reason": null | "Finance charts are for the Admin and the project's PM."}
```
**Progress history** replays the audit log (`stage.status_changed`) from each area's creation (all stages start
`not_started`) with today's stage weights, plus AI results by their creation time; one point per site day
(end-of-day state). If the replay does not reach today's real values (changes made before the audit log existed, or
weights changed later) `history_complete` is `false`, `note` explains it and the last point shows the real values.
Nothing is interpolated or back-filled.

### `GET /projects/<id>/reports/<kind>.pdf`
| kind | Who | Contents |
|---|---|---|
| `progress` | Site Engineer, PM, Admin | progress summary (verified / reported / AI with confidence and "Requires manual verification"), area table, stage tables with planned/actual dates and delays, per area the latest analysed before/after photos + change heatmap + AI stage and confidence + authenticity verdict of each photo, method and limits |
| `verification` | Site Engineer, PM, Admin | stage verifications, authenticity checks and reviews, site photo reviews, full audit trail (newest 1500); Engineers' copy leaves out finance entries |
| `finance` | PM, Admin | totals, budget split, spend-vs-progress check with its rule, budget vs actual by category and stage, alerts, transactions (latest 2000) |

Worker → 403, non-member → 404, unknown kind → 404. A4, header and page numbers, "Generated <date> by <user>".
Amounts are printed as `Rs 12,34,567.50` (the built-in PDF fonts have no ₹ sign).

### `GET /finance/transactions/export?format=csv|xlsx&<same filters as GET /finance/transactions>`
Same visibility as the list (Admin all, PM their projects, Site Engineer own entries, Worker 403). Columns: ID, Date,
Project, Area, Stage, Category, Description, Vendor, Labour worker, Days, Rate, Amount, Payment mode, Reference,
Status, Entered by, Approved/rejected by, Reviewed at, Review note, Receipt. CSV is UTF-8 with BOM (opens correctly in
Excel); XLSX keeps exact decimal amounts with a ₹ number format, a frozen header row and filters.
`422 EXPORT_TOO_LARGE` above 20 000 rows; `422 VALIDATION_ERROR` for another format.

## Ask VastuNetra – English text chat assistant

Read-only. Answers are built from the same services and permission checks as the pages, run as the logged-in user;
fixed sentences filled with real values, never written by an AI. The question text is not stored or audited.
Matching: local TF-IDF over example questions + keyword rules (`services/assistant_nlu.py`), no model download.
Config: `ASSISTANT_ENABLED`, `ASSISTANT_MATCH_THRESHOLD` (0.35), `ASSISTANT_CONFIRM_THRESHOLD` (0.22),
`ASSISTANT_RATE_PER_MINUTE` (30).

### `GET /assistant/status` (any logged-in user)
`{"enabled", "engine", "languages": ["en"], "read_only": true, "stores_questions": false, "suggestions": [...]}` –
suggestions depend on the role.

### `POST /assistant/ask` (any logged-in user)
Body `{"text": "1–300 chars", "context": {"intent", "project_id", "area_id", "reuse_area"} | null, "intent": null}`.
`context` is the previous reply's `context` (follow-ups such as "and the staircase?"); `intent` is sent after the
user answers **Yes** to "Did you mean …?" (one of the question types below).

Reply:
```json
{"answer": "RCC/Structure: spent ₹3,05,000.00 of ₹2,90,000.00 (105.2%) – over budget; waiting ₹0.00.",
 "lines": [], "note": null, "intent": "stage_spend", "score": 1.0, "understood": "spending on a stage or category",
 "project": {"id": 1, "name": "Sai Residency"}, "area": null,
 "sources": ["Finance budget vs actual (spent = approved only)"],
 "link": {"page": "finance", "project_id": 1, "label": "Open Finance"},
 "confirm": null, "choices": [], "context": {"intent": "stage_spend", "project_id": 1, "area_id": null}}
```
- `confirm: {"intent", "question"}` when the match is unsure ("Did you mean …?"); `choices: [{"label", "context"|"text"}]`
  when a project must be picked; `intent: "unknown"` with suggestions when the question is not understood.
- `link.page`: `dashboard`, `projects`, `project`, `photo`, `upload`, `ai_verification`, `review`, `authenticity`,
  `my_photos`, `finance`, `my_payments`, `reports`, `users` (+ `project_id`, `area_id`, `image_id`, `tab`);
  `auto: true` for "open …" questions.
- 34 question types: `help`, `greeting`, `thanks`, `whoami`, `project_list`, `project_details`, `area_list`, `team`,
  `project_progress`, `area_stage`, `next_stage`, `area_ai`, `schedule`, `delays`, `due_soon`, `photos_waiting`,
  `recent_uploads`, `rejected_photos`, `photo_count`, `suspicious_photo`, `ai_queue`, `my_photos`, `my_payments`,
  `notifications`, `budget_summary`, `stage_spend`, `vendor_spend`, `biggest_expenses`, `spend_vs_progress`,
  `expense_approvals`, `recent_activity`, `stage_info`, `progress_method`, `open_page`.
  `stage_info` / `progress_method` are fixed general explanations, marked "General information".
  Manager-only: budget, stage/vendor spend, biggest expenses, spend vs progress, approvals, recent activity.
- Permissions: Workers only their own photos, payments and photo verdicts; budget, spending and approvals only for
  effective PM/Admin of the project; non-member projects are never named. Refusals are normal 200 replies that start
  with "Sorry".
- AI figures keep their confidence and say "Requires manual verification" when the result needs review.

Errors: `422 VALIDATION_ERROR` (empty / >300 chars / unknown intent), `429 RATE_LIMITED`,
`503 ASSISTANT_DISABLED`, `401` without login.

