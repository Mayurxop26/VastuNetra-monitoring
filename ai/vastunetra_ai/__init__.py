"""VastuNetra AI package.

Local inference with OpenCV and pretrained Hugging Face models, called by the
Flask backend. Implemented from Module 4 (progress detection) and Module 5
(image authenticity) onward.

Rules: never fabricate results; every prediction carries a confidence score;
low-confidence results must be reported as "Requires manual verification".
"""

__version__ = "0.0.1"

LOW_CONFIDENCE_MESSAGE = "Requires manual verification"
