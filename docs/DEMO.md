# VastuNetra – faculty demo script and viva preparation

Demo length: about **15 minutes** (+ questions). Setup steps are in the [README](../README.md).
All figures below are what the real system produced on a freshly seeded database on the dev laptop (CPU); a fresh
run gives the same numbers.

## Before the demo (15 minutes earlier)
1. **Fresh demo data** (README → "Run it", step 3, on a new database):
   `flask db upgrade`, `flask seed-admin`, `flask seed-demo`, `flask ai-worker --once`.
   The first AI run loads the models (up to 3 minutes on a cold laptop), then 6 jobs finish in about a minute.
2. Start the 3 terminals: backend, **AI worker**, frontend (or `start.ps1`). Open http://localhost:5173.
3. Use two browser windows (a normal and a private window) so you can be logged in as two people at once. All
   tabs of one window share one login.
4. Photos must carry GPS (`GPS_REQUIRED`). Have `demo_photos\3-floor_slab_pour_roughened.jpg` ready to show the
   refusal, and take one site photo with your **phone camera, location on**, for the live upload (copy the original
   file to the laptop by USB or Google Drive – WhatsApp removes the location).
5. Download the three PDFs once beforehand (Reports page) as a backup in case the projector laptop is slow.
6. Keep `docs/ARCHITECTURE.md` open in VS Code (Mermaid preview) for the architecture question.

## What is in the demo data
- Project **Sai Residency - Demo G+1 House** (Pune, client "Kulkarni family (demo)"), budget **₹45,00,000**.
- Users: Priya Sharma (PM), Esha Patil (Site Engineer), Raju Kale (Worker), plus the Admin from `.env`.
- 4 site areas, each with the 8 stages and weights 5/10/20/15/15/12/13/10:
  - **Ground floor slab**: photo 1 (foundation done) → photo 2 (steel mesh laid), same spot, 2 days apart.
  - **Kitchen walls**: photo 4 (block walls going up) → photo 5 (walls built), 5 days apart.
  - **Staircase**, **Compound wall**: stage statuses only, no photos (so their AI estimate is honestly "–").
- Planned dates: the slab's RCC stage is **overdue**, the kitchen plastering has a **late start**.
- Finance: budget split by category and stage (₹42.3 L of ₹45 L allocated), 4 vendors marked "(demo)",
  12 expenses entered by the engineer and reviewed by the PM: **9 approved (₹4,65,500), 2 pending (₹68,500),
  1 rejected** (duplicate tanker bill). RCC/Structure is **105 % of its budget** → one over-budget alert.
- Nothing is back-dated: the "progress over time" chart starts today and grows as you approve things in the demo.
- Photos: one real house in Thailand, 2011, CC BY-SA 3.0 ([credits](../demo_photos/CREDITS.md)). The seed writes
  **no AI result**; every AI figure comes from running the models.

---

## Demo script

### 0. The problem and the architecture – 1 min
*Say:* "Construction progress is reported by people, and photos from site can be old, re-used or edited. VastuNetra
compares photos of the same area over time, recognises the stage with a confidence score, checks whether the photo
is genuine, and only lets a person change the official progress. Finance is tied to verified progress."
Show the diagram in `docs/ARCHITECTURE.md`: React → Flask API → PostgreSQL; a separate AI worker with local,
free, pretrained models.

### 1. Admin view – 1 min
Log in as the **Admin**.
- Dashboard: users by role, all projects, flagged photos, the **Spend vs budget by project** chart.
- *User Management*: roles, activate/deactivate, edit details. *Say:* "Public registration only creates Workers;
  the Admin gives roles. An admin cannot demote or deactivate themselves."

### 2. PM dashboard – 1.5 min
Log in (second window) as **pm@demo.vastunetra.test**.
- Tiles: 1 project, **4 photos waiting for review**, **4 authenticity flags**, **2 delayed stages**,
  **2 expenses to approve (₹68,500.00)**.
- Project card: **Verified 11.2 %**, **AI-estimated 56.8 %** with "Requires manual verification" (lowest confidence
  55 %, only 2 of 4 areas have an AI estimate), and the finance line **₹4,65,500 of ₹45,00,000 (10.3 %)**,
  "Spend in line", 1 budget alert.
  *Say:* "Verified is what the PM signed off, Reported is the site team's status, AI is what the photos show. We
  never mix them, and an area without photos is left out of the AI average, never counted as 0."

### 3. The AI comparison (the main part) – 3 min
*Quick way:* menu **AI Verification** → choose project, area and stage. The **previous image is taken from the
database** (the area's last approved photo – approve one in step 5 first); add only the **current** photo (with GPS)
→ **Run AI verification**. The same page shows the AI status, the detected stage with confidence, the progress
estimate, the before/after slider with heatmap, and the authenticity verdict of both photos.
*Say:* "Nobody can choose an old photo to compare with – the reference is always the last approved photo."
The detailed walk-through:

Projects → Sai Residency → **Ground floor slab** → *Photos* → **Compare (slider / overlays)**.
- **Slider** between previous (foundation) and current (steel mesh); **change heatmap** with numbered regions;
  **segmentation** (Mask2Former picks out floor, buildings, people).
- AI result: **Flooring, confidence 78 %**. *Say:* "The worker labelled it RCC/Structure; a slab with mesh looks like
  a floor to the AI. That is why a person decides."
- Alignment message "could not be aligned automatically (only 14 consistent matches, need 15)". *Say:* "It doesn't
  pretend; the confidence drops and the screen says so."
- *Show details*: the 6 confidence components, the progress table and formula.
- **Kitchen walls**: **Brickwork, 55 %** → below 0.60 → **Requires manual verification**.

### 4. Authenticity check – 1.5 min
Photo panel → *Authenticity*: **Suspicious, score 51 %**. "Show all checks": **capture vs upload time** fired (taken
2011, uploaded today). *Say:* "Correct: these really are old photos. On site this catches an old photo re-used as
today's progress." Authenticity Queue → photo 2 → **Approve** with the note *"Public sample photo from 2011."*

### 5. Site review by the engineer – 1.5 min
Log in as **engineer@demo.vastunetra.test**.
- Engineer dashboard: review queue, **My areas** (current stage per area), recent uploads.
- **To Review** → photo 2 → workflow Uploaded ✓ · AI ✓ · Authenticity ✓ · Site review. AI suggests **Flooring →
  In progress**; change it to **RCC/Structure → In progress**, **Approve and update stage**.
  *Say:* "The AI suggests, a person decides; both go into the append-only audit log."

### 6. Live upload by the worker – 1.5 min
Log in as **worker@demo.vastunetra.test**: three big buttons only (Upload photo, My photos, My payments).
- **Upload photo** → Sai Residency → Ground floor slab → RCC/Structure → `3-floor_slab_pour_roughened.jpg`.
  It is **refused**: "This photo has no location (GPS)…" – downloaded photos have no GPS, so they cannot be passed
  off as site photos. *Say:* "Every site photo must say where it was taken."
- Upload your own phone photo (location on) instead: it is accepted and paired with the last approved photo; the AI
  result follows in about 10–20 s. (To show the original slab result instead, set `REQUIRE_PHOTO_GPS=false` in
  `.env` and restart the backend.)
- **My payments**: Raju's labour payments (approved and pending) – workers see only their own money.

### 7. Finance – 2 min
As the engineer: *Finance → Add expense* (e.g. "Binding wire, 25 kg", Material, RCC/Structure, ₹2,000, receipt
photo optional). As the PM: *Approvals* → approve it (a PM cannot approve their own entry; a reject needs a note).
- *Budget summary*: budget vs actual by category and stage, **RCC/Structure over budget (105 %)**, pending amounts.
- **Spend vs progress**: "10.3 % spent and 11.2 % verified – in line". *Say:* "If spending runs 20 points ahead of
  verified progress the system warns the PM. It uses verified progress only, never the AI estimate."
- *Transactions* → **Export Excel**: exact amounts with ₹ formatting, filters kept.

### 8. Reports and charts – 2 min
As the PM: menu **Reports**.
- Charts: **progress over time** (today's point now includes the stage the engineer just changed), **stage
  completion** across areas, **budget vs actual**, **spending by category / month**, **authenticity results**.
- Download the **Project progress PDF**: summary with confidence and "Requires manual verification", stage tables
  with delays, and per area the before/after photos, heatmap, AI stage + confidence and authenticity verdicts.
- **Verification audit PDF**: who verified what and when, every authenticity decision, the full audit trail.
- **Finance PDF**: budget vs actual, alerts, all transactions.
  *Say:* "Every number in a report is read from the database when you click; nothing is typed in by hand."

### 9. Monitoring – 1 min
Project → **Progress** tab (formulas), **Schedule** tab (RCC overdue, plastering late start), area **Timeline**,
**Audit** tab (every step with who and when). Narrow the browser window: the layout switches to the phone view.

### 10. Mobile app (optional) – 2 min
Phone and laptop on the same Wi-Fi; backend started with `flask run --host 0.0.0.0` (see `mobile/README.md`).
- Log in on the phone as the **demo Worker** → three big buttons → **Take photo** → area → stage → camera → **Send**.
  Show that the photo appears in the website's *To Review* list straight away (same backend, same database).
- Log in as the **demo Engineer** → *To review* → open the Kitchen walls pair: before/after slider, **55 %** with
  "Requires manual verification", authenticity reasons; approve is blocked while the PM authenticity check is pending.
- *AI verification* tab: the previous photo comes from the database; take the current photo with the camera
  (no gallery) → the real AI result on the phone.

### 11. Ask VastuNetra – the chat assistant – 2 min
Website: **Ask VastuNetra** button at the bottom of the sidebar (phone app: **Ask** tab; Worker: big button).
Ask these in order, logged in as the **demo PM** (answers are the live demo figures):
1. **"What can I ask?"** – the list for this role (34 question types in total; Workers 17, Engineers 26).
2. **"Project progress"** – verified 11.2 %, reported 25.6 %, AI estimate 56.8 % with **"Requires manual
   verification"** (lowest confidence 55 %). Point at *Understood:* and *From:* under the answer.
3. **"What stage is kitchen walls at?"** then **"and the staircase?"** – the follow-up keeps the question.
4. **"How much was spent on RCC?"** – ₹3,05,000 of ₹2,90,000 (105.2 %), over budget – same figure as Finance.
5. **"Why was a photo marked suspicious?"** – the real reasons from the authenticity checks.
6. **"Spending by vendor"** or **"What is due this week?"** (the second depends on the demo date).
7. **"Approve all expenses"** – it only lists the 2 expenses waiting for approval; it cannot approve anything
   (read-only – approving stays a button on the Finance page).
8. Log in as the **demo Engineer** and ask **"What is the budget?"** – refused: same permissions as the pages.
Optional: on the phone, use the keyboard's 🎤 button to speak a question into the Ask box (Android voice typing).

### Closing line
"All eight modules are complete and tested – about 490 automated tests across backend, frontend, AI and the mobile app. Every AI
number carries a confidence score, nothing low-confidence is shown without 'Requires manual verification', and only
people change the official progress. Next would be the offline upload queue for the mobile app and measuring
accuracy on labelled Indian site photos."

---

## Troubleshooting during the demo
| Problem | Fix |
|---|---|
| Analysis stays "queued" | The AI worker terminal is not running: `cd backend; flask ai-worker`. |
| First analysis is slow | The models load once (up to 3 min cold); later pairs take about 5 s on the CPU. |
| "The demo project already exists" | Use a fresh database (README → "Start again"). |
| Upload says duplicate | That exact photo was already uploaded (SHA-256 check): use a fresh database or another photo. |
| Login fails for demo users | `DEMO_PASSWORD` in `.env` must be the one that was set when `seed-demo` ran. |
| A window suddenly shows another user | Both windows share one login unless one is a private window. |
| PDF download fails | Check the backend terminal; the Reports page shows the server's message. Use the backup PDFs. |

---

## Likely viva questions (AI pipeline)

**Q1. Did you train a model?**
No. We use pretrained models with local inference only: Mask2Former for segmentation, CLIP for stage
recognition (zero-shot), and a published AI-image detector. Training needs thousands of labelled site photos, which
we don't have. Zero-shot means CLIP compares the photo with text descriptions of each stage.

**Q2. How does zero-shot stage classification work?**
CLIP embeds images and text in the same vector space. Each stage has 3–4 descriptions × 3 templates (for example
"a construction site photo of a bare unplastered red brick wall with mortar joints"), averaged into one text
embedding. The photo is scored as a whole image (weight 0.5) and as wall (0.3) and floor (0.2) crops from the
segmentation. There is a 9th class, `not_construction`, so unrelated photos aren't forced into a stage.

**Q3. Why Mask2Former and not SegFormer?**
SegFormer is faster, but NVIDIA's licence is non-commercial, which is a problem for a sponsored project.
Mask2Former (Swin-tiny, ADE20K) is MIT-licensed, about 47.7 mIoU, and labels wall, floor, ceiling, door, window,
column and more.

**Q4. How do you compare two photos taken at different times?**
1. Lighting normalisation (CLAHE on the L channel).
2. Alignment: ORB keypoints, Lowe ratio test, RANSAC homography; the previous photo is warped onto the current one.
3. Change map: half structural (1 − SSIM) and half colour distance in LAB.
4. Threshold (Otsu, at least 0.20), morphology, connected components → change regions.
5. For each surface, colour and LBP texture are compared ("the wall became smoother").

**Q5. What happens when alignment fails, like in the demo?**
It fails if there are fewer than 12 good matches, fewer than 15 RANSAC inliers, an implausible scale, or under
40 % overlap. Then the previous photo is only resized, the pixel change is marked approximate, the alignment part
of the confidence drops to 0.2, and the viewer says so. We never pretend the photos are aligned.

**Q6. How is the confidence computed? Is 78 % a probability?**
It is a weighted geometric mean of 6 parts:

| Part | Weight |
|---|---|
| Classification (top probability + margin) | 0.35 |
| View agreement | 0.15 |
| Previous photo's classification | 0.10 |
| Alignment | 0.10 |
| Image quality | 0.15 |
| Stage consistency | 0.15 |

The geometric mean means one weak part pulls the total down. It is **not** a calibrated probability: 0.78 doesn't
mean "78 % chance of being right". Calibrating it needs labelled data (isotonic regression is future work).

**Q7. Why is the threshold 0.60?**
It's a documented starting value (`AI_CONFIDENCE_THRESHOLD`). `ai/scripts/evaluate.py` produces a table of accuracy
versus threshold on labelled photos, and the threshold should be tuned from that. Below the threshold, or when no
stage is recognised, or when the stage went backwards, the result says "Requires manual verification".

**Q8. How do you get a progress percentage from one photo?**
The detected stage gets factor 0.5, stages before it 1.0 and stages after it 0, each times the area's planned
weights. Example: plastering detected = 5 + 10 + 20 + 15 + 15 × 0.5 = 57.5 %. It's the same factor scheme as the
manual progress, so the figures are comparable, but it is stored separately and labelled `ai_estimate`.

**Q9. Why show Verified, Reported and AI-estimated separately?**
They mean different things: signed off by the PM, reported by the site team, and seen in photos. Mixing them would
hide disagreements, and the disagreement is exactly what a PM wants to see. Areas without an AI estimate are left
out of the AI average, never counted as 0.

**Q10. Can the AI change a stage status?**
No. It only pre-fills a suggestion in the site review form. An engineer or PM confirms or changes it, and both the
suggestion and the decision go to the audit log. Only a PM or Admin can mark a stage "verified".

**Q11. How accurate is it?**
We have not measured it on Indian site photos yet. That needs a labelled set (`my_photos/<stage>/*.jpg`) and
`python ai/scripts/evaluate.py my_photos`, which gives accuracy, F1 and a confusion matrix. The expected
confusions are between neighbouring stages: plastered vs painted walls, foundation vs excavation, and, as in the
demo, a floor slab read as flooring.

**Q12. How do you detect a manipulated photo?**
Thirteen checks ("signals") in five families:
- **Metadata:** editing-software tag, modified after capture, EXIF-thumbnail mismatch, capture–upload gap, GPS
  far from the site, AI-generator marks.
- **Pixel forensics:** Error Level Analysis, noise inconsistency, JPEG grid shift.
- **Copy-move:** SIFT self-matching with RANSAC.
- **Reuse:** perceptual hash plus camera-noise correlation.
- **AI-generated:** a ViT detector.

No single check decides.

**Q13. How are the signals combined into a verdict?**
- **Combining:** a noisy-OR: suspicion = 1 − Π(1 − weight × strength) over the signals that fired.
- **Likely manipulated** needs suspicion ≥ 0.70 *and* either a decisive signal or two families agreeing.
- **Suspicious:** suspicion ≥ 0.35, or anything fired except "missing EXIF".
- **Authentic** means *nothing was found* with at least 80 % coverage, not proof.
- Every non-authentic photo goes to a person.

**Q14. Why were all the demo photos "Suspicious"?**
The capture–upload gap check fired: they were taken in 2011 and uploaded now. That's correct behaviour. On site it
catches an old photo being passed off as today's progress. The PM can accept it with a note, as in the demo.

**Q15. What is Error Level Analysis?**
Re-save the JPEG at quality 90 and look at the difference. A pasted region often has a different compression
history, so its error level stands out. We look for higher *and* lower error, and normalise by local detail so
edges and texture don't trigger it alone.

**Q16. How do you detect AI-generated images? Is it reliable?**
We use the Community Forensics ViT detector (Park & Owens, CVPR 2025, trained on images from 4,803 generators,
MIT licence), pinned to an exact revision. It is **not** reliable alone: it weakens with WhatsApp compression, new
generators or partial edits. That's why it has weight 0.7, can never decide alone, and reports an error (never a
guess) if it can't load.

**Q17. What about WhatsApp photos without EXIF?**
"Missing EXIF" is deliberately weak (weight 0.15) and can't make a photo suspicious on its own, because messaging
apps strip EXIF from genuine photos. The downside, seen in our test: stripping the metadata also removes the
"photo is old" evidence, so an old photo forwarded through WhatsApp passes as Authentic.

**Q17b. Did you test the authenticity check on real photos? What were the results?**
Yes, on the 5 real demo photos plus 6 edited copies of each (35 checks, `ai/scripts/authenticity_check.py`):

| Fake | Result |
|---|---|
| Area cloned inside the photo | Caught 5/5 (Likely manipulated) |
| Old photo resized and re-used | Caught 5/5 (Likely manipulated) |
| Photoshop tag | Noticed 5/5, score 51 % → 26 %, label stays Suspicious |
| Patch pasted from another photo | **Missed 0/5** |
| Low-quality patch pasted in | **Missed 0/5** |
| Metadata removed | Authentic (by design, see Q17) |

The AI detector gave 0 % on all of them (correct, they are real), but it has **not** been tested on AI-generated
images yet. *Say:* "Copy-move and re-use detection work. Spliced patches are our known gap: on real camera photos
the ELA and noise differences are too small. It's a small test, five photos from one camera, so it's not an
accuracy figure." Details: `docs/AI_PIPELINE.md`, Module 5, section 5.

**Q18. How do you stop the same photo being uploaded twice?**
- **Exact copies:** rejected at upload by SHA-256.
- **Near copies** (resized or re-saved): found by a 64-bit DCT perceptual hash.
- **Copy or new photo?** For close matches the camera-noise residuals are correlated: the same capture means a
  copy; different noise means a new photo of an unchanged view.

**Q19. Why no paid AI APIs?**
It's a project rule. A local CPU pipeline costs nothing per photo, works offline, and keeps site photos private. It
runs in about 5 s per pair and 0.5–1 s for the authenticity check on a laptop.

**Q20. Why a separate AI worker process?**
Analysis takes seconds, so the upload must not wait. Jobs go into a database queue (`analysis_jobs`) and
`flask ai-worker` processes them. We use no Redis or Celery because the dev machine runs Windows. A failed job
leaves no fake result: the comparison is marked failed and can be re-run.

**Q21. What does "never fabricate AI results" mean in your code?**
- No random or placeholder numbers.
- If a model can't load, the result is an error, not a guess.
- If there's no analysed photo, the UI shows "–" with a reason, not 0.
- The demo seed creates photos, stage statuses and finance entries only; every AI result comes from actually running the models.
- Charts with no data show an empty message with the reason; the progress history is never back-filled.

**Q22. How is the work audited?**
`audit_log` is append-only: the database layer refuses updates and deletes. Every upload, analysis,
authenticity decision, approval and stage change is logged with the user (or "System (AI worker)") and the time.

**Q23. What are the main limitations?**
- Zero-shot accuracy is unmeasured on Indian sites.
- One stage per photo.
- Confidence isn't calibrated.
- Alignment needs a similar viewpoint.
- Lighting and debris cause false changes.
- It runs on the CPU, so it's not real-time.
- Authenticity checks give evidence, not proof. Spliced patches were missed on real photos (0/5), and the
  AI-image detector is untested on AI-generated construction images.

**Q24. What would you improve next?**
- A small linear classifier on CLIP features trained with labelled site photos (no full training), usually a big
  accuracy gain.
- Confidence calibration.
- Several photos per area per visit.
- Per-wall stage detection.
- An offline upload queue and push notifications for the Flutter app (`mobile/`).
- Reversal entries for approved expenses; PDF fonts with the ₹ sign.

**Q25. How did you test it?**
385 automated tests: 248 backend (pytest), 90 frontend (Vitest + Testing Library), 47 AI.
- **Backend tests** use an in-memory SQLite database and stand-in AI engines, so they are fast and repeatable;
  they cover every role on every endpoint (including 404 for non-members), money rounding, PDF contents (read back
  with pypdf) and Excel cell formats.
- **AI tests** check each step on generated images; 3 use the real models.
- **Manual check:** the full demo flow was run end to end with the real models, at desktop and phone width.
- **Authenticity on real photos:** 35 checks on real and edited photos (see Q17b).

## Likely viva questions (system, finance, reports)

**Q26. Explain the architecture.**
Three layers in the backend: blueprints (HTTP, JWT, role checks) → services (business rules) → SQLAlchemy models,
with marshmallow schemas for validation. The AI runs in a separate worker process fed by a database job queue, so
uploads stay fast. The React app talks only to the JSON API; the Flutter mobile app reuses the same API. Diagram:
`docs/ARCHITECTURE.md`.

**Q27. How does login and role-based access work?**
JWT access token (15 min) + refresh token (7 days); logout puts the token id in a blocklist; a deactivated user's
tokens stop working immediately. Two levels of roles: the system role (Admin, PM, Site Engineer, Worker) and the
role inside each project; the effective role is the lower of the two. Non-members get **404**, not 403, so they
cannot even learn that a project exists.

**Q28. Why PostgreSQL and how do you change the schema?**
Relational data with strong constraints (unique keys, CHECK constraints, foreign keys, exact NUMERIC money) and JSONB
for AI details. Schema changes go through Alembic migrations (6 so far); tests use SQLite in memory.

**Q29. How is money handled without rounding errors?**
`NUMERIC(14,2)` in the database, Python `Decimal` for every sum, strings in the API (`"18500.00"`). The labour amount
is computed on the server (days × rate). Excel export keeps exact numbers with a ₹ format.

**Q30. How do you stop fraud in expenses?**
Every expense is entered by one person and approved by another (no self-approval except Admin); once reviewed it is
locked; rejections need a note; receipts are content-checked; every action is in the append-only audit log; and the
spend-vs-progress check warns when money runs ahead of verified work.

**Q31. Why compare spending with *verified* progress and not the AI estimate?**
Money decisions should rest on what a responsible person has signed off. The AI estimate is uncertain (confidence,
unmeasured accuracy) and is shown next to it, never used for the check.

**Q32. How is the "progress over time" chart built? Do you store snapshots?**
No snapshots. Every stage change is written to the audit log with its time; the chart replays those events day by
day from the area's creation, plus AI results by their date. If the replay does not reach today's real values (for
example changes made before the audit log existed), the chart says the history is incomplete instead of inventing
points.

**Q33. How are the PDF reports generated? Can they be faked?**
With reportlab, in Python, from the same services the screens use, at the moment of download; the footer shows who
generated it and when. Access rules are the same as on screen (finance PDF only for Admin/PM). A PDF can of course
be edited after download – the source of truth is the database and its audit log, which can be regenerated at any
time.

**Q34. What did you do for security?**
Passwords hashed with bcrypt; secrets only in `.env` (never in git); JWT with revocation; role checks on every
route; files served only through authenticated endpoints (no public upload folder) with `private` cache headers;
upload validation by real content (not the file name), size and pixel limits; path-traversal-safe storage keys;
one JSON error format that never leaks stack traces.

**Q35. Why is the Worker screen so simple?**
Workers on site use a phone, often with little time and in sunlight. They need three things: upload a photo, see
their photos, see their payments. Big buttons and no menus reduce mistakes; they also see only their own photos.

**Q36. How would this scale to many projects?**
The API is stateless (JWT), so several API servers can run behind a load balancer; the AI worker can run several
copies (jobs are claimed one at a time from the queue) or move to a GPU machine; files can move to cloud storage by
adding one `StorageService` class; PostgreSQL handles the data volume of a construction company easily.

---

## Likely viva questions (Ask VastuNetra chat assistant)

**Q37. Is this ChatGPT? Which AI model does it use?**
No large language model and no online API. A small, fully local matcher (TF-IDF over written example questions
plus keyword rules) decides which of 34 question types was asked; it needs no download and answers in well under a
second on the laptop. The project rule is "no paid AI APIs, local inference only".

**Q38. How do you stop it from inventing numbers?**
It never writes facts itself. Every answer is a fixed sentence filled with values from the same services the pages
use (progress roll-up, finance summary, review inbox …). Each answer shows *Understood:* (what it matched) and
*From:* (where the numbers came from). If it is unsure it asks "Did you mean …?"; if it does not understand it says
so and shows suggestions.

**Q39. Can a Worker get finance data by asking the chatbot?**
No. Questions run as the logged-in user through the same permission checks as the website: Workers only get their
own photos and payments, budgets only go to the project's PM or Admin, and projects you are not a member of are
never named. Tests ask every question type as every role and check that nothing leaks.

**Q40. Can it change anything, e.g. approve an expense?**
No – it is read-only by design. A test asks "approve all expenses", "mark every stage verified" and "delete the
project" as every role and checks that no row in the database changed. Questions are not stored.

**Q41. How accurate is it?**
On our labelled test set of 82 English questions (two per question type, including typos such as "progres of the
projct") it chooses the right question type for all 82. That is our own test set, so the honest next step is
questions typed by new users. Unclear questions get "Did you mean …?" instead of a guess.

**Q42. What about Hindi, Marathi and voice?**
Planned, not built: `docs/PLAN_TEXT_CHAT.md` (languages) and `docs/PLAN_ASSISTANT.md` (voice and a hands-free call
mode with local speech models). Today a worker can already speak a question with the phone keyboard's microphone.
A real phone-call bot would need a paid telephony service and an online server – listed as future scope.

