"""Sentiment of an employee's question, used only to set the answer's tone.

Loaded lazily and allowed to fail. The pipeline pulls in torch and downloads a
model on first use, and an HR answer must not depend on that: if it is
unavailable the caller still gets its answer, just in a neutral register.
"""

import os

# -1 is CPU. The previous value was 0, which is CUDA device 0 and raises on a
# machine without a GPU, despite the comment next to it saying CPU.
DEVICE = int(os.getenv("SENTIMENT_DEVICE", "-1"))
MODEL = os.getenv("SENTIMENT_MODEL", "distilbert-base-uncased-finetuned-sst-2-english")

_pipeline = None
_unavailable = False


def get_pipeline():
    """Build the pipeline once. Returns None if transformers or the model is unusable."""
    global _pipeline, _unavailable
    if _pipeline is None and not _unavailable:
        try:
            from transformers import pipeline
            _pipeline = pipeline("sentiment-analysis", model=MODEL, device=DEVICE)
        except Exception:
            _unavailable = True
    return _pipeline


def classify(text):
    """One of "positive", "negative" or "neutral". Never raises."""
    if not text or not text.strip():
        return "neutral"
    pipe = get_pipeline()
    if pipe is None:
        return "neutral"
    try:
        label = pipe(text[:512])[0]["label"].lower()
    except Exception:
        return "neutral"
    return label if label in ("positive", "negative") else "neutral"
