# Architecture

## System diagram
```mermaid
flowchart LR
  subgraph Clients
    W["React web app<br/>(Vite, React Router, Recharts)<br/>frontend/"]
    M["React Native app<br/>(planned, mobile/PLAN.md)"]
  end
  subgraph API["Flask API  (backend/app)"]
    BP["Blueprints<br/>HTTP + JWT + roles"]
    SC["Schemas<br/>marshmallow validation"]
    SV["Services<br/>business rules"]
    RP["Reports<br/>reportlab PDF, openpyxl, CSV"]
  end
  DB[("PostgreSQL<br/>(SQLite in tests)")]
  FS[["File storage<br/>uploads/ via StorageService"]]
  Q[("analysis_jobs<br/>DB queue")]
  subgraph Worker["flask ai-worker  (separate process)"]
    AI["ai/vastunetra_ai<br/>OpenCV + PyTorch<br/>Hugging Face models, local"]
  end
  W -- "HTTPS JSON + Bearer JWT" --> BP
  M -. "same API" .-> BP
  BP --> SC --> SV
  BP --> RP --> SV
  SV -- SQLAlchemy --> DB
  SV --> FS
  SV -- "queue a job on upload" --> Q
  Q --> Worker
  AI -- "results, heatmaps,<br/>authenticity reports" --> DB
  AI --> FS
```
Text version:
```
 React (Vite) ──HTTP/JSON + JWT──► Flask API ──SQLAlchemy──► PostgreSQL (SQLite in tests)
                                     │   ├─► uploads/ (photos, receipts, heatmaps) via StorageService
                                     │   └─► reports: reportlab PDF, openpyxl XLSX, CSV
                                     └─► analysis_jobs queue ──► flask ai-worker ──► ai/ (local models)
 React Native (mobile/, planned) ──same API──┘
```

## Request flow (example: a worker uploads a photo)
1. React posts the photo to `POST /api/areas/<id>/images` with the access token.
2. The blueprint checks the JWT and the user's project role; `image_service` validates the file (Pillow), stores the
   untouched original and a thumbnail, pairs it with the last approved photo and writes the rows + audit entry.
3. Two jobs are queued (`progress` for the pair, `authenticity` for each photo).
4. `flask ai-worker` claims the jobs, runs the AI pipeline and the authenticity checks, saves results with confidence,
   and notifies reviewers. The AI never changes a stage; a person confirms it in the review screen.
5. Dashboards, charts and PDF reports read the same rows through the same services, so every screen agrees.

## Backend layers
| Layer | Folder | Responsibility |
|---|---|---|
| Blueprints | `app/blueprints/` | HTTP only: parse request, call service, return JSON |
| Schemas | `app/schemas/` | marshmallow input validation (unknown fields ignored, strings trimmed) |
| Services | `app/services/` | Business rules, access control, calculations |
| Models | `app/models/` | SQLAlchemy tables and constraints |
| Utils | `app/utils/` | `role_required`, pagination, request helpers |
| Errors | `app/errors.py` | `APIError` classes + handlers producing the single JSON error format |
| CLI | `app/cli.py` | `flask seed-admin`, `flask seed-demo`, `flask ai-worker`, `flask check-delays`, `flask create-tables` |

`create_app(config_name)` in `app/__init__.py` builds the app; configs are in `app/config.py`
(`development`, `testing`, `production`), with secrets read from the root `.env`.

## Data model (Modules 1–6)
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
- Module 6: `area_stages.planned_start/planned_end/actual_start/actual_end`; `analysis_results.aligned_path/
  segmentation_path` (viewer images); `audit_log.area_id/image_id`; `notifications` (user, kind, title, body,
  link, project, entity, dedupe_key unique per user, read_at)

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

## Progress monitoring (Module 6)
Details: `docs/WORKFLOW.md`.
```
upload ─► AI analysis ─► authenticity ─► (authenticity review) ─► site review ─► approve + optional stage update
   │ image.uploaded      analysis.*        authenticity.*           image.approved/flagged, stage.status_changed
   └──────────────────────────── every step in audit_log (user, time, image_id, area_id) ─────────────────────┘
```
- `workflow_service`: the photo's step (computed from jobs/results/reports, never stored), AI stage suggestion,
  site review, inbox, timeline, submissions, history.
- `progress_service`: stage → area → project roll-up with Verified %, Reported % and AI-estimated % kept apart.
- `notification_service`: recipients, dedupe, hourly delay check (inside `flask ai-worker`; also `flask check-delays`).
- `project_service`: actual dates from status changes, `stage_delay()` rules, Worker visibility
  (`can_see_image` / `can_see_comparison`, applied by every image, comparison, analysis and authenticity lookup).

## Home dashboard (demo phase)
`dashboard_service.dashboard(user)` → `GET /api/dashboard`: project counts, Verified vs AI-estimated progress per
project, review queue, flagged photos, authenticity queue and recent activity (by role). It only calls existing
services (`progress_service.project_rollup`, `workflow_service.inbox`, `authenticity_service.review_queue_query`),
so its figures always match the project pages. Demo data: `services/demo_seed.py` (`flask seed-demo`) uploads the
photos in `demo_photos/` through the normal upload service; AI results only come from the worker.

## Finance (Module 7)
`finance_service` (rules in [FINANCE.md](FINANCE.md)): permissions from `project_service.permissions` (view all /
approve = PM+, enter = Site Engineer+), visible-transaction filter, receipt checks (Pillow / PDF markers) stored via
`StorageService`, approval flow (no self-approval except Admin, locked after review), budget lines (full-set PUT,
never deleted, audited), budget-vs-actual summed with `Decimal`, over-budget notifications (dedupe key), and the
spend-vs-progress rule using `project_service.project_verified_progress`. Tables: `budget_lines`, `vendors`,
`finance_transactions`, `labour_payments`.

## Dashboard, analytics and reports (Module 8)
- `dashboard_service` – one call per role (Admin: users, all projects with finance; PM: their projects, pending
  photo and expense approvals, finance; Engineer: review queue, areas with current stage, recent uploads; Worker:
  own photos and payments).
- `analytics_service` – chart series. Progress over time is **replayed from the audit log** (`stage.status_changed`)
  plus AI results by date; it says so when the history is incomplete instead of inventing points.
- `report_service` – PDFs with reportlab (pure Python, works on Windows; no browser or GTK needed): progress,
  finance, verification audit; CSV / Excel export of transactions with the same visibility rules as the list.
- Frontend: `components/charts.jsx` (Recharts, empty states instead of fake data), `pages/reports/ReportsPage`,
  `components/states.jsx` (Loading / Empty / ErrorState / ErrorBoundary), `utils/download.js` (blob downloads with
  the auth header).

## Frontend
- `src/api/` axios client (token header, automatic refresh) + endpoint wrappers
- `src/context/AuthContext.jsx` session state
- `src/components/ProtectedRoute.jsx` login + role guard; `Layout.jsx` role-aware shell (simple Worker layout)
- `src/pages/` Login, Register, admin/UserManagement, projects/(List, Detail, Form, AreaCard, MembersPanel),
  images/(UploadPage, AiVerificationPage, AreaGalleryPage + ImageModal, AreaTimelinePage, MySubmissionsPage),
  review/(ReviewQueuePage = authenticity queue, ReviewInboxPage = photos to review),
  projects/(ProgressPanel, SchedulePanel), DashboardPage (home `/`), finance/(FinancePage with tabs, MyPaymentsPage),
  reports/ReportsPage (charts + downloads)
- Module 6 components: `WorkflowPanel` (steps, site review, history), `ComparisonViewer` (slider / side by side,
  heatmap and segmentation overlays), `NotificationBell` (unread count polled every 60 s; not shown in the menu at present)
- `src/components/DropZone.jsx` drag-and-drop / camera capture (`capture="environment"`) with preview and pre-checks;
  `AuthImage.jsx` loads protected images as blobs

## Honesty rule for progress numbers
Module 2 progress is derived only from stage statuses entered by people and is labelled
`progress_source: "manual_stage_status"`. AI-derived progress (Module 4) must be stored and shown
separately, with confidence, and low-confidence results must say "Requires manual verification".
Module 4 does exactly this: AI results live in `analysis_results`, are labelled `progress_source: "ai_estimate"`,
and never modify `area_stages`.
Module 6 shows three figures side by side and never mixes them: Verified % (PM/Admin sign-off), Reported %
(stage status) and AI-estimated % (with confidence and coverage). The AI only *suggests* a stage update during
photo review; a person confirms it.
