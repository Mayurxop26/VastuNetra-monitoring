# Module 6 – Construction progress monitoring

Connects the AI results (Module 4) and the authenticity checks (Module 5) to the real site workflow.
Code: `backend/app/services/workflow_service.py`, `progress_service.py`, `notification_service.py`,
`project_service.py` (stage dates, delays); `backend/app/blueprints/workflow.py`; React pages listed at the end.

## 1. Photo workflow

```
upload ──► AI analysis ──► authenticity check ──► [authenticity review: Admin/PM] ──► site review ──► approved / rejected
 (worker)   (ai-worker)      (ai-worker)            only if verdict ≠ authentic        (Engineer/PM/Admin)   └─► stage status update
```

The step a photo is at is **worked out from existing rows** (jobs, results, reports, image status), never
stored, so it cannot disagree with them:

| Step | When |
|---|---|
| `approved` / `rejected` | image status `approved` / `flagged` |
| `authenticity_review` | the latest authenticity report waits for an Admin/PM decision |
| `ai_analysis` | the AI job of the photo's comparison is queued or running |
| `authenticity_check` | the authenticity job is queued or running |
| `site_review` | otherwise. A **failed** or **not applicable** AI analysis (no earlier photo) does not block review – the reviewer decides by eye. |

### Site review (effective Site Engineer, PM or Admin)
* Approve or reject. **Reject needs a reason**; it flags the photo (never used as a baseline) and notifies the uploader.
* Approving is **blocked while an authenticity review is pending** (`409 AUTHENTICITY_REVIEW_PENDING`).
* Already decided photos return `409 ALREADY_REVIEWED`; a reviewer can still change the decision with the Module 3
  status endpoint (also logged).
* On approval the reviewer **may** update one stage. The form is pre-filled with the **AI suggestion**:
  the stage the AI detected in the photo → `in_progress` if that stage has not started, otherwise "no change".
  The suggestion carries its confidence and "Requires manual verification" when low, and warns when the uploader's
  label differs. **The AI never changes a stage by itself** – a person confirms or changes the suggestion.
* Engineers can set statuses up to `completed`; only PM/Admin can set or remove `verified` (Module 2 rule).
* Approval and stage change are one transaction: if the stage change is refused, the photo is not approved either.

### Audit trail ("log every step with user and time")
All entries go to the append-only `audit_log` (Module 5) with actor (null = system/AI worker) and time.
Module 6 adds `area_id` and `image_id` columns so a photo's history and an area's timeline can be read back.

| Action | Written by |
|---|---|
| `image.uploaded` | upload (one per photo) |
| `analysis.completed` / `analysis.failed` | AI worker (system) |
| `authenticity.report_created`, `authenticity.check_requested`, `authenticity.review_approved/rejected` | Module 5 |
| `image.approved` / `image.flagged` | site review (`via: site_review`, with the AI suggestion) or status screen |
| `stage.status_changed` | photo review (`via: photo_review`, `image_id`, `followed_ai_suggestion`) or stage screen |
| `stage.plan_changed` | PM editing planned dates (before/after) |

Workers see their own photo's history without the details of which authenticity checks fired.

## 2. Progress roll-up: stage → area → project

Three figures, **always shown separately and never mixed**:

| Figure | Area % | Meaning |
|---|---|---|
| **Verified %** | Σ weight of stages with status `verified` | signed off by an Admin/PM |
| **Reported %** | Σ weight × factor (not_started 0, in_progress 0.5, completed 1, verified 1) | stage status set by the site team (Module 2) |
| **AI-estimated %** | latest AI result of the area whose current photo was **not rejected**: stages before the detected stage 1.0, detected 0.5, later 0, × planned weights (Module 4) | from photos, with its confidence |

* Project % = mean of its areas (each area counts the same).
* AI: areas **without** an estimate (no analysed photo, or the latest photo shows no recognised stage) are left out
  of the project mean and listed as "not estimated" with the reason – **never counted as 0**. The project figure
  says "AI estimate covers *n* of *m* areas", gives the lowest confidence, and carries
  **"Requires manual verification"** when any area is low-confidence or not all areas are covered.
* The "latest" AI result is the one whose current photo was uploaded last; a rejected photo's result is skipped.

## 3. Area timeline
Photos of one area in date order, each with the uploader's stage label, the AI-detected stage and confidence,
the authenticity verdict and the workflow step; stage status changes are listed in between.
Date used: the camera's **capture time from EXIF** when present (camera local time), otherwise the **upload time
converted to site time** (`SITE_UTC_OFFSET`, default `+05:30`). Each entry says which (`captured` / `uploaded`).
Workers see only their own photos.

## 4. Comparison viewer
Side by side, or a before/after **slider** (drag with mouse or finger; the range input below works with the
keyboard). Overlay toggles on the current photo:
* **Change heatmap** (Module 4).
* **Segmentation** – the surface groups Mask2Former found (wall, floor, ceiling, …), fixed colours with a legend.

The slider uses the previous photo **warped onto the current photo's frame** by the Module 4 alignment, so the
two line up. Both viewer images are saved by the AI worker at analysis time (`…-aligned.jpg`,
`…-segmentation.png`). Results analysed before Module 6 do not have them: the viewer says so and uses the
unaligned photos; re-running the analysis creates them. When alignment failed, the previous photo is only resized
and the viewer says so.

## 5. Planned vs actual dates, delays
* **Planned** start/end per stage: optional, entered by a PM/Admin (`planned_end ≥ planned_start`).
* **Actual** dates are recorded automatically (site local date):
  first move away from `not_started` → `actual_start`; move to `completed`/`verified` → `actual_end`;
  moving back clears what no longer holds (back to `in_progress` clears `actual_end`; to `not_started` clears both).

| Delay state | Rule (today = site date) | Flagged |
|---|---|---|
| `no_plan` | no planned dates | never |
| `late_start` | not started and today > planned start | ✔ |
| `overdue` | not finished and today > planned end | ✔ |
| `completed_late` | finished and actual end > planned end | ✔ (history, no notification) |
| `completed_on_time` / `on_track` | otherwise | – |

## 6. Notifications (in-app only)

| Event | Recipients |
|---|---|
| `upload_to_review` – new upload | Engineers and PMs of the project, not the uploader |
| `suspicious_image` – authenticity verdict ≠ authentic | PMs of the project |
| `stage_delayed` – late start or overdue | PMs and Engineers of the project |
| `photo_rejected` | the uploader (site review or authenticity review) |

* Admins are never project members, so they get a notification only when the project has **nobody else who could
  act** (no active PM for `suspicious_image`; no Engineer/PM for the others). Inactive users get nothing.
* Each event has a dedupe key; nobody is notified twice about the same thing. Delay notifications are keyed by
  stage, delay type and planned date, so changing the plan re-arms them.
* Delay check: the AI worker runs it every `DELAY_CHECK_INTERVAL_MINUTES` (60); `flask check-delays` runs it once
  (e.g. from Windows Task Scheduler). Safe to run repeatedly.
* The bell was removed from the menu; notifications are still created and available through the API.

## 7. Role views

| Role | Sees |
|---|---|
| Worker | Upload, **My photos** (status of own uploads, rejection reason). **Only their own photos** everywhere: other photos, comparisons and results return 404; the upload page says a baseline exists (stage, date) without showing it. |
| Site Engineer | **To Review** inbox, **AI Verification** page, photo workflow + site review, timelines, comparison viewer, progress, schedule (read-only). |
| Project Manager / Admin | All of the above, plus the authenticity queue, verifying stages, planned dates, audit log. |

**AI Verification page** (`/ai-verification`, Site Engineer / PM / Admin): choose project, area and stage, add a
previous **and** a current image, click *Run AI verification*. The pair goes through the normal upload
(`POST /areas/<id>/images`: same checks, audit log, duplicate rule, review flow), then the page polls
`GET /comparisons/<id>/analysis` every 3 s and shows, on one page: upload → AI status, the detected stage with its
confidence ("Requires manual verification" when low), the AI progress estimate, the before/after viewer with
heatmap and segmentation, and the authenticity verdict of both photos. After a minute in the queue it says the AI
worker may not be running. No new endpoint; nothing is shown that the AI worker did not produce.

React: `pages/images/AiVerificationPage`, `pages/review/ReviewInboxPage`, `pages/images/AreaTimelinePage`, `pages/images/MySubmissionsPage`,
`pages/projects/ProgressPanel`, `SchedulePanel`, `components/WorkflowPanel`, `ComparisonViewer`, `NotificationBell`.

## 8. Limitations
* The AI estimate describes **what the camera saw** in the latest photo, not the whole area, and inherits the
  Module 4 limits (zero-shot stage classification, rule-based confidence).
* Actual dates are the dates a person changed the status in the app, not necessarily when work happened.
* Notifications are polled (every 60 s), not pushed; no e-mail or SMS.
* The inbox computes each open photo's step on request; fine for project-sized queues (hundreds), not for tens of
  thousands of open photos.
* `SITE_UTC_OFFSET` is one fixed offset for all projects (no DST; fine for India).
