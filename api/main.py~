"""
Phase 4 — FastAPI serving layer.

Endpoints:
  GET  /health       → status + model info
  GET  /classes      → list of 7 dark pattern classes
  POST /predict      → detect dark patterns from raw text
  POST /predict_url  → scrape a product URL then detect patterns
"""

import logging
import torch
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, HttpUrl

from ml.model import DarkPatternClassifier
from ml.dataset import get_tokenizer, MAX_LENGTH
from config.settings import MODELS_DIR, DARK_PATTERN_CLASSES

log = logging.getLogger(__name__)

CHECKPOINT = MODELS_DIR / "best_model.pt"

# ---------------------------------------------------------------------------
# Global model state
# ---------------------------------------------------------------------------
MODEL     = None
TOKENIZER = None
DEVICE    = None
META      = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    global MODEL, TOKENIZER, DEVICE, META

    DEVICE    = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    TOKENIZER = get_tokenizer()

    if not CHECKPOINT.exists():
        raise RuntimeError(f"No model checkpoint at {CHECKPOINT}. Run ml.trainer first.")

    ckpt  = torch.load(CHECKPOINT, map_location=DEVICE)
    MODEL = DarkPatternClassifier().to(DEVICE)
    MODEL.load_state_dict(ckpt["model_state"])
    MODEL.eval()

    META = {
        "trained_epoch": ckpt["epoch"],
        "val_f1":        ckpt["val_f1"],
        "threshold":     ckpt.get("threshold", 0.4),
        "device":        str(DEVICE),
    }
    log.info(f"Model loaded — epoch {META['trained_epoch']}, F1={META['val_f1']:.4f}")
    yield
    MODEL = None


# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------
app = FastAPI(
    title="Dark Pattern Buster API",
    description="Detects deceptive design patterns in e-commerce product text using BERT.",
    version="1.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------
class PredictRequest(BaseModel):
    text:      str   = Field(..., min_length=5, max_length=2000,
                             example="Only 3 left in stock! Deal ends in 1 hour. Hurry!")
    threshold: float = Field(default=0.4, ge=0.0, le=1.0)


class PredictURLRequest(BaseModel):
    url:       str   = Field(..., example="https://www.flipkart.com/some-product/p/abc123")
    threshold: float = Field(default=0.4, ge=0.0, le=1.0)


class PatternScore(BaseModel):
    pattern:    str
    confidence: float
    flagged:    bool


class PredictResponse(BaseModel):
    input_text:       str
    flagged_patterns: list[str]
    scores:           list[PatternScore]
    model_f1:         float
    source:           str = "text"


# ---------------------------------------------------------------------------
# Core inference helper
# ---------------------------------------------------------------------------
def _run_inference(text: str, threshold: float) -> PredictResponse:
    if MODEL is None:
        raise HTTPException(status_code=503, detail="Model not loaded")

    encoding = TOKENIZER(
        text,
        padding="max_length",
        truncation=True,
        max_length=MAX_LENGTH,
        return_tensors="pt",
    )

    with torch.no_grad():
        out   = MODEL(
            encoding["input_ids"].to(DEVICE),
            encoding["attention_mask"].to(DEVICE),
        )
        probs = torch.sigmoid(out["logits"]).squeeze().cpu().tolist()

    scores  = []
    flagged = []

    for cls, prob in zip(DARK_PATTERN_CLASSES, probs):
        is_flagged = prob >= threshold
        scores.append(PatternScore(
            pattern=cls,
            confidence=round(prob, 4),
            flagged=is_flagged,
        ))
        if is_flagged:
            flagged.append(cls)

    scores.sort(key=lambda x: -x.confidence)
    return flagged, scores


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------
@app.get("/health")
def health():
    return {"status": "ok", "model": META, "classes": DARK_PATTERN_CLASSES}


@app.get("/classes")
def get_classes():
    descriptions = {
        "urgency":                   "Fake countdown timers or time-limited pressure",
        "scarcity":                  "False low-stock or limited availability warnings",
        "hidden_costs":              "Surprise fees revealed late in checkout",
        "confirm_shaming":           "Guilt-tripping opt-out language",
        "trick_question":            "Confusing pre-checked boxes or double negatives",
        "misdirection":              "Visual distraction from key pricing information",
        "social_proof_manipulation": "Inflated or fake review counts and endorsements",
    }
    return [{"class": c, "description": descriptions[c]} for c in DARK_PATTERN_CLASSES]


@app.post("/predict", response_model=PredictResponse)
def predict(req: PredictRequest):
    flagged, scores = _run_inference(req.text, req.threshold)
    return PredictResponse(
        input_text=req.text[:200],
        flagged_patterns=flagged,
        scores=scores,
        model_f1=META["val_f1"],
        source="text",
    )


@app.post("/predict_url", response_model=PredictResponse)
def predict_url(req: PredictURLRequest):
    """
    Scrape a product page URL and run dark pattern detection on it.
    Extracts all visible text blocks then runs inference.
    """
    import time
    import requests
    from bs4 import BeautifulSoup

    url = str(req.url)

    # Determine site
    if "flipkart" in url:
        site = "flipkart"
    elif "amazon" in url:
        site = "amazon"
    else:
        site = "unknown"

    # Fetch the page with a browser-like UA (no Selenium needed for text extraction)
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (X11; Linux x86_64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "en-IN,en;q=0.9",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    }

    try:
        resp = requests.get(url, headers=headers, timeout=15)
        resp.raise_for_status()
        html = resp.text
    except requests.RequestException as e:
        raise HTTPException(status_code=422, detail=f"Could not fetch URL: {e}")

    # Extract text blocks with BeautifulSoup
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "meta", "noscript"]):
        tag.decompose()

    blocks = []
    seen   = set()
    for el in soup.find_all(["p", "span", "div", "li", "h1", "h2", "h3", "strong", "label"]):
        text = el.get_text(separator=" ", strip=True)
        import re
        text = re.sub(r"\s+", " ", text)
        if 6 < len(text) < 300 and text not in seen:
            seen.add(text)
            blocks.append(text)

    if not blocks:
        raise HTTPException(status_code=422, detail="No readable text found on page.")

    # Join top 40 most relevant blocks as model input
    combined_text = " ".join(blocks[:40])[:1500]

    flagged, scores = _run_inference(combined_text, req.threshold)

    return PredictResponse(
        input_text=combined_text[:200] + "...",
        flagged_patterns=flagged,
        scores=scores,
        model_f1=META["val_f1"],
        source=f"url:{site}",
    )
