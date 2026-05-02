"""
Phase 4 — Streamlit demo UI.

Run alongside FastAPI:
  Terminal 1: uvicorn api.main:app --port 8000
  Terminal 2: streamlit run app.py
"""

import httpx
import streamlit as st

API_URL   = "http://localhost:8000"
THRESHOLD = 0.4

PATTERN_META = {
    "urgency":                   {"icon": "⏱️", "color": "#FF4B4B"},
    "scarcity":                  {"icon": "📦", "color": "#FF8C00"},
    "hidden_costs":              {"icon": "💸", "color": "#FF4B4B"},
    "confirm_shaming":           {"icon": "😔", "color": "#9B59B6"},
    "trick_question":            {"icon": "❓", "color": "#E74C3C"},
    "misdirection":              {"icon": "👁️", "color": "#2980B9"},
    "social_proof_manipulation": {"icon": "👥", "color": "#27AE60"},
}

EXAMPLES = [
    "Only 2 left in stock! Deal ends in 01:23:00. Hurry before it's gone!",
    "10 lakh satisfied customers. India's most trusted brand. Rated 4.9 by 3 lakh buyers.",
    "No thanks, I don't want to save ₹5,000. Skip this amazing deal.",
    "Price shown excludes GST. Installation charges extra. Shipping fee applies.",
    "Yes, auto-enroll me in the loyalty program (pre-selected by default).",
    "Lightning Deal: 87% claimed. Only 15 units at this price. Selling fast!",
]

# ---------------------------------------------------------------------------
# Page config
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="Dark Pattern Buster",
    page_icon="🕵️",
    layout="wide",
)

st.markdown("""
<style>
    .pattern-card {
        padding: 12px 16px;
        border-radius: 8px;
        margin-bottom: 8px;
        border-left: 4px solid;
    }
    .flagged   { background: #fff0f0; border-color: #FF4B4B; }
    .safe      { background: #f0fff0; border-color: #27AE60; }
    .conf-bar  { height: 8px; border-radius: 4px; background: #eee; margin-top:4px; }
    .conf-fill { height: 8px; border-radius: 4px; }
</style>
""", unsafe_allow_html=True)

# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------
with st.sidebar:
    st.image("https://em-content.zobj.net/source/twitter/376/detective_1f575-fe0f.png", width=80)
    st.title("Dark Pattern Buster")
    st.caption("BERT-powered dark pattern detection for e-commerce")

    st.divider()
    threshold = st.slider("Detection threshold", 0.1, 0.9, THRESHOLD, 0.05,
                          help="Lower = more sensitive, Higher = more conservative")

    st.divider()
    st.subheader("📘 Pattern Guide")
    for name, meta in PATTERN_META.items():
        st.markdown(f"{meta['icon']} **{name.replace('_', ' ').title()}**")

    # Model health
    st.divider()
    try:
        r = httpx.get(f"{API_URL}/health", timeout=3)
        m = r.json()["model"]
        st.success(f"Model online · F1={m['val_f1']:.3f}")
    except Exception:
        st.error("API offline — start uvicorn first")


# ---------------------------------------------------------------------------
# Main area
# ---------------------------------------------------------------------------
st.header("🕵️ Dark Pattern Detector")
st.caption("Paste product listing text below to detect deceptive design patterns.")

# Example buttons
st.subheader("Try an example")
cols = st.columns(3)
for i, ex in enumerate(EXAMPLES):
    if cols[i % 3].button(ex[:45] + "…", key=f"ex_{i}"):
        st.session_state["input_text"] = ex

# Text input
user_text = st.text_area(
    "Product listing text",
    value=st.session_state.get("input_text", ""),
    height=120,
    placeholder="e.g. Only 3 left! Deal ends in 2 hours. 5 lakh happy customers...",
)

analyze = st.button("🔍 Analyze", type="primary", use_container_width=True)

# ---------------------------------------------------------------------------
# Prediction
# ---------------------------------------------------------------------------
if analyze and user_text.strip():
    with st.spinner("Analyzing..."):
        try:
            resp = httpx.post(
                f"{API_URL}/predict",
                json={"text": user_text, "threshold": threshold},
                timeout=30,
            )
            resp.raise_for_status()
            data = resp.json()
        except httpx.ConnectError:
            st.error("Cannot reach API. Run: `uvicorn api.main:app --port 8000`")
            st.stop()
        except Exception as e:
            st.error(f"API error: {e}")
            st.stop()

    flagged = data["flagged_patterns"]
    scores  = data["scores"]

    # Summary banner
    if flagged:
        st.error(f"⚠️ {len(flagged)} dark pattern(s) detected: **{', '.join(flagged)}**")
    else:
        st.success("✅ No dark patterns detected above threshold")

    st.divider()

    # Two columns: scores + details
    col1, col2 = st.columns([1, 1])

    with col1:
        st.subheader("Confidence Scores")
        for s in scores:
            meta     = PATTERN_META.get(s["pattern"], {"icon": "•", "color": "#999"})
            css_cls  = "flagged" if s["flagged"] else "safe"
            pct      = int(s["confidence"] * 100)
            bar_w    = int(s["confidence"] * 100)
            color    = meta["color"] if s["flagged"] else "#27AE60"

            st.markdown(f"""
            <div class="pattern-card {css_cls}">
              <strong>{meta['icon']} {s['pattern'].replace('_',' ').title()}</strong>
              &nbsp;&nbsp;<code>{s['confidence']:.3f}</code>
              {"🚩" if s['flagged'] else "✓"}
              <div class="conf-bar">
                <div class="conf-fill" style="width:{bar_w}%;background:{color};"></div>
              </div>
            </div>
            """, unsafe_allow_html=True)

    with col2:
        st.subheader("Pattern Explanations")
        descs = {
            "urgency":                   "Fake countdown timers pressure users into impulse purchases.",
            "scarcity":                  "False low-stock warnings create artificial FOMO.",
            "hidden_costs":              "Fees hidden until late in checkout inflate final price.",
            "confirm_shaming":           "Opt-out buttons use guilt-inducing language.",
            "trick_question":            "Confusing checkboxes auto-enroll users in unwanted services.",
            "misdirection":              "Visual design distracts attention from important information.",
            "social_proof_manipulation": "Inflated or fabricated review counts fake trustworthiness.",
        }
        if flagged:
            for p in flagged:
                meta = PATTERN_META.get(p, {"icon": "•"})
                st.warning(f"{meta['icon']} **{p.replace('_',' ').title()}**\n\n{descs.get(p,'')}")
        else:
            st.info("No dark patterns flagged at this threshold.\nTry lowering the threshold in the sidebar.")

elif analyze:
    st.warning("Please enter some text to analyze.")
