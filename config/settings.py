from pathlib import Path

BASE_DIR = Path(__file__).parent.parent

DATA_DIR     = BASE_DIR / "data"
RAW_DIR      = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
MODELS_DIR   = BASE_DIR / "models"

# Create dirs if missing
for d in [RAW_DIR, PROCESSED_DIR, MODELS_DIR]:
    d.mkdir(parents=True, exist_ok=True)

# Scraper
REQUEST_DELAY_MIN = 2.0
REQUEST_DELAY_MAX = 4.5
SELENIUM_TIMEOUT  = 15
MAX_RETRIES       = 2

# The 7 dark pattern classes this project detects
DARK_PATTERN_CLASSES = [
    "urgency",                   # fake countdown timers
    "scarcity",                  # false low-stock warnings
    "hidden_costs",              # surprise fees at checkout
    "confirm_shaming",           # guilt-tripping opt-outs
    "trick_question",            # confusing pre-checked boxes
    "misdirection",              # visual distraction from key info
    "social_proof_manipulation", # inflated/fake review counts
]
