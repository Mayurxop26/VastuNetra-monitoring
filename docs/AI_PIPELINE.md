# VastuNetra – AI Progress Detection Pipeline (Module 4)

This document explains how the AI part of VastuNetra works, why each step was chosen,
and – just as important – **what it cannot do**. It is written to be defended in a viva.

> Ground rules that the code enforces
> 1. **No fabricated results.** Every number comes from a measurement on the photos or from a
>    pretrained model's output. Failed analyses are stored as `failed` with the error and **no result**.
> 2. **Every result has a confidence score.** Below the threshold (default 0.60) the result is marked
>    `needs_manual_review = true` and shows **"Requires manual verification"**.
> 3. **The AI only suggests.** It never changes the manually reported stage statuses of Module 2.
>    Its progress is stored separately and labelled `progress_source: "ai_estimate"`.

---

## 1. Overview

```
 previous photo ─┐
                 ├─► 1 preprocess ─► 2 align (ORB+RANSAC) ─► 3 segment (Mask2Former)
 current photo  ─┘                                              │
                                                                ▼
            7 confidence ◄─ 6 progress ◄─ 5 classify stage (CLIP) ◄─ 4 compare (SSIM, colour, texture)
                 │                                                        │
                 ▼                                                        ▼
         AnalysisResult row  ◄──────────────── heatmap PNG ◄──────────────┘
```

| Step | Code (`ai/vastunetra_ai/`) | Uses a pretrained model? |
|---|---|---|
| 1 Preprocess | `preprocess.py` | no (Pillow, OpenCV) |
| 2 Align | `align.py` | no (OpenCV ORB + RANSAC) |
| 3 Segment | `segment.py` | **yes** – Mask2Former (ADE20K) |
| 4 Compare + heatmap | `compare.py`, `heatmap.py` | no (scikit-image SSIM, LBP; OpenCV) |
| 5 Classify stage | `classify.py`, `stages.py` | **yes** – CLIP zero-shot |
| 6 Progress | `progress.py` | no (planned weights from Module 2) |
| 7 Confidence | `confidence.py` | no (rule-based combination) |
| Orchestration | `pipeline.py`, `registry.py` | – |

The package is plain Python (no Flask). The backend worker (`flask ai-worker`) calls it.

## 2. Models (all local, CPU, free)

| Role | Model | Licence | Why |
|---|---|---|---|
| Segmentation | `facebook/mask2former-swin-tiny-ade-semantic` | MIT | Trained on ADE20K (150 classes incl. *wall, floor, ceiling, window, door, column, stairs, earth*). Strong accuracy (~47.7 mIoU) for its size; safe licence for a sponsored project. |
| Stage classifier (default) | `openai/clip-vit-base-patch32` | MIT | Zero-shot: compares the image with **text descriptions** of each stage, so no training data is needed. Well documented. |
| Stage classifier (alternative) | `google/siglip-base-patch16-224` | Apache-2.0 | Often better zero-shot accuracy. Selected with `AI_CLASSIFIER_MODEL` or `evaluate.py --model siglip`. |

Rejected: **SegFormer-ADE** (fastest, but NVIDIA's licence is non-commercial), **UPerNet-ConvNeXt** (similar accuracy to Mask2Former but slower on CPU).

No model is trained or fine-tuned in this module. Exact model revisions are saved with every result (`model_versions`).

**Load warning you will see:** transformers reports `swin.layernorm` of Mask2Former as *MISSING / newly
initialized*. This was checked: the Swin backbone builds its feature maps from the per-stage
`hidden_states_norms`, so that final layer's output is discarded. Scrambling its weights gives a
bit-for-bit identical segmentation, so the warning does not affect results.

**Measured speed (dev laptop, CPU):** about 3 s per photo pair once the models are loaded
(segmentation ~2.6 s for two photos, CLIP ~0.3 s, alignment+comparison ~0.3 s). The first analysis
after the worker starts takes longer (one-off start-up costs); loading the models takes ~10–20 s.

## 3. Step by step

### 3.1 Preprocess
* Decode, apply EXIF orientation, flatten transparency.
* Resize so the long side ≤ 1024 px (speed; the stored original is untouched).
* **Lighting normalisation:** CLAHE on the L channel of LAB – reduces the effect of different
  times of day between visits.
* **Quality:** blur = variance of the Laplacian (score = var/150, capped at 1); exposure = share of
  nearly-black/white pixels (score = 1 − 2×share). `quality = blur × exposure`.

### 3.2 Align (previous → current)
* ORB keypoints (up to 5000) on both lighting-normalised images, brute-force Hamming matching,
  Lowe ratio test (0.75).
* Homography by **RANSAC** (5 px threshold); the previous photo is warped into the current frame.
* Rejected (and reported) when: < 12 good matches, < 15 inliers, implausible scale/flip
  (det ∉ (0.2, 5)), or < 40 % overlap.
* `alignment score = 0.5·min(1, inliers/80) + 0.3·min(1, inlier_ratio/0.5) + 0.2·coverage`.
* **On failure the pipeline does not pretend:** the previous photo is only resized, pixel change is
  flagged as approximate, and the confidence drops.

### 3.3 Segment
Mask2Former labels every pixel with one of 150 ADE20K classes; these are grouped into
`wall, floor, ceiling, opening (window/door), ground, structure (column/stairs/railing), building, sky, other`.
The previous photo's labels are warped with the same homography so both masks are in one frame.

### 3.4 Compare
* **Change map** = ½·(1 − SSIM)/2 + ½·(LAB colour distance / 100), smoothed, 0 outside the overlap.
* Threshold = max(0.20, Otsu), then morphological open/close, then connected components →
  **change regions** (box, share of image, mean change, which surface lies under it).
* **Per surface** (wall, floor, …): mask IoU between visits, changed share, and colour/texture
  features – LAB mean, saturation, edge density (Canny), and a uniform **LBP** texture histogram
  compared with χ². Plain-language notes are generated only from these numbers
  (e.g. *"wall: surface became smoother (edge density −0.045)"*).
* **Heatmap:** the change map as a JET colour overlay on the current photo with numbered region boxes.

### 3.5 Classify stage (zero-shot)
* Classes: the 8 stages + `not_construction` (so unrelated photos are not forced into a stage).
* Each class has 3–4 descriptions × 3 templates (e.g. *"a construction site photo of a bare
  unplastered red brick wall with mortar joints."*). Their text embeddings are averaged
  (prompt ensembling) once at load time.
* The image is scored three ways: **full image** (weight 0.5), **wall crop** (0.3) and **floor crop**
  (0.2) – crops come from the segmentation; missing crops are skipped and weights renormalised.
* Output: probability per class, top class, **margin** to the runner-up, **agreement** between views.
* Done for both photos, so the result shows *previous stage → current stage*.

### 3.6 Progress
Same factors as the manual Module 2 progress, so the two are directly comparable:

| Stage position vs detected stage | Inferred status | Factor |
|---|---|---|
| before | completed | 1.0 |
| the detected stage | in progress | 0.5 |
| after | not started | 0.0 |

`progress % = Σ planned_weight × factor` using **the area's own weights** (Module 2).

Example with default weights (5/10/20/15/15/12/13/10), current photo detected as *plastering*:
`5×1 + 10×1 + 20×1 + 15×1 + 15×0.5 = 57.5 %`. If the previous photo was *brickwork* (42.5 %),
`progress_delta = +15.0` and `stages_advanced = 1`. The full table is in every result.

### 3.7 Confidence
Rule-based score in [0, 1] – a **weighted geometric mean**, so one very weak part pulls the total down:

`confidence = exp( Σ wᵢ · ln(max(cᵢ, 0.01)) )`

| Component cᵢ | Weight | How it is computed |
|---|---|---|
| classification | 0.35 | 0.6·(p_top − 1/9)/(0.6 − 1/9) + 0.4·margin/0.3, each clipped to [0,1] |
| view_agreement | 0.15 | weight share of views (full/wall/floor) agreeing with the top stage |
| previous_classification | 0.10 | same as classification, previous photo |
| alignment | 0.10 | alignment score (floor 0.2 if alignment failed) |
| image_quality | 0.15 | worse of the two photos' quality scores |
| stage_consistency | 0.15 | 1.0 normally; 0.3 if one stage backwards; 0.1 if more |

`needs_manual_review = confidence < threshold OR no stage recognised OR stage went backwards`.
Every component, the weights, the threshold and human-readable **reasons** are stored in the result.

## 4. Running it in the app

```
upload with a comparison ──► AnalysisJob (queued) ──► flask ai-worker ──► AnalysisResult
         (returns at once)        (DB row)          (models loaded once)    + heatmap PNG
```

* **Why a separate worker process?** PyTorch inference takes seconds; the upload must not wait.
  Celery/RQ need Redis and do not officially support Windows, so the queue is a database table.
  The worker loads the models **once**, then polls for `queued` jobs (claimed atomically).
* Jobs left `running` by a crashed worker are re-queued when the worker starts.
* On success: comparison → `analysed`; the current image → `analysed` only if it was still
  `pending_analysis` (a person's approve/flag is never overwritten).
* On failure: job `failed` + error text, comparison `failed`, no result row, no heatmap file.
* Re-running keeps the history; the API returns the latest result.

Configuration (`.env`): `AI_AUTO_ANALYSE`, `AI_CONFIDENCE_THRESHOLD`, `AI_SEGMENTATION_MODEL`,
`AI_CLASSIFIER_MODEL`, `AI_MODELS_DIR`. API: see `docs/API.md` → *AI analysis*.

## 5. Measuring accuracy – `ai/scripts/evaluate.py`

```
python ai/scripts/evaluate.py my_photos                 # CLIP (default)
python ai/scripts/evaluate.py my_photos --model siglip  # compare models
```
`my_photos/<stage>/*.jpg` (folder names = stage keys, optional `not_construction/`).
It runs the same classification code as the app and writes to `reports/eval-<time>/`:
accuracy, per-class precision/recall/F1, confusion matrix (CSV + PNG), accuracy/coverage for
each threshold (to choose `AI_CONFIDENCE_THRESHOLD`) and CPU time per photo.

**No accuracy figure is claimed until this has been run on real, labelled site photos**
(aim for ≥ 10 photos per stage, from several sites, lighting conditions and phones).

## 6. Limitations (be upfront about these)

1. **Zero-shot accuracy on Indian site photos is unknown** until `evaluate.py` is run. CLIP was
   trained on internet images, not construction sites.
2. **Visually similar stages are hard:** plastered vs painted white walls, foundation vs excavation
   with rebar, finishing vs painting. Expect most confusions between neighbouring stages.
3. **One stage per photo.** Real sites overlap stages (brickwork on one wall, plaster on another).
   The progress rule assumes stages happen in order.
4. **Confidence is not a calibrated probability.** It is a transparent rule; 0.7 does not mean
   "70 % chance of being right". The threshold must be tuned with `evaluate.py`.
5. **Viewpoint:** ORB + homography assumes a roughly planar scene or a similar camera position.
   Very different viewpoints → alignment fails → pixel change is unreliable (flagged).
6. **Lighting, shadows, people, tools and debris** cause pixel changes that are not progress;
   CLAHE and SSIM reduce but do not remove this.
7. **Segmentation domain gap:** ADE20K has finished rooms; bare brick or formwork may be labelled
   `building` or `other` instead of `wall`, so crops can be missing (then only the full image is used).
8. **Progress is per photo, not per area.** One photo shows part of a room; the AI progress is an
   estimate for what is visible.
9. **CPU speed:** about 3 s per pair on the dev laptop once warm (measured times are stored in
   `raw_json.timings_seconds`). Fine for a queue, not for real-time.
10. **Not authenticity checking.** Manipulated or AI-generated photos are Module 5.

### Possible improvements (future work)
* Train a small linear classifier on CLIP image features using labelled site photos
  (no full model training) – usually a large accuracy gain over zero-shot.
* Calibrate confidence (e.g. isotonic regression) once enough labelled data exists.
* Multiple photos per area per visit; per-wall stage detection.

---

# Module 5 – Image authenticity and manipulation checks

Code: `ai/vastunetra_ai/authenticity/`. Runs in the same AI worker for **every uploaded photo**.

> Principle: **no single check decides.** Each check ("signal") reports what it measured and why.
> The signals are combined into an authenticity score and one of four verdicts. Anything that is not
> clearly clean goes to a person (Admin / Project Manager) in the **review queue**; the AI never
> rejects a photo by itself.

## 1. The signals

| Family | Signal | What it measures | Weight |
|---|---|---|---|
| metadata | `ai_generator_metadata` | PNG text fields written by generators (`parameters`, `prompt`, `workflow`…), software tags such as Midjourney/DALL·E/Firefly, IPTC/XMP digital source type `trainedAlgorithmicMedia`. A C2PA manifest alone does **not** count (phones sign real photos too). **Decisive on its own.** | 0.95 |
| metadata | `editing_software` | Software / CreatorTool tag: heavy editors (Photoshop, GIMP, PicsArt, Canva…) strength 1.0; light adjusters (Snapseed, Lightroom…) 0.6; phone firmware strings are ignored | 0.5 |
| metadata | `modified_after_capture` | EXIF DateTime vs DateTimeOriginal (> 60 s: 0.5, > 1 day: 1.0) | 0.3 |
| metadata | `exif_thumbnail_mismatch` | The camera's embedded JPEG thumbnail (IFD1, read with our own TIFF parser) compared with the main image; correlation < 0.6 ⇒ the picture changed after capture | 0.6 |
| metadata | `missing_exif` | No EXIF at all. **Weak on purpose:** WhatsApp strips EXIF. Never enough on its own to leave "Authentic" | 0.15 |
| metadata | `capture_upload_gap` | Capture → upload more than 7 days (old photo passed off as new), or capture *after* upload. Uses the EXIF time-zone offset when present, else allows ±14 h | 0.4 |
| metadata | `pair_capture_order` | The "current" photo was captured before the "previous" photo | 0.5 |
| metadata | `gps_far_from_site` | Haversine distance between photo GPS and the project's site position (entered by the PM) beyond the allowed radius (default 500 m) | 0.6 |
| pixel_forensics | `ela` | **Error Level Analysis**: re-save at JPEG quality 90, difference on the luminance channel, normalised by local detail; robust z-score per 16 px block; a connected region with \|z\| > 4 covering 1–40 % of the image. Looks for **higher AND lower** error (a patch from a lower-quality picture shows *less* error). Saved as a colour image. JPEG only. | 0.3 |
| pixel_forensics | `noise_inconsistency` | Immerkær noise estimate per 32 px block in smooth areas; a connected region much noisier or smoother (\|z\| > 3.5, ≥ 2 % of the image) | 0.35 |
| pixel_forensics | `jpeg_grid` | Strength of 8×8 block edges at each phase; a strongest grid not at the image origin ⇒ cropped/shifted after an earlier compression. Also estimates JPEG quality from the quantisation table | 0.3 |
| copy_move | `copy_move` | SIFT keypoints matched against the same image (generalised 2-nearest-neighbour test, > 40 px apart), then RANSAC similarity transform; ≥ 20 consistent matches = cloned region. **Repetitive texture guard:** if matches spread over ≥ 4 different offsets and the main cluster is under half of them, it is brick/tile texture, not cloning. Overlay image saved. | 0.6 |
| reuse | `reuse` | 64-bit DCT perceptual hash (and its mirror) vs all older photos. For close hashes (≤ 10 bits) the **camera-noise residuals** are correlated: ≥ 0.35 ⇒ same capture (copy), decisive if ≥ 0.6. Nearly identical hash (≤ 4 bits) but different noise ⇒ weak signal "new photo of an unchanged view or an edited copy – check manually". Matches in other projects are reported without revealing them. | 0.9 |
| ai_generated | `ai_generated` | Pretrained detector (below): probability ≥ 0.5 fires, strength = (p − 0.5)/0.4 | 0.7 |

Exact byte-for-byte duplicates are already rejected at upload by SHA-256 (Module 3).

## 2. AI-generated image detector

**Model:** Community Forensics ViT-Small/384 — Park & Owens, *"Community Forensics: Using Thousands
of Generators to Train Fake Image Detectors"*, CVPR 2025. Trained on 2.7 M images from **4,803
different generators**. MIT licence. Hosted on Hugging Face by the community
(`buildborderless/CommunityForensics-DeepfakeDet-ViT`), **pinned to revision `ac6ee457…`**.

Why this one: far more generator diversity than other free detectors (diversity of training
generators is what the paper shows matters most for detecting *new* generators), peer-reviewed,
permissive licence, small (21.8 M parameters, ~90 MB, CPU-friendly).

Verified before use: config is ViT-Small (6 heads, MLP 1536 — an earlier upload had wrong values),
single sigmoid output = P(AI-generated), preprocessing = shortest edge 440 → centre-crop 384 →
CLIP normalisation (needs transformers ≥ 5.4; we use 5.27), all 200 weight tensors load with none missing.

Rejected: `dima806`/`capcheck` ViT (trained on CIFAKE, 32×32 images of old generators),
`husseinelsaadi/aidetect-vit-b16` (CC-BY-NC: non-commercial), GPTTrace v7 (self-reported numbers only).

**Its limits:** accuracy drops on heavily compressed or resized images (WhatsApp), on generators
released after its training data, on photos where only a *part* was AI-edited (inpainting), and it
can react to strong phone processing (HDR, beauty filters). It sees only a 384×384 centre crop.
Published benchmarks show detectors of this kind failing under simple JPEG re-compression.
**That is why it can never decide alone** (weight 0.7 and a single family).
If the model cannot load, its signal is reported as an *error* (never a made-up value) and coverage drops.

## 3. From signals to a verdict

```
suspicion          = 1 − Π (1 − weightᵢ × strengthᵢ)    over signals that fired  ("noisy-OR")
authenticity score = 1 − suspicion
coverage           = families (of 5) whose checks could run
```

| Verdict | Rule |
|---|---|
| **Likely Manipulated** | suspicion ≥ 0.70 **and** (a decisive signal: AI-generator metadata or a confirmed copy, **or** ≥ 2 different families with strength ≥ 0.5) |
| **Suspicious** | suspicion ≥ 0.35, **or** any signal fired other than "missing EXIF" |
| **Authentic – no signs of manipulation found** | nothing fired except possibly missing EXIF, and coverage ≥ 0.8 |
| **Inconclusive – manual verification required** | otherwise (too few checks could run) |

"Authentic" means *the checks found nothing*, not proof. Every non-authentic verdict carries
"Requires manual verification" and goes to the review queue. Weights and thresholds are
documented starting values, not calibrated probabilities.

*Change from the approved plan, made during testing:* the plan said "Suspicious if suspicion ≥ 0.35
or one strong signal". Testing showed a clearly detected spliced patch (one weak pixel signal,
suspicion ≈ 0.2–0.45) could still be labelled "Authentic", which contradicts what was found. The rule
is now explicit: anything found except missing EXIF ⇒ at least Suspicious.

## 4. Review queue and audit log

* Reports with verdict ≠ authentic get `review_status = pending` and appear in **Review Queue**
  (Admin: all projects; PM: projects they manage).
* **Approve** closes the report. **Reject** (note required) sets the photo to `flagged` with the note,
  so it can never be a comparison baseline; AI progress results using it show a warning.
* A photo cannot be approved in Module 3 while its authenticity review is pending (`409`).
* Re-checking a photo creates a new report; an older pending report becomes `superseded`.
* **Workers see the verdict only** – not which checks fired (that would teach how to avoid them).
* **Audit log** (`audit_log` table): check completed (actor "System"), re-check requested, review
  approved/rejected (with note and photo status before/after), Module 3 approve/flag. Rows cannot be
  updated or deleted (enforced in the ORM; no API to change them).

## 5. Testing with deliberately edited images

`ai/tests/test_authenticity.py` builds camera-like test photos (texture + sensor noise + real EXIF,
JPEG quality 92) and applies one known edit per test:

| Edit | Expected signal | Result |
|---|---|---|
| Smoothed patch from another photo pasted in | noise inconsistency (smoother) | ✔ |
| Patch from a quality-45 JPEG pasted in | ELA (lower error, correct location) | ✔ |
| Region cloned elsewhere in the photo | copy-move with the right shift (570, 370 px) | ✔ |
| Brick wall pattern (repetitive, nothing cloned) | **no** copy-move | ✔ |
| Photoshop tag + modified 2 days later | editing software + modified after capture | ✔ |
| Stable Diffusion PNG with `parameters` | AI-generator metadata ⇒ Likely Manipulated | ✔ |
| AI detector 0.97 alone | Suspicious, **not** Likely Manipulated | ✔ |
| EXIF stripped | weak only ⇒ still Authentic | ✔ |
| GPS in Mumbai for a Pune site | GPS far from site (> 100 km) | ✔ |
| Captured 60 days before upload / current older than previous | time signals | ✔ |
| Camera thumbnail of a different picture | EXIF thumbnail mismatch | ✔ |
| Cropped by (5, 3) px and re-compressed | JPEG grid shifted | ✔ |
| Resized + recompressed copy / mirrored copy from another project | reuse (decisive), other project not revealed | ✔ |
| Same view photographed again (camera moved 3 / 12 px, new noise) | **never** called a copy | ✔ |
| 12 clean photos | **no** signal fires | ✔ |

During development, batches of 40 clean and 10 + 10 edited synthetic photos gave **0 false alarms**
and **10/10** detections for each of the two splice types. Backend tests also run the real checks
end to end on uploads (a resaved copy of an older upload ⇒ Likely Manipulated; photo GPS ~120 km from the site ⇒ Suspicious).

**Important:** these are synthetic images. Real phone photos have stronger processing, shadows,
people, and WhatsApp compression. Run the check on your own photos:

```
python ai/scripts/authenticity_check.py ai/test_photos      # real/ (+ optional ai_generated/)
```

It checks each real photo and six edited versions of it (splice, low-quality patch, clone,
Photoshop tag, stripped, resaved copy) plus any AI images, and writes a CSV.

### Results on real photos (14 Dec 2026)

Run on the 5 real demo photos (Canon IXUS 60, 2048×1536, 2011) and the six edits of each, 35 checks in total:

| Variant | n | Verdicts | Signals that fired |
|---|---|---|---|
| Original | 5 | Suspicious 5 | capture–upload gap, modified after capture (both true for these files) |
| Patch from another photo (splice) | 5 | Suspicious 5, **same as the original** | none from the edit: **missed 5/5** |
| Low-quality JPEG patch | 5 | Suspicious 5, **same as the original** | none from the edit: **missed 5/5** |
| Region cloned (copy-move) | 5 | **Likely manipulated 5** | copy-move: **caught 5/5** |
| Photoshop software tag | 5 | Suspicious 5 (score 0.51 → 0.26) | editing software: noticed 5/5, verdict unchanged |
| Metadata stripped (WhatsApp-like) | 5 | Authentic 5 | missing EXIF only (weak) |
| Resized + recompressed copy | 5 | **Likely manipulated 5** | reuse: **caught 5/5** |

AI-image detector: 0.00 on all 35 (correct for these real photos). **Not yet tested on AI-generated images.**

What this shows:
* Copy-move and photo reuse work on real photos.
* **Spliced patches are not detected on real photos**, although they were 10/10 on the synthetic test images.
  Real camera processing hides the noise and ELA differences. This is the main known gap.
* Stripping metadata (e.g. sending through WhatsApp) also removes the capture-time evidence, so an old photo sent
  this way passes as Authentic.
* The originals are "Suspicious" only because of their real age (2011). Fresh phone photos are needed to measure
  false alarms properly.

This is a small test (5 photos, one camera). **It is not an accuracy figure.**

## 6. Limitations

1. **Compression destroys evidence.** WhatsApp-style recompression and resizing weaken ELA, noise,
   JPEG-grid and the AI detector. Heavily recompressed edits can pass as Authentic.
2. **Missing EXIF is common**, so metadata checks often have nothing to read.
3. **ELA and noise are ambiguous:** shadows, sky, blur, phone HDR and beauty filters can create the
   same patterns as editing. That is why they have low weights and need a second family to reach
   "Likely Manipulated".
4. **Copy-move vs repetitive construction textures** (bricks, tiles, blocks, scaffolding): the
   repetition guard reduces false alarms but can also hide a real clone placed on such a texture.
5. **Reuse needs the original in the system:** photos from outside VastuNetra (internet, another
   app) are not compared. A cropped copy may fool the camera-noise check; it then gets the weak
   "check manually" signal instead of a decisive one.
6. **GPS and capture time can be faked** with apps; they support a decision, they do not prove anything.
7. **The AI detector** has the limits listed in section 2 and has not been measured on Indian site photos
   or on AI-generated construction images.
10. **Spliced patches are missed on real photos** (0/5 in the test above). Pixel forensics (ELA, noise) is too
   weak on real camera JPEGs. A learned splice detector would be the next step.
8. **Weights and thresholds are not calibrated.** They are transparent starting values, to be tuned
   with `authenticity_check.py` on real data.
9. **Speed (dev laptop, CPU):** ~0.5 s for a 1024 px photo, ~1.1 s for a 12 MP photo, all checks + detector (copy-move is the slowest part). Per-check times are stored in `details_json.timings_seconds`.
