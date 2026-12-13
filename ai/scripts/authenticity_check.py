"""Try the authenticity checks on YOUR photos and on deliberately edited copies of them.

    python ai/scripts/authenticity_check.py ai/test_photos

Folder layout (ai/test_photos/ is git-ignored):
    ai/test_photos/
        real/           genuine site photos straight from a phone (JPEG with EXIF), 5-10 is enough
        ai_generated/   optional: a few AI-generated images (any free generator)

For every real photo it runs the checks on the original and on these edits:
    splice      a smoothed patch from another photo pasted in
    lowq_patch  a patch from a low-quality JPEG pasted in
    clone       a region copied to another place in the same photo
    photoshop   software tag changed to "Adobe Photoshop"
    stripped    all metadata removed (like WhatsApp)
    resaved     resized + recompressed copy, checked against the original as an "older photo"
The AI-generated images are checked as they are.

Writes a table to the console and reports/authenticity-<time>/results.csv. Real photos
should come out "Authentic"; edits should not. Each row lists which signals fired, so
false alarms and misses are visible - nothing is summarised away.
"""
import argparse
import csv
import io
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cv2  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image, ImageOps  # noqa: E402

from vastunetra_ai.authenticity import AuthenticityContext, ReferencePhoto  # noqa: E402
from vastunetra_ai.authenticity.reuse import phash  # noqa: E402

EXT = {".jpg", ".jpeg", ".png", ".webp"}


def load(path: Path) -> tuple[bytes, np.ndarray, Image.Exif]:
    data = path.read_bytes()
    with Image.open(io.BytesIO(data)) as img:
        exif = img.getexif()
        rgb = np.asarray(ImageOps.exif_transpose(img).convert("RGB")).copy()
    return data, rgb, exif


def save(rgb: np.ndarray, exif=None, quality=92) -> bytes:
    out = io.BytesIO()
    kw = {"exif": exif} if exif is not None and len(exif) else {}
    Image.fromarray(rgb).save(out, "JPEG", quality=quality, **kw)
    return out.getvalue()


def edits(data: bytes, rgb: np.ndarray, exif, donor: np.ndarray):
    h, w = rgb.shape[:2]
    ph, pw = h // 3, w // 3
    y0, x0 = h // 3, w // 3
    donor = cv2.resize(donor, (w, h), interpolation=cv2.INTER_AREA)

    splice = rgb.copy()
    splice[y0:y0 + ph, x0:x0 + pw] = cv2.GaussianBlur(donor, (0, 0), 1.5)[y0:y0 + ph, x0:x0 + pw]
    yield "splice", save(splice, exif)

    low = np.asarray(Image.open(io.BytesIO(save(donor, quality=40))).convert("RGB"))
    lowq = rgb.copy()
    lowq[y0:y0 + ph, x0:x0 + pw] = low[y0:y0 + ph, x0:x0 + pw]
    yield "lowq_patch", save(lowq, exif)

    clone = rgb.copy()
    clone[h - ph - 10:h - 10, w - pw - 10:w - 10] = rgb[10:10 + ph, 10:10 + pw]
    yield "clone", save(clone, exif)

    with Image.open(io.BytesIO(data)) as im:          # edit the photo's own EXIF in place
        ps = im.getexif()
        ps[0x0131] = "Adobe Photoshop 25.0 (Windows)"
        photoshop = save(rgb, ps)
    yield "photoshop", photoshop

    yield "stripped", save(rgb, None)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", type=Path)
    ap.add_argument("--out", type=Path, default=Path("reports"))
    args = ap.parse_args()
    real = sorted(p for p in (args.folder / "real").glob("*") if p.suffix.lower() in EXT)
    fake = sorted(p for p in (args.folder / "ai_generated").glob("*") if p.suffix.lower() in EXT)
    if not real and not fake:
        sys.exit(f"No photos found. Put genuine photos in {args.folder / 'real'} "
                 f"(and optionally AI images in {args.folder / 'ai_generated'}).")

    from vastunetra_ai.registry import get_authenticity_checker

    print("Loading the authenticity checker (AI-image detector)...")
    checker = get_authenticity_checker()
    if checker.detector_error:
        print(f"WARNING: AI detector unavailable: {checker.detector_error}")
    now = datetime.now(timezone.utc)
    rows = []

    def check(name, variant, data, refs=()):
        out = checker.run(data, AuthenticityContext(uploaded_at=now, references=list(refs)))
        fired = [f"{s['key']}({s['strength']:.2f})" for s in out.signals if s["status"] == "triggered"]
        errors = [s["key"] for s in out.signals if s["status"] == "error"]
        ai = next((s["evidence"].get("fake_probability") for s in out.signals if s["key"] == "ai_generated"), None)
        rows.append({"photo": name, "variant": variant, "verdict": out.verdict, "score": out.score,
                     "coverage": out.coverage, "ai_fake_probability": ai, "triggered": " ".join(fired),
                     "errors": " ".join(errors)})
        print(f"  {name[:28]:<28} {variant:<11} {out.verdict:<19} score={out.score:.2f} "
              f"ai={'-' if ai is None else f'{ai:.2f}'}  {' '.join(fired)}")

    for i, path in enumerate(real):
        data, rgb, exif = load(path)
        check(path.name, "original", data)
        donor = load(real[(i + 1) % len(real)])[1] if len(real) > 1 else rgb[::-1].copy()
        for variant, edited in edits(data, rgb, exif, donor):
            check(path.name, variant, edited)
        resaved = save(cv2.resize(rgb, (rgb.shape[1] * 3 // 4, rgb.shape[0] * 3 // 4)), exif, quality=80)
        check(path.name, "resaved", resaved, [ReferencePhoto(1, phash(rgb), True, lambda d=data: d)])
    for path in fake:
        check(path.name, "ai_image", path.read_bytes())

    out_dir = args.out / f"authenticity-{datetime.now():%Y%m%d-%H%M%S}"
    out_dir.mkdir(parents=True, exist_ok=True)
    with open(out_dir / "results.csv", "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    print("\nSummary (verdict counts per variant):")
    variants = sorted({r["variant"] for r in rows}, key=lambda v: [r["variant"] for r in rows].index(v))
    for v in variants:
        sub = [r for r in rows if r["variant"] == v]
        counts = {k: sum(r["verdict"] == k for r in sub) for k in
                  ("authentic", "suspicious", "likely_manipulated", "inconclusive")}
        print(f"  {v:<11} n={len(sub):<3} " + "  ".join(f"{k}={n}" for k, n in counts.items()))
    print(f"\nWritten to {out_dir / 'results.csv'}")


if __name__ == "__main__":
    main()
