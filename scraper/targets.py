"""
CSS selector configs for each supported e-commerce site.
When a site updates its DOM, only this file needs changing.
"""

TARGETS: dict[str, dict] = {
    "flipkart": {
        "search_url": "https://www.flipkart.com/search?q={query}",
        # Search results page
        "product_cards":  "div._1AtVbE, div.tUxRFH",
        "product_links":  "a._1fQZEK, a.s1Q9rs, a.CGtC98",
        # Product detail page
        "title":          "span.B_NuCI, span.yhB1nd",
        "price":          "div._30jeq3, div.Nx9bqj",
        "original_price": "div._3I9_wc, div.yRaY8j",
        "discount_pct":   "div._3Ay6Sb, div.UkUFwK",
        "rating":         "div._3LWZlK",
        "rating_count":   "span._2_R_DZ",
        "highlights":     "div._21Ahn li",
        "badges":         "div._1BHSNN span, span.yovRPz",
        "stock_info":     "div._16FRp0, div._1dVbu9",
        "urgency_text":   "div.GKZGE0, span._3D-Ukn",
        "offers":         "div._2WkVRV, div.WpzQrA",
        "exchange_offer": "div._2S-f5o",
    },
    "amazon": {
        "search_url": "https://www.amazon.in/s?k={query}",
        # Search results page
        "product_cards": "div[data-component-type='s-search-result']",
        "product_links": "h2 a.a-link-normal",
        # Product detail page
        "title":          "span#productTitle",
        "price":          "span.a-price-whole",
        "original_price": "span.a-price.a-text-price span.a-offscreen",
        "discount_pct":   "span.savingPriceOverride",
        "rating":         "span.a-icon-alt",
        "rating_count":   "span#acrCustomerReviewText",
        "highlights":     "div#feature-bullets li span.a-list-item",
        "badges":         "span.a-badge-text",
        "stock_info":     "div#availability span",
        "urgency_text":   "span#limitedTimeOffer, div#dealTimer",
        "offers":         "div#sopp_feature_div li",
        "countdown":      "span#dealExpiry",
    },
}

# Queries that tend to surface dark patterns (price pressure, scarcity, urgency)
SEARCH_QUERIES: list[str] = [
    "laptop",
    "smartphone",
    "headphones",
    "smartwatch",
    "shoes",
    "bag",
    "camera",
    "tablet",
    "monitor",
    "gaming keyboard",
]
