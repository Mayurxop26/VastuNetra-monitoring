"""Download the pretrained models once into ai/models_cache (about 1 GB in total).

    python ai/scripts/download_models.py            # default models (Mask2Former + CLIP)
    python ai/scripts/download_models.py --all      # also SigLIP, for evaluate.py --model siglip

After this, everything runs offline.
"""
import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from vastunetra_ai.config import CLASSIFIER_MODELS, AIConfig  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--all", action="store_true", help="also download the alternative classifier (SigLIP)")
    args = parser.parse_args()

    from vastunetra_ai.registry import get_classifier, get_segmenter

    cfg = AIConfig()
    print(f"Cache folder: {cfg.models_dir}")
    t0 = time.perf_counter()
    seg = get_segmenter(cfg)
    print(f"  segmentation: {seg.model_id} @ {seg.revision}")
    classifiers = [cfg.classifier_model]
    if args.all:
        classifiers += [m for m in CLASSIFIER_MODELS.values() if m != cfg.classifier_model]
    from vastunetra_ai.authenticity.ai_detect import CommunityForensicsDetector
    det = CommunityForensicsDetector(cfg.models_dir)
    print(f"  ai detector:  {det.model_id} @ {det.revision}")
    for model_id in classifiers:
        cfg_i = AIConfig()
        cfg_i.classifier_model = model_id
        clf = get_classifier(cfg_i)
        print(f"  classifier:   {clf.model_id} @ {clf.revision}")
    print(f"Done in {time.perf_counter() - t0:.0f}s.")


if __name__ == "__main__":
    main()
