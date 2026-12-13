"""VastuNetra AI package - construction progress detection (Module 4).

Local CPU inference with OpenCV, scikit-image and pretrained Hugging Face models.
Pure Python: no Flask imports. The backend worker calls `registry.get_pipeline()`.

Rules: never fabricate results; every result carries a confidence score; results
below the threshold are marked "Requires manual verification".

Heavy libraries (torch, transformers) are imported lazily, only when a model is
actually loaded, so importing this package is cheap.
"""

__version__ = "0.4.0"

LOW_CONFIDENCE_MESSAGE = "Requires manual verification"
