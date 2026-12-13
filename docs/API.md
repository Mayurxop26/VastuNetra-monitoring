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
| 409 | `EMAIL_EXISTS`, `AREA_EXISTS`, `ALREADY_MEMBER`, `DUPLICATE_IMAGE`, `AREA_HAS_IMAGES` | Duplicates / conflicts |
| 413 | `FILE_TOO_LARGE` | Upload over the size limit |
| 422 | `VALIDATION_ERROR` | Invalid input (see `details`) |
| 422 | `UNSUPPORTED_FILE_TYPE`, `INVALID_IMAGE`, `IMAGE_TOO_SMALL`, `IMAGE_TOO_LARGE`, `SAME_IMAGE`, `PROJECT_CANCELLED` | Image upload rejected (Module 3) |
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
| Duplicate | SHA-256 of the original bytes must be new **across the whole system** | `409 DUPLICATE_IMAGE` |
| Same file twice | previous ≠ current | `422 SAME_IMAGE` |
| Project | project must not be `cancelled` | `422 PROJECT_CANCELLED` |

Errors name the offending field in `details` (`current`, `previous`, `stage`).
For duplicates, `details.existing_image_id` / `existing_project_id` are included **only** if you can view that image.
Uploads are all-or-nothing: if either file fails, nothing is stored.

### `GET /images/rules`
Any logged-in user. `{"allowed_extensions": [...], "max_bytes": 10485760, "min_long_side": 640, "min_short_side": 480}`.

### `POST /areas/<area_id>/images`
`multipart/form-data` fields:
| Field | Required | Notes |
|---|---|---|
| `stage` | yes | stage shown in the current photo (one of the 8 stages) |
| `current` | yes | the current photo |
| `previous` | no | an earlier photo of the same spot |
| `previous_stage` | no | stage shown in `previous`; defaults to `stage` |

Pairing:
- `previous` sent → both images saved, `Comparison(previous → current)` created (`paired_with: "uploaded_previous"`).
- only `current` → paired with the **latest `approved` image of the same area (any stage)** (`paired_with: "latest_approved"`);
  if none exists, no comparison is created and `comparison_reason` explains why.

`201`
```json
{
  "images": [ /* image objects with full "exif", previous first */ ],
  "comparison": { /* comparison object */ } ,
  "comparison_reason": null,
  "paired_with": "latest_approved",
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

### `PATCH /images/<id>/status` (Admin / PM)
`{"status": "approved" | "flagged", "note": "optional, ≤500 chars"}` → `200 {"image": {...}}`.
`analysed` cannot be set by people (`422`).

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
