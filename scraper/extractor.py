"""
BeautifulSoup4 extraction logic.

Each extractor returns a flat dict of structured fields.
`extract_all_text_blocks()` pulls every visible text chunk for NLP use.
"""

import re
from bs4 import BeautifulSoup


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def extract_product_data(html: str, site: str, url: str) -> dict:
    """Parse raw HTML and return structured product data for a given site."""
    soup = BeautifulSoup(html, "lxml")

    extractors = {
        "flipkart": _extract_flipkart,
        "amazon":   _extract_amazon,
    }

    extractor = extractors.get(site)
    if not extractor:
        raise ValueError(f"No extractor defined for site: {site}")

    data = extractor(soup)
    data["url"]             = url
    data["site"]            = site
    data["raw_text_blocks"] = extract_all_text_blocks(soup)

    return data


# ---------------------------------------------------------------------------
# Site-specific extractors
# ---------------------------------------------------------------------------

def _extract_flipkart(soup: BeautifulSoup) -> dict:
    def get(selector: str) -> str | None:
        el = soup.select_one(selector)
        return el.get_text(strip=True) if el else None

    def get_many(selector: str) -> list[str]:
        return [el.get_text(strip=True) for el in soup.select(selector) if el.get_text(strip=True)]

    return {
        "title":          get("span.B_NuCI") or get("span.yhB1nd"),
        "price":          get("div._30jeq3") or get("div.Nx9bqj"),
        "original_price": get("div._3I9_wc") or get("div.yRaY8j"),
        "discount_pct":   get("div._3Ay6Sb") or get("div.UkUFwK"),
        "rating":         get("div._3LWZlK"),
        "rating_count":   get("span._2_R_DZ"),
        "highlights":     get_many("div._21Ahn li"),
        "badges":         get_many("div._1BHSNN span, span.yovRPz"),
        "stock_info":     get("div._16FRp0") or get("div._1dVbu9"),
        "urgency_text":   get("div.GKZGE0") or get("span._3D-Ukn"),
        "offers":         get_many("div._2WkVRV, div.WpzQrA"),
        "exchange_offer": get("div._2S-f5o"),
        "countdown":      None,   # Flipkart rarely exposes countdown in DOM
    }


def _extract_amazon(soup: BeautifulSoup) -> dict:
    def get(selector: str) -> str | None:
        el = soup.select_one(selector)
        return el.get_text(strip=True) if el else None

    def get_many(selector: str) -> list[str]:
        return [el.get_text(strip=True) for el in soup.select(selector) if el.get_text(strip=True)]

    return {
        "title":          get("span#productTitle"),
        "price":          get("span.a-price-whole"),
        "original_price": get("span.a-price.a-text-price span.a-offscreen"),
        "discount_pct":   get("span.savingPriceOverride"),
        "rating":         get("span.a-icon-alt"),
        "rating_count":   get("span#acrCustomerReviewText"),
        "highlights":     get_many("div#feature-bullets li span.a-list-item"),
        "badges":         get_many("span.a-badge-text"),
        "stock_info":     get("div#availability span"),
        "urgency_text":   get("span#limitedTimeOffer"),
        "offers":         get_many("div#sopp_feature_div li"),
        "exchange_offer": None,
        "countdown":      get("span#dealExpiry") or get("div#dealTimer"),
    }


# ---------------------------------------------------------------------------
# Generic text block extractor (used for NLP dataset building in Phase 2)
# ---------------------------------------------------------------------------

_NOISE_PATTERN = re.compile(r"^[\d\s₹%,.\-\/|]+$")
_IGNORE_TAGS   = {"script", "style", "meta", "link", "noscript", "head"}
_CONTENT_TAGS  = {"p", "span", "div", "li", "h1", "h2", "h3", "h4", "a", "strong", "em", "label"}


def extract_all_text_blocks(soup: BeautifulSoup) -> list[str]:
    """
    Return all human-readable text blocks from the page.

    Filters:
    - Removes script/style/meta noise
    - Keeps text between 6 and 400 characters
    - Drops strings that are pure numbers / punctuation
    - Deduplicates while preserving order
    """
    for tag in soup(_IGNORE_TAGS):
        tag.decompose()

    seen   = set()
    blocks = []

    for el in soup.find_all(_CONTENT_TAGS):
        # Only leaf-level or near-leaf text (avoid duplicating parent + child)
        text = el.get_text(separator=" ", strip=True)
        text = re.sub(r"\s+", " ", text)  # collapse whitespace

        if not (6 < len(text) < 400):
            continue
        if _NOISE_PATTERN.match(text):
            continue
        if text in seen:
            continue

        seen.add(text)
        blocks.append(text)

    return blocks
