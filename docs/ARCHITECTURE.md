# Architecture

```
 React (Vite)  ──HTTP/JSON + JWT──►  Flask API  ──SQLAlchemy──►  PostgreSQL
  frontend/                            backend/                     
                                          │
                                          └──► ai/ (vastunetra_ai: OpenCV + PyTorch + Hugging Face, local inference)
                                          └──► uploads/ (site photos, local disk)
 React Native (mobile/, later) ──same API──┘
```

## Backend layers
| Layer | Folder | Responsibility |
|---|---|---|
| Blueprints | `app/blueprints/` | HTTP only: parse request, call service, return JSON |
| Schemas | `app/schemas/` | marshmallow input validation (unknown fields ignored, strings trimmed) |
| Services | `app/services/` | Business rules, access control, calculations |
| Models | `app/models/` | SQLAlchemy tables and constraints |
| Utils | `app/utils/` | `role_required`, pagination, request helpers |
| Errors | `app/errors.py` | `APIError` classes + handlers producing the single JSON error format |
| CLI | `app/cli.py` | `flask seed-admin`, `flask create-tables` |

`create_app(config_name)` in `app/__init__.py` builds the app; configs are in `app/config.py`
(`development`, `testing`, `production`), with secrets read from the root `.env`.

## Data model (Modules 1–3)
```
users ──< project_members >── projects ──< site_areas ──< area_stages
  │                              │
  └──< token_blocklist           └── created_by → users
site_areas ──< site_images ──< comparisons (previous_image_id, current_image_id)
```
- `users`: id, name, email (unique), phone, password_hash (bcrypt), role, is_active, created_at
- `token_blocklist`: revoked JWT ids (logout)
- `projects`: name, client_name, location, start/end date, budget, status, created_by
- `project_members`: (project, user) unique, project_role
- `site_areas`: (project, name) unique, area_type
- `area_stages`: (area, stage) unique, position, status, weight_percent, updated_by
- `site_images`: project, area, stage, uploader, file_path, thumb_path, sha256 (unique), exif_json (JSONB),
  captured_at (EXIF only), uploaded_at, status (pending_analysis/analysed/flagged/approved), review fields
- `comparisons`: previous_image → current_image for one area, status (pending_analysis/analysed/failed)

## Image storage (Module 3)
`StorageService` (`app/services/storage.py`) hides where files live. `LocalStorage` writes under
`UPLOAD_FOLDER` (default `uploads/`) as `<project_id>/<area_id>/<YYYY-MM-DD>/<uuid>.<ext>` with a JPEG
thumbnail in `thumbs/`. Keys are generated (never user filenames) and checked against path traversal.
A cloud backend only needs a new `StorageService` subclass and `STORAGE_BACKEND` setting.

Upload pipeline: read (size limit) → Pillow verify + full decode → format/extension match → resolution →
EXIF extraction → SHA-256 duplicate check → write files → DB rows (+ Comparison) in one transaction;
any failure deletes the files already written.

## Frontend
- `src/api/` axios client (token header, automatic refresh) + endpoint wrappers
- `src/context/AuthContext.jsx` session state
- `src/components/ProtectedRoute.jsx` login + role guard; `Layout.jsx` role-aware shell (simple Worker layout)
- `src/pages/` Login, Register, admin/UserManagement, projects/(List, Detail, Form, AreaCard, MembersPanel),
  images/(UploadPage, AreaGalleryPage + ImageModal)
- `src/components/DropZone.jsx` drag-and-drop / camera capture (`capture="environment"`) with preview and pre-checks;
  `AuthImage.jsx` loads protected images as blobs

## Honesty rule for progress numbers
Module 2 progress is derived only from stage statuses entered by people and is labelled
`progress_source: "manual_stage_status"`. AI-derived progress (Module 4) must be stored and shown
separately, with confidence, and low-confidence results must say "Requires manual verification".
