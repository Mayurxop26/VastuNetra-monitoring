"""Evaluate stage classification on YOUR labelled site photos.

Folder layout (folder names = stage keys; `not_construction` is optional):

    my_photos/
        excavation/  *.jpg
        foundation/  ...
        rcc_structure/  brickwork/  plastering/  flooring/  painting/  finishing/
        not_construction/   (optional: photos that are not of a site)

Usage (from the project root, venv active):

    python ai/scripts/evaluate.py my_photos
    python ai/scripts/evaluate.py my_photos --model siglip
    python ai/scripts/evaluate.py my_photos --no-segmentation      # full image only, faster

Runs exactly the same classification code the app uses (segmentation -> full image +
wall/floor crops -> zero-shot classifier) and reports:
  * accuracy, per-class precision/recall/F1, confusion matrix (text, CSV, PNG)
  * accuracy above / below the confidence threshold and the coverage at each threshold
  * CPU time per image
Output goes to reports/eval-<timestamp>/ . No numbers are produced without your photos.
"""
import argparse
import csv
import json
import sys
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from vastunetra_ai.classify import classify_views  # noqa: E402
from vastunetra_ai.config import CLASSIFIER_MODELS, AIConfig  # noqa: E402
from vastunetra_ai.confidence import single_image_confidence  # noqa: E402
from vastunetra_ai.preprocess import prepare  # noqa: E402
from vastunetra_ai.stages import CLASSES, NOT_CONSTRUCTION, STAGES  # noqa: E402

EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
THRESHOLDS = [round(0.05 * i, 2) for i in range(0, 20)]


def collect(folder: Path) -> list[tuple[Path, str]]:
    items, unknown = [], []
    for sub in sorted(p for p in folder.iterdir() if p.is_dir()):
        if sub.name not in CLASSES:
            unknown.append(sub.name)
            continue
        items += [(f, sub.name) for f in sorted(sub.iterdir()) if f.suffix.lower() in EXTENSIONS]
    if unknown:
        print(f"Ignoring folders that are not stage keys: {', '.join(unknown)}")
    return items


def metrics(rows: list[dict]) -> dict:
    labels = [c for c in CLASSES if any(r["true"] == c or r["pred"] == c for r in rows)]
    per_class = {}
    for c in labels:
        tp = sum(r["true"] == c and r["pred"] == c for r in rows)
        fp = sum(r["true"] != c and r["pred"] == c for r in rows)
        fn = sum(r["true"] == c and r["pred"] != c for r in rows)
        p = tp / (tp + fp) if tp + fp else 0.0
        rc = tp / (tp + fn) if tp + fn else 0.0
        per_class[c] = {"support": tp + fn, "precision": p, "recall": rc,
                        "f1": 2 * p * rc / (p + rc) if p + rc else 0.0}
    supported = [v for v in per_class.values() if v["support"]]
    return {
        "n": len(rows),
        "accuracy": sum(r["true"] == r["pred"] for r in rows) / len(rows),
        "macro_f1": sum(v["f1"] for v in supported) / len(supported) if supported else 0.0,
        "per_class": per_class,
    }


def threshold_table(rows: list[dict]) -> list[dict]:
    out = []
    for t in THRESHOLDS:
        above = [r for r in rows if r["confidence"] >= t]
        below = [r for r in rows if r["confidence"] < t]
        out.append({
            "threshold": t,
            "coverage": len(above) / len(rows),
            "accuracy_above": sum(r["true"] == r["pred"] for r in above) / len(above) if above else None,
            "accuracy_below": sum(r["true"] == r["pred"] for r in below) / len(below) if below else None,
        })
    return out


def confusion(rows: list[dict]) -> tuple[list[str], list[str], list[list[int]]]:
    true_labels = [c for c in CLASSES if any(r["true"] == c for r in rows)]
    pred_labels = list(CLASSES)
    counts = Counter((r["true"], r["pred"]) for r in rows)
    return true_labels, pred_labels, [[counts[(t, p)] for p in pred_labels] for t in true_labels]


def confusion_png(path: Path, true_labels, pred_labels, matrix) -> None:
    import cv2
    import numpy as np

    cell, left, top = 64, 150, 150
    h, w = top + cell * len(true_labels) + 20, left + cell * len(pred_labels) + 20
    img = np.full((h, w, 3), 255, np.uint8)
    for i, row in enumerate(matrix):
        total = max(1, sum(row))
        for j, v in enumerate(row):
            shade = int(255 - 200 * v / total)
            x, y = left + j * cell, top + i * cell
            colour = (shade, shade, 255) if true_labels[i] != pred_labels[j] else (shade, 255, shade)
            cv2.rectangle(img, (x, y), (x + cell, y + cell), colour if v else (255, 255, 255), -1)
            cv2.rectangle(img, (x, y), (x + cell, y + cell), (180, 180, 180), 1)
            cv2.putText(img, str(v), (x + 22, y + 38), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 1)
        cv2.putText(img, true_labels[i], (5, top + i * cell + 38), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 0), 1)
    for j, name in enumerate(pred_labels):
        label = np.full((24, 140, 3), 255, np.uint8)
        cv2.putText(label, name, (2, 17), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 0), 1)
        rot = cv2.rotate(label, cv2.ROTATE_90_COUNTERCLOCKWISE)
        x = left + j * cell + 20
        img[5:145, x:x + 24] = rot
    cv2.putText(img, "true (rows) vs predicted (columns)", (5, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 0), 1)
    cv2.imwrite(str(path), img)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--model", choices=sorted(CLASSIFIER_MODELS), default=None,
                        help="classifier to evaluate (default: AI_CLASSIFIER_MODEL / CLIP)")
    parser.add_argument("--no-segmentation", action="store_true", help="classify the full image only")
    parser.add_argument("--out", type=Path, default=Path("reports"))
    args = parser.parse_args()

    if not args.folder.is_dir():
        sys.exit(f"Folder not found: {args.folder}")
    items = collect(args.folder)
    if not items:
        sys.exit("No labelled photos found. Expected sub-folders named after stages, e.g. my_photos/brickwork/*.jpg")

    cfg = AIConfig()
    if args.model:
        cfg.classifier_model = CLASSIFIER_MODELS[args.model]
    from vastunetra_ai.registry import get_classifier, get_segmenter

    print(f"Loading models ({cfg.classifier_model}{'' if args.no_segmentation else ' + ' + cfg.segmentation_model})...")
    classifier = get_classifier(cfg)
    segmenter = None if args.no_segmentation else get_segmenter(cfg)

    rows = []
    for n, (path, true) in enumerate(items, start=1):
        t0 = time.perf_counter()
        try:
            img = prepare(path.read_bytes(), cfg)
        except Exception as exc:  # noqa: BLE001
            print(f"  skip {path}: {exc}")
            continue
        labels = segmenter.segment(img.rgb).labels if segmenter else None
        cls = classify_views(classifier, img.rgb, labels, cfg)
        conf, components = single_image_confidence(cls, img.quality["quality_score"])
        seconds = time.perf_counter() - t0
        rows.append({"file": str(path), "true": true, "pred": cls.top_class, "top_probability": cls.top_probability,
                     "margin": cls.margin, "agreement": cls.agreement, "confidence": conf, "seconds": seconds})
        mark = "ok " if true == cls.top_class else "XX "
        print(f"  [{n}/{len(items)}] {mark}{path.parent.name}/{path.name} -> {cls.top_class} "
              f"(p={cls.top_probability:.2f}, conf={conf:.2f}, {seconds:.1f}s)")
    if not rows:
        sys.exit("No photos could be read.")

    m = metrics(rows)
    table = threshold_table(rows)
    true_labels, pred_labels, matrix = confusion(rows)
    out = args.out / f"eval-{datetime.now():%Y%m%d-%H%M%S}"
    out.mkdir(parents=True, exist_ok=True)

    with open(out / "predictions.csv", "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    with open(out / "confusion_matrix.csv", "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["true \\ predicted", *pred_labels])
        for label, row in zip(true_labels, matrix):
            writer.writerow([label, *row])
    confusion_png(out / "confusion_matrix.png", true_labels, pred_labels, matrix)
    summary = {"model": cfg.classifier_model, "segmentation": None if args.no_segmentation else cfg.segmentation_model,
               "configured_threshold": cfg.confidence_threshold, **m, "thresholds": table,
               "mean_seconds_per_image": sum(r["seconds"] for r in rows) / len(rows)}
    (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    # ---- console report ----
    print(f"\nModel: {cfg.classifier_model}   photos: {m['n']}   "
          f"time/photo: {summary['mean_seconds_per_image']:.2f}s (CPU)")
    print(f"Accuracy: {m['accuracy']:.1%}   macro F1: {m['macro_f1']:.3f}\n")
    print(f"{'class':<18}{'support':>8}{'precision':>11}{'recall':>8}{'F1':>7}")
    for c, v in m["per_class"].items():
        print(f"{c:<18}{v['support']:>8}{v['precision']:>11.2f}{v['recall']:>8.2f}{v['f1']:>7.2f}")
    short = [p[:6] for p in pred_labels]
    print("\nConfusion matrix (rows = true, columns = predicted):")
    print(" " * 15 + "".join(f"{s:>7}" for s in short))
    for label, row in zip(true_labels, matrix):
        print(f"{label:<15}" + "".join(f"{v:>7}" for v in row))
    print(f"\n{'threshold':>9}{'coverage':>10}{'acc above':>11}{'acc below':>11}")
    for t in table:
        fmt = lambda x: f"{x:.1%}" if x is not None else "-"  # noqa: E731
        flag = "  <- configured" if abs(t["threshold"] - cfg.confidence_threshold) < 1e-9 else ""
        print(f"{t['threshold']:>9.2f}{t['coverage']:>10.1%}{fmt(t['accuracy_above']):>11}"
              f"{fmt(t['accuracy_below']):>11}{flag}")
    small = [c for c in STAGES if m["per_class"].get(c, {}).get("support", 0) < 10]
    if small:
        print(f"\nNote: fewer than 10 photos for {', '.join(small)} - numbers for those stages are not reliable.")
    if NOT_CONSTRUCTION not in {r['true'] for r in rows}:
        print("Tip: add a not_construction/ folder to check that unrelated photos are caught.")
    print(f"\nReport written to {out}")


if __name__ == "__main__":
    main()
