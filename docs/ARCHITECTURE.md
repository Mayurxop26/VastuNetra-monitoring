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

## Data model (Modules 1–5)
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
- `analysis_jobs`: comparison, status (queued/running/completed/failed), attempts, error, requested_by, timestamps
- `analysis_results`: comparison, job (unique), detected_stage, previous_detected_stage, change_regions (JSONB),
  progress_estimate, progress_delta, confidence (0..1), needs_manual_review, heatmap_path, model_versions (JSONB),
  raw_json (JSONB, every intermediate number)
- `analysis_jobs.kind`: `progress` (comparison_id) or `authenticity` (image_id) – one queue, one worker
- `authenticity_reports`: image, project, job (unique), score, verdict, coverage, signals_json, details_json,
  ela_path, copymove_path, model_versions, review_status/decision/note, reviewed_by/at
- `audit_log`: actor (null = AI worker), action, entity, project, details (JSONB) – append-only
- `projects.latitude/longitude/site_radius_m`, `site_images.phash` (Module 5)

## Image storage (Module 3)
`StorageService` (`app/services/storage.py`) hides where files live. `LocalStorage` writes under
`UPLOAD_FOLDER` (default `uploads/`) as `<project_id>/<area_id>/<YYYY-MM-DD>/<uuid>.<ext>` with a JPEG
thumbnail in `thumbs/`. Keys are generated (never user filenames) and checked against path traversal.
A cloud backend only needs a new `StorageService` subclass and `STORAGE_BACKEND` setting.

Upload pipeline: read (size limit) → Pillow verify + full decode → format/extension match → resolution →
EXIF extraction → SHA-256 duplicate check → write files → DB rows (+ Comparison) in one transaction;
any failure deletes the files already written.

## AI analysis (Module 4)
```
upload ──► comparison + analysis_job (queued) ──► flask ai-worker ──► vastunetra_ai pipeline ──► analysis_result
                                                    (separate process,                          + heatmap PNG in storage
                                                     models loaded once)
```
- `ai/vastunetra_ai/` is plain Python (no Flask): preprocess → align → segment → compare → classify → progress → confidence.
- `app/services/analysis_service.py` queues jobs, claims them atomically, runs the pipeline and stores results/failures.
- The database is the queue (no Redis), so it works on Windows and survives restarts.
- Details, formulas and limitations: `docs/AI_PIPELINE.md`.

## Image authenticity (Module 5)
```
upload ──► authenticity job per photo ──► flask ai-worker ──► vastunetra_ai.authenticity ──► authenticity_report
                                                                (13 signals, 5 families)      + ELA / copy-move PNGs
                                         verdict ≠ authentic ──► review queue (Admin/PM) ──► approve / reject ──► audit_log
```
- `app/services/authenticity_service.py` builds each photo's context from the database (upload time, site
  position, paired photo's capture time, older photos for reuse) and stores the report.
- `app/services/audit_service.py` writes audit entries in the same transaction as the change they describe.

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
Module 4 does exactly this: AI results live in `analysis_results`, are labelled `progress_source: "ai_estimate"`,
and never modify `area_stages`.
