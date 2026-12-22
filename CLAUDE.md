# VastuNetra – Project Context for Claude

**VastuNetra – AI-Powered Construction Progress Monitoring and Verification System**
Final-year engineering project, sponsored by **Agrozon Technology Pvt. Ltd.**

## Goal
Monitor construction progress from site photos:
- compare previous vs current images of the same site area
- recognise construction stages (excavation, foundation, RCC/structure, brickwork, plastering, flooring, painting, finishing)
- estimate progress **with confidence scores**
- detect manipulated or AI-generated photos (image authenticity)
- track project finances
- produce dashboards and reports

## Stack
| Layer | Technology |
|---|---|
| Frontend | React 19 + Vite, React Router, axios, plain CSS |
| Backend | Flask 3 (app factory + blueprints), Flask-JWT-Extended, marshmallow |
| Database | PostgreSQL (SQLAlchemy 2 + Flask-Migrate/Alembic). Tests use in-memory SQLite. |
| AI | `ai/` Python package: OpenCV, PyTorch, **pretrained Hugging Face models, local inference only** |
| Mobile | Flutter 3.50 (Android; `mobile/`), same API, no mobile-only endpoints |

No paid AI APIs. No training models from scratch (fine-tuning/pretrained only).

## Roles
`admin`, `project_manager`, `site_engineer`, `worker`.
- Admin: everything, including user management.
- Project Manager: creates projects, manages the projects they are a PM member of.
- Site Engineer: sees assigned projects, updates stage status (cannot verify).
- Worker: sees assigned projects only. **The Worker UI must stay very simple** (big buttons, minimal navigation).

## The 8 modules
| # | Module | Status |
|---|---|---|
| 1 | Authentication & RBAC | ✅ Done |
| 2 | Construction project management (projects, areas, stages, members) | ✅ Done |
| 3 | Image upload & storage (validation, EXIF, thumbnails, comparisons) | ✅ Done |
| 4 | AI progress detection | ✅ Done |
| 5 | Image authenticity (manipulation / AI-generated detection) | ✅ Done |
| 6 | Progress monitoring (previous vs current comparison, timeline) | ✅ Done |
| – | Home dashboard per role + demo seed ("75% demo") | ✅ |
| 7 | Finance | ✅ Done |
| 8 | Dashboards, analytics, reports, UI pass, demo prep | ✅ Done |

## Hard rules (always follow)
1. **Never fabricate AI results.** No random percentages, no hardcoded/mock outputs presented as real results.
2. Every AI output carries a confidence score. **Low-confidence results must say "Requires manual verification".**
   (Constant: `ai/vastunetra_ai/__init__.py → LOW_CONFIDENCE_MESSAGE`.)
3. Secrets live **only in `.env`** (git-ignored). `.env.example` documents every variable with placeholders.
4. Modular, clean code: blueprints (HTTP) → services (business logic) → models. Validation in `schemas/`.
5. **Write tests for every module.** Backend: pytest. Frontend: Vitest + Testing Library.
6. Keep `docs/API.md` updated with every endpoint change.
7. Build **one module at a time**. **Plan first and wait for the user's approval** before building.
8. Don't break working code: run all tests before finishing a module.
9. All API errors use one JSON format: `{"error": {"code", "message", "details?"}}` (see `backend/app/errors.py`).

## Key design decisions
- **Auth**: JWT access token (15 min) + refresh token (7 days), both sent as `Authorization: Bearer`. Stored in localStorage; axios interceptor refreshes on `TOKEN_EXPIRED`. Logout revokes tokens via the `token_blocklist` table. Deactivated users' tokens stop working immediately (checked in the user loader).
- **Registration**: public `/api/auth/register` always creates a **Worker**; Admin changes roles.
- Admins cannot change their own role or deactivate themselves.
- `@role_required(...)` in `backend/app/utils/security.py` guards routes by system role.
- **Project access** (`backend/app/services/project_service.py`): Admin sees all; others only projects they are members of. Non-members get **404** (not 403). A member's *effective* role = lower of system role and project role.
- **Stages**: every site area automatically gets 8 stages with default weights 5/10/20/15/15/12/13/10 (= 100). Custom weights must be whole numbers totalling exactly 100.
- **Progress (Module 2)** is *manually reported*: area % = Σ weight × factor (not_started 0, in_progress 0.5, completed 1, verified 1); project % = mean of areas, `null` when there are no areas. Computed on read, never stored, labelled `progress_source: "manual_stage_status"`. AI-based progress arrives in Module 4 and must be kept separate and labelled with confidence.
- Only Admin/PM can set or remove `verified`.
- Deleting a project is a **soft delete** (status → `cancelled`), hidden from lists by default. Deleting an area is a hard delete (revisit when Module 3 adds photos).
- Budget is `Numeric(14,2)`, returned as a string (e.g. `"4500000.00"`).
- **Images (Module 3)** – `backend/app/services/image_processing.py` (Pillow validation/EXIF/thumbnail), `image_service.py` (upload, pairing, review), `storage.py` (`StorageService` + `LocalStorage`; keys like `<project>/<area>/<YYYY-MM-DD>/<uuid>.<ext>`, thumbnails in `thumbs/`).
  - Every project member (incl. Workers) can upload and view; only Admin/PM approve or flag. Non-members get 404. Files are served only via authenticated endpoints; the React app fetches them as blobs (`AuthImage`).
  - Validation: jpg/jpeg/png/webp, ≤10 MB (`MAX_IMAGE_MB`), full Pillow decode, real format must match extension, ≤50 MP, min 640×480, **GPS in EXIF required** (`REQUIRE_PHOTO_GPS`, default on; 0,0 = missing; 422 `GPS_REQUIRED`; `seed-demo` loads its GPS-less public photos with the rule off for the seed only – never invented coordinates), SHA-256 unique **system-wide** (duplicate id revealed only to members), previous ≠ current. All-or-nothing: failed uploads leave no rows or files.
  - **Original bytes are stored unmodified** (needed for Module 5 forensics). EXIF (capture time, camera, lens, software, GPS decimal, raw tags, PNG text chunks) saved in `exif_json`; `captured_at` only from EXIF, otherwise `null` – never guessed. Suspicious capture-time order is a *warning* ("Requires manual verification"), not a rejection.
  - Single photo → paired with the latest `approved` image of the same area (any stage); none → no comparison and an explicit reason.
    **The previous photo always comes from the database** (Dec 2026): an uploaded `previous` → 422
    `PREVIOUS_NOT_ALLOWED` unless `ALLOW_UPLOADED_PREVIOUS` (off; on in `TestingConfig` and inside `seed-demo` only).
  - Image statuses: `pending_analysis` → `analysed` (AI only, Module 4) / `flagged` / `approved` (people). Comparison statuses: `pending_analysis`, `analysed`, `failed`.
  - Areas with photos cannot be deleted (`409 AREA_HAS_IMAGES`). No image deletion yet (flag instead).
  - Pillow in the backend; OpenCV/scikit-image/PyTorch live in `ai/`.
- **AI analysis (Module 4)** – details and limitations in `docs/AI_PIPELINE.md`.
  - `ai/vastunetra_ai/` (plain Python, no Flask): `preprocess` → `align` (ORB+RANSAC) → `segment` (Mask2Former) →
    `compare` (SSIM + LAB diff, regions, per-surface colour/LBP texture) → `classify` (zero-shot CLIP; full image +
    wall/floor crops; 8 stages + `not_construction`) → `progress` → `confidence`; `pipeline.AnalysisPipeline` runs it,
    `registry.get_pipeline()` loads models once per process. Models: `facebook/mask2former-swin-tiny-ade-semantic`
    (MIT), `openai/clip-vit-base-patch32` (MIT, default) or `google/siglip-base-patch16-224` (Apache). SegFormer
    rejected (non-commercial licence). Weights cached in `ai/models_cache/` (git-ignored).
  - AI progress = stage order rule (before detected 1.0, detected 0.5, after 0) × the area's planned weights, full table
    + formula in the result. Labelled `progress_source: "ai_estimate"`; **never changes `area_stages`**.
  - Confidence = weighted geometric mean of 6 components (rule-based, not calibrated); `needs_manual_review` when
    below `AI_CONFIDENCE_THRESHOLD` (0.60), no stage recognised, or stage went backwards.
  - Background jobs: DB queue (`analysis_jobs`) + separate process `flask ai-worker` (no Redis/Celery – Windows).
    Uploads that create a comparison queue a job (`AI_AUTO_ANALYSE`). Failures → job `failed`, comparison `failed`,
    **no result row**. Current image → `analysed` only if still `pending_analysis`. Re-runs keep history.
  - Start analysis: effective role Site Engineer+; read: any member; non-members 404.
  - Backend tests inject a stand-in pipeline via `app.config["AI_PIPELINE_FACTORY"]` (tests only).
  - `ai/scripts/evaluate.py <folder>` (folder/<stage>/*.jpg) → accuracy, F1, confusion matrix, threshold table.
- **Authenticity (Module 5)** – details/limitations in `docs/AI_PIPELINE.md` (Module 5 section).
  - `ai/vastunetra_ai/authenticity/`: `metadata` (AI-generator marks, editor tags, modify vs capture, EXIF thumbnail
    mismatch via own TIFF parser, missing EXIF (weak), capture–upload gap, pair order, GPS distance), `pixel` (ELA both
    directions on luminance, Immerkær noise, JPEG grid), `copymove` (SIFT self-match + RANSAC + repetitive-texture
    guard), `reuse` (DCT pHash + camera-noise residual correlation), `ai_detect`, `scoring`, `checker`.
  - AI detector: `buildborderless/CommunityForensics-DeepfakeDet-ViT` (Park & Owens CVPR 2025, MIT), **pinned revision
    `ac6ee457…`**, sigmoid = P(AI). Load failure → signal `error`, never a guess.
  - Verdict: noisy-OR suspicion; `likely_manipulated` needs ≥0.70 AND (decisive signal OR ≥2 families);
    `suspicious` if ≥0.35 OR anything fired except `missing_exif`; `authentic` needs coverage ≥0.8; else `inconclusive`.
  - Non-authentic → `review_status=pending` → review queue (Admin all; PM own projects). Reject needs a note and sets the
    image `flagged`. Module 3 approve → `409 AUTHENTICITY_REVIEW_PENDING` while pending. Re-check supersedes pending.
    Workers see verdict only. Progress results show `photo_authenticity` + `warnings` for rejected photos.
  - `audit_log` is append-only (ORM before_update/before_delete raise). `audit_service.log()` never commits by itself.
  - Jobs: `analysis_jobs.kind` = progress | authenticity; `process_next(pipeline, checker)` only claims kinds it has an
    engine for. Tests inject `AI_AUTHENTICITY_FACTORY` / `AI_PIPELINE_FACTORY`.
  - Projects have optional `latitude/longitude/site_radius_m` (manual entry, no geocoding).
  - `ai/scripts/authenticity_check.py ai/test_photos` runs real checks on the user's photos + edited variants.
- **Progress monitoring (Module 6)** – details in `docs/WORKFLOW.md`.
  - Photo step (`ai_analysis`, `authenticity_check`, `authenticity_review`, `site_review`, `approved`, `rejected`) is
    computed from rows, never stored. Site review (`POST /images/<id>/review`) by effective Site Engineer+; reject
    needs a note; blocked while authenticity review pending; optional stage update pre-filled from the AI suggestion
    (detected stage → in_progress if not started) – a person confirms, the AI never changes stages. `verified` stays PM/Admin.
  - **Engineers may now approve/flag photos** (changed Module 3 rule). **Workers see only their own photos** everywhere
    (`project_service.can_see_image/can_see_comparison`; others → 404; baseline returned without the photo).
  - Every step audited (`image.uploaded`, `analysis.completed/failed`, `image.approved/flagged`, `stage.status_changed`,
    `stage.plan_changed`); `audit_log` has `area_id`/`image_id`. `audit_service.log(..., image_id=, area_id=)`.
  - Roll-up: Verified % (verified stages only), Reported % (Module 2 formula), AI-estimated % (latest non-rejected
    result per area; areas without one excluded, never 0; project carries coverage + "Requires manual verification").
  - Stage planned dates (PM) + actual dates from status changes (site date, `SITE_UTC_OFFSET`); delay states
    late_start / overdue / completed_late via `project_service.stage_delay`.
  - Notifications table (dedupe key per user): upload_to_review (Engineers+PMs), suspicious_image (PMs),
    stage_delayed (PMs+Engineers), photo_rejected (uploader). Admins only as fallback (they are never members).
    Delay check hourly in `flask ai-worker` and `flask check-delays`.
  - Viewer: AI pipeline 0.6.0 also saves `aligned_previous_jpg` + `segmentation_png`; older results → `NOT_AVAILABLE`.
- **Demo phase ("75% demo")** – README.md (run steps) + `docs/DEMO.md` (demo script, viva questions).
  - Home `/` = `DashboardPage` from `GET /api/dashboard` (`dashboard_service`, reuses progress/inbox/authenticity
    code; null + reason, never 0). Worker home = big buttons + own photo counts. Login lands on `/`.
  - Finance is real since Module 7 (Admin/PM/Engineer menu; Worker "My payments" button). Reports since Module 8.
  - Notification bell removed from the menu at the user's request (`NotificationBell` component and the
    notifications API remain; notifications are still created).
  - `flask seed-demo` (`services/demo_seed.py`): 3 demo users (`*@demo.vastunetra.test`, password `DEMO_PASSWORD`),
    project "Sai Residency - Demo G+1 House", 4 areas (2 with photo pairs), 2 photo pairs from `demo_photos/` (Wikimedia Commons, Khaosaming,
    CC BY-SA 3.0 – credits in `demo_photos/CREDITS.md`; photo 3 is for the live upload). Uploads via the normal
    service; never writes AI results; refuses to run twice (fresh DB to re-seed). Stage setups audited `via=demo_setup`.
  - **AI Verification page** (`/ai-verification`, menu after Upload Photos; Admin/PM/Engineer): shows the area's
    latest approved photo (`GET /areas/<id>/baseline`) as "previous · from the database" + current image (needs an
    approved photo first; app: camera only) → normal upload → polls `GET /comparisons/<id>/analysis` (3 s; counts checks so equal
    replies still re-poll) → stage, confidence, AI progress, `ComparisonViewer`, `AuthenticityPanel` ×2. Long-wait
    hint after 60 s queued. Frontend only, no new endpoint. `pages/images/AiVerificationPage.jsx`.
  - Protected images sent with ETag + `private, no-cache` (`utils/files.send_private_image`).
  - Admin menu "Add User" → `/admin/users/new` opens the create form (route-driven, same page).
  - Admin edits name/email/phone inline in User Management (`PATCH /api/users/<id>`, `user_service.update_details`;
    audited `user.updated` with field names only; email change = new login; 409 EMAIL_EXISTS).
  - Tokens are shared by all tabs (localStorage); `AuthContext` listens to `storage` events so every tab follows
    the latest login/logout (otherwise a tab could show Admin while sending a PM token → 403).

- **Finance (Module 7)** – details in `docs/FINANCE.md`.
  - DECIMAL(14,2) INR, summed with `Decimal`, API strings `"18500.00"`; UI `formatMoney` → `₹18,500.00`.
  - Tables `budget_lines` (category + optional stage, expression unique index, never deleted → ₹0), `vendors`
    (deactivate only), `finance_transactions` (no delete endpoint), `labour_payments` (1:1, amount = days × rate on server).
  - Roles: Admin all; effective PM sees all of the project, sets budget, approves/rejects; Site Engineer enters and
    sees only own entries + vendor names; Worker only `GET /finance/my-payments`. Non-members 404.
  - Flow: pending → approved/rejected (reject needs a note); locked after review (409 `TRANSACTION_LOCKED`); no
    self-approval except Admin (403 `SELF_APPROVAL_NOT_ALLOWED`). Notifications `expense_submitted`,
    `expense_rejected`, `over_budget` (dedupe per line). Audited `finance.*`, `budget.changed`, `vendor.*`.
  - Spent = approved only. Status ok / near (≥90 %) / over (>100 %) / no_budget. Split > project budget = warning.
  - Spend vs progress: flag when Spent % − Verified % ≥ `FINANCE_SPEND_GAP_POINTS` (20) and Spent % ≥
    `FINANCE_MIN_SPEND_PERCENT` (10); Verified progress only, never AI; "cannot_check" when budget ₹0 or no areas.
  - Receipts jpg/png/webp/pdf ≤ `MAX_RECEIPT_MB`, content-checked, `finance/<project>/<date>/<uuid>.<ext>`.
  - Areas with expenses cannot be deleted (409 `AREA_HAS_TRANSACTIONS`).

- **Dashboards, analytics, reports (Module 8)** – endpoints in `docs/API.md` (Module 8).
  - `dashboard_service` adds per role: project `finance` card (managers), `expense_approvals`, `users` (Admin),
    `my_areas` (current stage), `recent_uploads`, Worker `my_payments`.
  - `analytics_service`: progress history **replayed from `stage.status_changed` audit events** + AI results by date
    (one point per site day, current weights; `history_complete=false` + note when it can't reach live values;
    never back-filled), stage completion, authenticity counts, finance breakdown. Workers 403; finance only can_manage.
  - `report_service` (reportlab, pure Python): progress / verification PDFs (Site Engineer+), finance PDF (PM/Admin),
    transactions CSV (UTF-8 BOM) / XLSX (openpyxl, exact amounts, ₹ format) with `finance_service.list_query`
    visibility; limits 40 areas with photos, 1500 audit rows, 2000 transactions, 20 000 export rows (422
    `EXPORT_TOO_LARGE`). PDFs print **"Rs"** (built-in fonts have no ₹). Engineers' verification PDF omits finance.
  - Frontend: Recharts (`components/charts.jsx`, no animations, empty states with reasons), `pages/reports/ReportsPage`
    (Admin/PM/Engineer), `components/states.jsx` (Loading/Empty/ErrorState/ErrorBoundary), `utils/download.js`.
    ≤900 px fold-out menu; Worker layout = header + 3 big nav buttons (fixed bottom bar ≤700 px).
- **UI redesign "Strata"** (Dec 2026, frontend only, same API/permissions): tokens in `styles.css` – cement ground
  `#eeeeea`, ink `#1b2326`, chalk blue `#2652c0` only for focus/links/AI marker, one material colour per stage
  (`--st-<stage>`). Fonts `@fontsource-variable/anek-latin` + `anek-devanagari` (OFL, wdth axis; ₹ from Devanagari).
  `components/strata.jsx`: `StrataMark`, `StageChip`, `StageStrata` (8 segments sized by weight, status per stage),
  `LevelLine` (verified solid / reported hatched / AI diamond marker, dashed when manual review). Sidebar grouped
  (`NAV_ITEMS[].group`, `navGroupsFor`), sentence-case labels. `AuthFrame` wraps login/register. Rules: no gradients,
  glass, pill badges, all-caps labels; radii 3/6 px; badges = colour mark + words. Vite proxy target can be overridden
  with `VITE_API_TARGET` (used for screenshot runs against a scratch backend). Schedule tab folds stages with no
  dates/status (toggle "Show all 8 stages"); dashboard merges site + authenticity queues into "Photos waiting" and
  groups repeated activity; `utils/format.formatDateTime` treats offset-less (SQLite) times as UTC. Routes: Finance and
  Reports are Admin/PM/Engineer, `/my-payments` any logged-in role (were wrongly inside the Admin/PM group).
  - `seed-demo` also creates finance through the normal services: budget ₹45 L split (₹42.3 L), 4 vendors "(demo)",
    12 expenses (9 approved, 2 pending, 1 rejected), RCC 105 % over budget. Nothing back-dated.
  - No new migration in Module 8. Tests read PDFs back with pypdf (tests-only dependency).
  - `mobile/PLAN.md`: the original Expo plan; superseded by the Flutter app (see Mobile below).

- **Mobile app (Flutter)** – `mobile/README.md` (run steps), Flutter 3.50.3 at `D:\flutter`.
  - Material comes from `package:material_ui/material_ui.dart` (the `flutter/material.dart` import is deprecated).
  - `ApiClient`: server address typed on the login screen (`192.168.x.x:5000`, normalised), JWT refresh once on
    `TOKEN_EXPIRED`, clear NETWORK_ERROR text; tokens in `flutter_secure_storage`. Photos uploaded byte-for-byte
    (`image_picker`, no resize) so EXIF reaches the authenticity checks.
  - Worker: big-button home, project → area → stage → photo → send, My photos, My payments. Engineer/PM/Admin tabs:
    Projects, To review (approve/reject, optional stage update pre-filled from the AI, "verified" only PM/Admin),
    AI verification (previous + current → poll analysis 3 s, worker hint after 60 s). PM/Admin can clear/reject a
    suspicious photo in the authenticity card.
  - Android: `usesCleartextTraffic=true` (laptop backend has no HTTPS); backend must run `flask run --host 0.0.0.0`.
  - `android/gradle.properties`: `kotlin.incremental=false` (project on D:, pub cache on C: → "Could not close
    incremental caches"). First APK build ≈ 18 min (NDK/SDK downloads), later ≈ 9 min; APK ≈ 50 MB.
  - Web build: tokens in `shared_preferences` (secure storage needs HTTPS); `mobile/tool/serve_web.py` serves
    `build/web` on the Wi-Fi (port 5181) and forwards `/api` to 127.0.0.1:5000 for "Add to Home screen".
  - Tests: `test/fake_backend.dart` replays real reply shapes; tall test screen (`tall(tester)`).
  - Strata look (same as the website): `lib/ui/theme.dart` (`VN` tokens, stage colours, radii 3/6), `lib/ui/strata.dart`
    (`StrataMark`, `StatusMark`, `StageStrata`, `LevelLine`); `Pill` is now a square mark + words. Anek Latin bundled as
    static TTFs in `mobile/assets/fonts` (OFL, cut from the variable font with fontTools).

## Layout
```
backend/   app/ (__init__ create_app, config, extensions, errors, cli, models/, blueprints/, services/, schemas/, utils/)
           migrations/ (Alembic), tests/ (pytest), wsgi.py, .flaskenv
ai/        vastunetra_ai/ package (implemented from Module 4); requirements.txt installed separately
frontend/  src/ (api/, context/, components/, pages/, utils/, test/)
mobile/    Flutter app: lib/api (ApiClient, VastuApi), lib/screens, lib/ui, test/ (fake backend)
docs/      API.md, ARCHITECTURE.md, SETUP.md
uploads/   local image storage (git-ignored)
```

## Run commands (keep updated)
New computer: `setup.ps1` (venv, pip, npm, `.env` with typed passwords + SQLite, migrate, seed-admin, seed-demo,
ai-worker --once if AI installed; safe to re-run) then `start.ps1` (opens backend/AI worker/website windows).

All from the project root `D:\Vastunetra project` in PowerShell.

```powershell
# one-time setup
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
cd frontend; npm install; cd ..

# database (PostgreSQL must be running; DATABASE_URL set in .env; database 'vastunetra' created)
cd backend
flask db upgrade            # apply migrations
flask seed-admin            # first Admin from ADMIN_* in .env (safe to re-run)

# run backend  -> http://127.0.0.1:5000
flask run

# run frontend -> http://localhost:5173 (proxies /api to :5000)
cd ..\frontend; npm run dev

# tests (backend tests write uploads to a temp folder, never to uploads/)
cd backend;  python -m pytest          # backend
cd frontend; npm test                  # frontend
cd ai;       python -m pytest          # AI pipeline (real-model tests skip if models not downloaded)
cd mobile;   D:\flutter\bin\flutter.bat test   # mobile app

# AI (Module 4) one-time: CPU torch, AI libs, package, models (~1 GB)
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install -r ai/requirements.txt; pip install -e ai
python ai/scripts/download_models.py --all
# AI worker (3rd terminal; analyses stay "queued" without it)
cd backend; flask ai-worker            # or: flask ai-worker --once
# accuracy on labelled photos (my_photos/<stage>/*.jpg)
python ai/scripts/evaluate.py my_photos [--model siglip]
# authenticity checks on your own photos (ai/test_photos/real/*.jpg, optional ai_generated/)
python ai/scripts/authenticity_check.py ai/test_photos
# stage-delay notifications (also runs hourly inside flask ai-worker)
cd backend; flask check-delays
# demo data (DEMO_PASSWORD in .env; empty database) - see docs/DEMO.md
cd backend; flask seed-demo; flask ai-worker --once

# after changing models
cd backend; flask db migrate -m "describe change"; flask db upgrade
```

## Current state (update at the end of every module)
- Modules 1–8 complete: 257 backend, 111 frontend, 47 AI tests (3 use the real models), all passing.
- Migrations: `7767ed8b245d` (users, projects, areas, stages, members) → `d22fe4419971` (site_images, comparisons)
  → `ec11875e113a` (analysis_jobs, analysis_results) → `71e3bc16f2bb` (authenticity_reports, audit_log, job kinds,
  project coordinates, phash) → `93326a7bbf52` (notifications, stage dates, viewer images, audit refs)
  → `5cc0f1cd176b` (budget_lines, vendors, finance_transactions, labour_payments, finance notification kinds)
  → `a4f1c2d3e5b6` (users.theme).
  Autogenerate misses CHECK constraints – add them by hand.
  Note: Alembic autogenerate writes `Text()` for JSONB columns – change it to `sa.Text()`.
- Python 3.12 venv at `.venv`. PostgreSQL is **not yet installed** on the dev machine; tests use SQLite.
- AI installed: torch 2.15 CPU, transformers 5.27, OpenCV 5.1, scikit-image 0.26; models downloaded to `ai/models_cache`.
  transformers 5 has no `config._commit_hash` → revisions read from the cache's `refs/main` (`utils.model_revision`).
  Real pipeline ≈ 3 s/pair warm on the dev laptop.
- Authenticity checks ≈ 0.5 s (1 MP) – 1.1 s (12 MP) per photo. Real-photo test (14 Dec 2026, 5 demo photos × 6 edits): clone 5/5, reuse 5/5, Photoshop tag noticed, **splice
  and low-quality patch 0/5**, stripped EXIF → Authentic; AI detector 0.00 on all, **not tested on AI images**.
  Results in `docs/AI_PIPELINE.md` (Module 5 §5) and `docs/DEMO.md` Q17b.
- Mobile (Flutter) built: 22 tests (`flutter test`), `flutter analyze` clean. Flutter SDK at `D:\flutter` (not on PATH).
  Android Studio / SDK not installed yet → no APK built; web build checked against the real backend.
- **Dark / light mode** (PLAN_V2 feature A): `users.theme` (`system`|`light`|`dark`, migration `a4f1c2d3e5b6`),
  `PATCH /api/auth/me/preferences`. Website: `:root[data-theme="dark"]` token set in `styles.css`,
  `utils/theme.js` (localStorage `vn_theme` for first paint, `system` follows `prefers-color-scheme`),
  `components/ThemeSwitch.jsx` (Light/Dark/Auto in the sidebar; Workers get one big toggle), charts use CSS vars.
  App: `VNPalette.light/dark` in `ui/theme.dart`, `VN.*` colours are getters switched by `VN.useDark()`; `VN.night`
  stays dark in both modes (login band, Worker header); `MaterialApp` rebuilt with `ValueKey(dark)`;
  `Session.setTheme` (saved on the phone + account; kept on the phone if saving fails).
- **Ask VastuNetra** (English text chat, PLAN_TEXT_CHAT): `GET /api/assistant/status`, `POST /api/assistant/ask`.
  `services/assistant_nlu.py` (pure-Python TF-IDF over example questions + keyword rules + name matching, no model
  download; tests may inject `AI_ASSISTANT_FACTORY`), `services/assistant_service.py` (answers from the existing
  services as the user; fixed sentences + real values; read-only, nothing stored or audited; in-memory per-user rate
  limit). Website `components/AssistantPanel.jsx` (drawer from the sidebar / Worker bar), app
  `screens/assistant_screen.dart` (staff "Ask" tab, Worker big button). Hindi/Marathi, voice and Sarvam not approved.
- Assistant has 34 question types (list in `docs/API.md`); new ones need examples in `INTENT_EXAMPLES`, an
  `a_<intent>` method and a labelled test question.
- GPS rule (Dec 2026): `image_processing.has_location`; `/images/rules` returns `gps_required`; website upload pages
  show a note; app warns before sending (`lib/api/photo_location.dart`, own EXIF reader, null = can't tell → server
  decides) and asks for `ACCESS_MEDIA_LOCATION`. Android's gallery may still strip GPS – use the in-app camera.
  Test images get a GPS-only EXIF by default (`make_image(exif=False)` for none).
- Tests: 298 backend, 125 frontend, 36 mobile.
- `docs/PLAN_V2.md`: languages, vendor types and the AI assistant are planned, **not approved** – wait for the user.
- Next: faculty demo; mobile offline queue later – plan first, wait for approval.
