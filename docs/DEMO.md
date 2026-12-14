# VastuNetra – demo script and viva preparation

Demo length: about 10–12 minutes. Setup steps are in the [README](../README.md).
The figures below are what the real AI produced on the demo photos on the dev laptop (CPU); a fresh run gives the
same numbers.

## Before the demo (10 minutes earlier)
1. Fresh demo data (README → "Run it", step 3): `flask db upgrade`, `flask seed-admin`, `flask seed-demo`,
   `flask ai-worker --once`.
2. Start the 3 terminals: backend, **AI worker**, frontend. Open http://localhost:5173.
3. Use two browser windows (or a normal and a private window) so you can be logged in as two people at once.
4. Have `demo_photos\3-floor_slab_pour_roughened.jpg` ready for the live upload.
5. Backup: if the laptop is slow, the seeded results are already analysed, so steps 1–6 work without waiting for the AI.

## What is in the demo data
- Project **VastuNetra Demo House**, 2 site areas, each with the 8 stages and their weights (5/10/20/15/15/12/13/10).
- **Ground floor slab**: photo 1 (foundation done) → photo 2 (steel mesh laid for the slab), same spot, 2 days apart.
- **Kitchen walls**: photo 4 (block walls going up) → photo 5 (kitchen walls built), 5 days apart.
- Stage statuses as the site team reported them; excavation and foundation verified by the PM.
- Planned dates: the slab's RCC stage is **overdue** and the kitchen plastering has a **late start**.
- Photos: one real house in Thailand, 2011, CC BY-SA 3.0 ([credits](../demo_photos/CREDITS.md)).

---

## Demo script

### 1. Login and the dashboard (PM) – 1 min
Log in as **pm@demo.vastunetra.test**.
- Dashboard: 1 project, **4 photos waiting for review**, **4 authenticity flags**, **2 delayed stages**.
- Progress card: **Verified 15 %** vs **AI-estimated 56.8 %**, side by side and never mixed.
  *Say:* "Verified is what a PM signed off. The AI estimate comes from the photos and always shows its confidence.
  The lowest confidence here is 55 %, so the card says **Requires manual verification**."
- Menu: **Finance** (Module 7) – budget summary, expenses with receipts, approval queue, budget split, vendors; the
  Site Engineer sees *My expenses* + *Add expense*, the Worker a *My payments* button. No demo finance data: enter one
  expense live (Engineer), approve it (PM) and show the budget summary and the spend-vs-progress check (see `docs/FINANCE.md`).
- **Reports** opens a page that lists the planned features and says it is not built yet, with no fake numbers.

### 2. The AI comparison (the main part) – 3 min
Projects → VastuNetra Demo House → **Ground floor slab** → *Photos* → **Compare (slider / overlays)**.
- **Slider**: drag between previous (foundation) and current (steel mesh).
- **Change heatmap**: where the pixels changed, numbered regions.
- **Segmentation**: Mask2Former labels every pixel; the floor, the buildings behind and the two workers are each
  picked out.
- AI result: stage **Flooring, confidence 78 %**. *Say:* "The worker labelled this photo RCC/Structure. The AI
  says flooring, because a slab with mesh looks like a floor. That is why a person reviews it, and why the AI only
  suggests."
- The viewer says **"could not be aligned automatically (only 14 consistent matches, need 15)"**: the
  photographer stood in a different place. *Say:* "It doesn't pretend. Alignment failure lowers the confidence and
  is shown to the user."
- Show details: the confidence components, the progress table and the formula.
- **Kitchen walls**: **Brickwork, confidence 55 %**, below the 0.60 threshold, so it says **Requires manual
  verification**.

### 3. Authenticity check – 2 min
Click a photo → the photo panel → *Authenticity*: **Suspicious, score 51 %**.
- Open "Show all checks": **Capture vs upload time** fired: the photo was taken in 2011 and uploaded now.
  *Say:* "The check is right: these really are old photos. On a real site this catches someone re-using an old
  photo as today's progress."
- Other checks (ELA, noise, copy-move, reuse, AI-generated detector) ran and found nothing.
- Menu → **Authenticity Queue** → photo 2 → **Approve** with the note
  *"Public sample photo from 2011; the age is known."* (a note is required to reject, optional to approve).

### 4. Site review by the engineer – 2 min
Second window: log in as **engineer@demo.vastunetra.test**.
- **To Review** → photo 2 (RCC/Structure) → *Workflow*: Uploaded ✓ · AI analysis ✓ · Authenticity ✓ · Site review.
- AI suggestion: **Flooring → In progress**, confidence 78 %. Change it to **RCC/Structure → In progress**, because
  the engineer knows it is the slab. *Say:* "The AI suggests and a person decides. Both are written to the audit log."
- **Approve and update stage**.

### 5. Live upload by the worker – 2 min
Log in as **worker@demo.vastunetra.test** (or use the engineer window after logging out).
- The Worker sees a very simple screen: big buttons, only their own photos.
- **Upload photo** → Demo House → Ground floor slab → stage **RCC/Structure** →
  `3-floor_slab_pour_roughened.jpg` → Upload.
- The upload is paired automatically with photo 2 (the latest approved photo of that area).
- Within about 10–20 s the AI worker finishes: **Flooring, confidence 80 %**. Open the comparison: steel mesh →
  poured concrete, same spot.

### 6. Monitoring – 1.5 min
Back as PM:
- Project → **Progress** tab: Verified / Reported / AI-estimated for each area, with the formulas.
- **Schedule** tab: planned vs actual dates; **RCC/Structure overdue**, **Plastering not started, 2 days after the
  planned start**.
- Area **Timeline**: the photos in date order with stage, confidence and verdict, plus the stage changes.
- **Audit** tab: every step with who and when (upload, AI analysis, authenticity, approvals, stage changes).

### Closing line
"Seven of the eight modules are complete and tested: over 350 automated tests. Reports comes in Phase 2.
Every AI number has a confidence score, and nothing low-confidence is shown without 'Requires manual verification'."

---

## Troubleshooting during the demo
| Problem | Fix |
|---|---|
| Analysis stays "queued" | The AI worker terminal is not running: `cd backend; flask ai-worker`. |
| First analysis is slow | The models load once (10–20 s); later pairs take about 5 s on the CPU. |
| "The demo project already exists" | Use a fresh database (README → "Start again"). |
| Upload says duplicate | That exact photo was already uploaded (SHA-256 check): use a fresh database or another photo. |
| Login fails for demo users | `DEMO_PASSWORD` in `.env` must be the one that was set when `seed-demo` ran. |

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
- The demo seed creates photos and stage statuses only; every AI result comes from actually running the models.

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
- Then Phase 2: Reports; reversal entries for approved expenses.

**Q25. How did you test it?**
About 315 automated tests: 207 backend (pytest), 62 frontend (Vitest), 47 AI.
- **Backend tests** use stand-in AI engines so they're fast and repeatable.
- **AI tests** check each step on generated images.
- **Real models:** 3 AI tests use the real models.
- **Manual check:** the full demo flow was run end to end with the real models.
- **Authenticity on real photos:** 35 checks on real and edited photos (see Q17b).
