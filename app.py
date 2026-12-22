import base64
import io
import json
import re
import urllib.parse
from groq import Groq, RateLimitError
from PIL import Image, ImageOps
import requests
import streamlit as st
from config.prompts import (
    LAPTOP_SYSTEM_PROMPT,
    RECOGNITION_SYSTEM_PROMPT,
    SURVIVAL_SCENARIOS,
    SURVIVAL_SYSTEM_PROMPT,
)
from ml_engine import (
    infer_user_profile,
    parse_history_json,
    record_search,
    similar_past_searches,
)

st.set_page_config(page_title="NEXUS // AI Suite", layout="wide")

if "user_history" not in st.session_state:
    st.session_state.user_history = []
if "ui_mode" not in st.session_state:
    st.session_state.ui_mode = "Dark"

MAX_UPLOAD_MB = 15
TARGET_B64_CHARS = 180_000  # ~135 KB compressed payload for Groq free-tier TPM
MAX_VISION_DIM = 512        # Caps pixel tile tokens sent to Groq vision

MODULES = {
    "💻 Laptop Lab": {
        "key": "laptop",
        "accent_dark": "#38bdf8",
        "accent_light": "#0284c7",
        "glow": "rgba(56, 189, 248, 0.28)",
        "bg_photo": "https://images.unsplash.com/photo-1498050108023-c5249f4df085?w=1800&q=80",
        "hero_photo": "https://images.unsplash.com/photo-1518770660439-4636190af475?w=1400&q=80",
        "overlay_dark": "rgba(7, 15, 28, 0.80)",
        "overlay_light": "rgba(240, 249, 255, 0.84)",
        "surface_dark": "rgba(10, 22, 38, 0.86)",
        "surface_light": "rgba(255, 255, 255, 0.90)",
        "badge": "TECH LAB // HARDWARE ARCHITECTURE",
        "subtitle": "Visual device-first matching with abilities, limitations, and exact Pakistan + global buying spots.",
    },
    "🧭 Survival Field": {
        "key": "survival",
        "accent_dark": "#f59e0b",
        "accent_light": "#b45309",
        "glow": "rgba(245, 158, 11, 0.28)",
        "bg_photo": "https://images.unsplash.com/photo-1464822759023-fed622ff2c3b?w=1800&q=80",
        "hero_photo": "https://images.unsplash.com/photo-1501785888041-af3ef285b470?w=1400&q=80",
        "overlay_dark": "rgba(20, 14, 7, 0.76)",
        "overlay_light": "rgba(255, 251, 235, 0.82)",
        "surface_dark": "rgba(28, 20, 10, 0.86)",
        "surface_light": "rgba(255, 255, 255, 0.90)",
        "badge": "FIELD OPS // MOUNTAIN & SURVIVAL",
        "subtitle": "Nature-ready field plans, everyday essentials, where to buy gear, zero-tech contingencies, and civilian rescue safety.",
    },
    "🛡️ Device & Weapon OSINT": {
        "key": "osint",
        "accent_dark": "#f43f5e",
        "accent_light": "#be123c",
        "glow": "rgba(244, 63, 94, 0.28)",
        "bg_photo": "https://images.unsplash.com/photo-1518709268805-4e9042af9f23?w=1800&q=80",
        "hero_photo": "https://images.unsplash.com/photo-1451187580459-43490279c0fa?w=1400&q=80",
        "overlay_dark": "rgba(22, 8, 14, 0.82)",
        "overlay_light": "rgba(255, 241, 242, 0.84)",
        "surface_dark": "rgba(30, 12, 20, 0.86)",
        "surface_light": "rgba(255, 255, 255, 0.90)",
        "badge": "OSINT BRIEF // TACTICAL RECOGNITION",
        "subtitle": "Origin country flags, historical deployment, part breakdown, and civilian self-protection & bystander safety.",
    },
    "📊 History & ML": {
        "key": "history",
        "accent_dark": "#10b981",
        "accent_light": "#047857",
        "glow": "rgba(16, 185, 129, 0.28)",
        "bg_photo": "https://images.unsplash.com/photo-1441974231531-c6227db76b6e?w=1800&q=80",
        "hero_photo": "https://images.unsplash.com/photo-1470071459604-3b5ec3a7fe05?w=1400&q=80",
        "overlay_dark": "rgba(7, 22, 17, 0.80)",
        "overlay_light": "rgba(236, 253, 245, 0.84)",
        "surface_dark": "rgba(9, 26, 20, 0.86)",
        "surface_light": "rgba(255, 255, 255, 0.90)",
        "badge": "ML ENGINE // PERSISTENT MEMORY",
        "subtitle": "Active TF-IDF similarity profiling, learned interest signals, and private session archive.",
    },
}

LAPTOP_VISUALS = [
    ("Ultrabook / Coding", "https://images.unsplash.com/photo-1517336714731-489689fd1ca8?w=600&q=80"),
    ("Workstation / VMs", "https://images.unsplash.com/photo-1593642632823-8f785ba67e45?w=600&q=80"),
    ("Performance / Lab", "https://images.unsplash.com/photo-1603302576837-37561b2e2302?w=600&q=80"),
]

SURVIVAL_VISUALS = [
    ("Multi-tool & Fire", "https://images.unsplash.com/photo-1504280390367-361c6d9f38f4?w=600&q=80", "survival multitool fire starter"),
    ("Water Filter & Pack", "https://images.unsplash.com/photo-1551632811-561732d1e306?w=600&q=80", "portable water filter hiking"),
    ("Solar Power & Headlamp", "https://images.unsplash.com/photo-1464822759023-fed622ff2c3b?w=600&q=80", "solar power bank camping headlamp"),
]

OSINT_REF_VISUALS = [
    ("Optics & Sensors", "https://images.unsplash.com/photo-1516035069371-29a1b244cc32?w=600&q=80"),
    ("Field Communications", "https://images.unsplash.com/photo-1581092160607-ee22621dd758?w=600&q=80"),
]


@st.cache_data(ttl=3600, show_spinner=False)
def fetch_wiki_image(query: str, strict_match: bool = False) -> str:
    """Fetch a Wikipedia thumbnail. When strict_match=True, return '' if the title doesn't match the query."""
    if not query or not query.strip():
        return ""
    q_clean = query.strip()
    headers = {"User-Agent": "NEXUS-AI-Suite/1.0 (Educational Demo)"}
    try:
        resp = requests.get(
            "https://en.wikipedia.org/w/api.php",
            params={
                "action": "query",
                "titles": q_clean,
                "prop": "pageimages",
                "format": "json",
                "pithumbsize": 600,
                "redirects": 1,
            },
            headers=headers,
            timeout=5,
        )
        pages = resp.json().get("query", {}).get("pages", {})
        for page in pages.values():
            if page.get("missing") is not None:
                continue
            thumb = page.get("thumbnail", {}).get("source")
            if thumb:
                return thumb

        if strict_match:
            return ""

        search_resp = requests.get(
            "https://en.wikipedia.org/w/api.php",
            params={
                "action": "query",
                "generator": "search",
                "gsrsearch": q_clean,
                "gsrlimit": 3,
                "prop": "pageimages",
                "format": "json",
                "pithumbsize": 600,
            },
            headers=headers,
            timeout=5,
        )
        s_pages = search_resp.json().get("query", {}).get("pages", {})
        for page in sorted(s_pages.values(), key=lambda p: p.get("index", 99)):
            thumb = page.get("thumbnail", {}).get("source")
            if thumb:
                return thumb
    except Exception:
        pass
    return ""


def parse_json_response(raw: str) -> dict | None:
    if not raw:
        return None
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip(), flags=re.IGNORECASE)
    try:
        data = json.loads(cleaned)
        return data if isinstance(data, dict) else None
    except Exception:
        match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if match:
            try:
                data = json.loads(match.group(0))
                return data if isinstance(data, dict) else None
            except Exception:
                return None
    return None


def apply_theme(t: dict, mode: str) -> None:
    is_light = mode == "Light"
    accent = t["accent_light"] if is_light else t["accent_dark"]
    overlay = t["overlay_light"] if is_light else t["overlay_dark"]
    surface = t["surface_light"] if is_light else t["surface_dark"]
    hero_overlay = (
        "linear-gradient(115deg, rgba(255,255,255,0.92) 45%, rgba(255,255,255,0.55))"
        if is_light
        else "linear-gradient(115deg, rgba(6,10,16,0.90) 45%, rgba(6,10,16,0.50))"
    )
    text_main = "#0f172a" if is_light else "#f8fafc"
    text_muted = "#334155" if is_light else "#cbd5e1"
    input_bg = "rgba(255, 255, 255, 0.92)" if is_light else "rgba(15, 23, 42, 0.88)"
    input_border = "rgba(15, 23, 42, 0.22)" if is_light else "rgba(255, 255, 255, 0.22)"
    pill_bg = "rgba(255, 255, 255, 0.72)" if is_light else "rgba(15, 23, 42, 0.65)"
    pill_border = "rgba(15, 23, 42, 0.16)" if is_light else "rgba(255, 255, 255, 0.20)"
    sidebar_bg = "rgba(241, 245, 249, 0.92)" if is_light else "rgba(11, 15, 23, 0.92)"
    btn_text = "#ffffff" if is_light else "#05070a"
    card_shadow = "0 10px 28px rgba(15, 23, 42, 0.10)" if is_light else "0 12px 32px rgba(0,0,0,0.45)"

    st.markdown(
        f"""
        <style>
        .stApp {{
            background-image: linear-gradient({overlay}, {overlay}), url("{t['bg_photo']}");
            background-size: cover;
            background-position: center;
            background-attachment: fixed;
            color: {text_main};
        }}
        section[data-testid="stSidebar"] {{
            background-color: {sidebar_bg};
            backdrop-filter: blur(12px);
            border-right: 1px solid {input_border};
        }}
        section[data-testid="stSidebar"] * {{
            color: {text_main};
        }}
        label, p, span, h1, h2, h3, h4, h5, li, div[data-testid="stMarkdownContainer"] {{
            color: {text_main};
        }}
        .stCaption, small {{
            color: {text_muted} !important;
        }}
        .nexus-hero {{
            border: 1px solid {accent}99;
            box-shadow: 0 14px 38px {t["glow"]};
            background-image: {hero_overlay}, url("{t['hero_photo']}");
            background-size: cover;
            background-position: center;
            border-radius: 18px;
            padding: 28px 32px;
            margin-bottom: 18px;
            backdrop-filter: blur(10px);
        }}
        .nexus-badge {{
            display: inline-block;
            padding: 4px 12px;
            border-radius: 999px;
            font-size: 11px;
            font-weight: 800;
            letter-spacing: 0.08em;
            color: {btn_text};
            background: {accent};
            margin-bottom: 10px;
        }}
        .nexus-card {{
            position: relative;
            border: 1px solid {accent}55;
            background: {surface};
            backdrop-filter: blur(10px);
            box-shadow: {card_shadow};
            border-radius: 14px;
            padding: 16px 20px;
            margin: 10px 0 16px 0;
            color: {text_main};
            transition: transform 0.2s ease, border-color 0.2s ease, box-shadow 0.2s ease;
        }}
        .nexus-card:hover {{
            transform: translateY(-2px);
            border-color: {accent};
            box-shadow: 0 12px 32px {t["glow"]};
        }}
        .nexus-card-title {{
            font-size: 12px;
            font-weight: 800;
            color: {accent};
            letter-spacing: 0.06em;
            text-transform: uppercase;
            margin-bottom: 6px;
        }}
        .osint-flag {{
            position: absolute;
            top: 14px;
            right: 16px;
            text-align: right;
        }}
        .osint-flag img {{
            width: 58px;
            border-radius: 6px;
            border: 1px solid {input_border};
            box-shadow: 0 4px 12px rgba(0,0,0,0.28);
        }}
        .osint-flag span {{
            display: block;
            font-size: 11px;
            font-weight: 700;
            color: {text_muted};
            margin-top: 3px;
        }}
        .buy-pill {{
            display: inline-block;
            padding: 5px 11px;
            margin: 4px 6px 0 0;
            border-radius: 8px;
            border: 1px solid {accent}88;
            color: {text_main} !important;
            text-decoration: none;
            font-size: 12px;
            font-weight: 600;
            background: {pill_bg};
            transition: all 0.15s ease;
        }}
        .buy-pill:hover {{
            background: {accent};
            color: {btn_text} !important;
        }}
        div[role="radiogroup"] {{
            gap: 10px;
            margin-bottom: 14px;
        }}
        div[role="radiogroup"] > label {{
            background: {pill_bg};
            backdrop-filter: blur(8px);
            border: 1px solid {pill_border};
            border-radius: 10px;
            padding: 8px 16px !important;
            color: {text_main} !important;
            transition: all 0.15s ease;
        }}
        div[role="radiogroup"] > label:hover {{
            border-color: {accent};
            background: {t["glow"]};
        }}
        .stTextInput input, .stTextArea textarea, .stNumberInput input, div[data-baseweb="select"] > div {{
            background-color: {input_bg} !important;
            border: 1px solid {input_border} !important;
            color: {text_main} !important;
            border-radius: 10px !important;
        }}
        div[data-testid="stFileUploader"] section {{
            background-color: {input_bg} !important;
            border: 1px dashed {accent}88 !important;
            color: {text_main} !important;
            border-radius: 12px !important;
        }}
        div.stButton > button {{
            background: {accent} !important;
            color: {btn_text} !important;
            font-weight: 800 !important;
            border: none !important;
            border-radius: 10px !important;
            padding: 0.55rem 1.4rem !important;
            box-shadow: 0 4px 18px {t["glow"]};
            transition: transform 0.15s ease, filter 0.15s ease;
        }}
        div.stButton > button:hover {{
            transform: translateY(-1px);
            filter: brightness(1.08);
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def encode_image_compact(uploaded_file) -> tuple[str, str, int, tuple[int, int]]:
    """Resize down to max 512px (to reduce vision tile tokens) and compress under TARGET_B64_CHARS."""
    raw_bytes = uploaded_file.getvalue()
    if not raw_bytes:
        raise ValueError("Uploaded file is empty.")
    if len(raw_bytes) > MAX_UPLOAD_MB * 1024 * 1024:
        raise ValueError(f"File exceeds {MAX_UPLOAD_MB} MB limit.")

    try:
        img = Image.open(io.BytesIO(raw_bytes))
        img = ImageOps.exif_transpose(img)
        if img.mode != "RGB":
            img = img.convert("RGB")
    except Exception as e:
        raise ValueError(f"Could not read image file: {e}")

    width, height = img.size
    longest_side = max(width, height)
    scale = min(1.0, MAX_VISION_DIM / longest_side)

    data = b""
    b64 = ""
    final_size = (width, height)

    for quality in (72, 62, 52, 42, 34):
        new_w = max(256, int(width * scale))
        new_h = max(256, int(height * scale))
        work = img.resize((new_w, new_h), Image.Resampling.LANCZOS)

        buf = io.BytesIO()
        work.save(buf, format="JPEG", quality=quality, optimize=True)
        data = buf.getvalue()
        b64 = base64.b64encode(data).decode("utf-8")
        final_size = (new_w, new_h)

        if len(b64) <= TARGET_B64_CHARS:
            return b64, "image/jpeg", len(data), final_size

        scale *= 0.80

    return b64, "image/jpeg", len(data), final_size


def buy_links(query: str, label: str = "Search Online", include_pk_stores: bool = False) -> str:
    q = urllib.parse.quote_plus(query)
    pk_html = ""
    if include_pk_stores:
        pk_html = (
            f'<a class="buy-pill" href="https://www.paklap.pk/catalogsearch/result/?q={q}" target="_blank">💻 PakLap</a>'
            f'<a class="buy-pill" href="https://www.czone.com.pk/search.aspx?kw={q}" target="_blank">🖥️ Czone</a>'
        )
    return (
        f'<a class="buy-pill" href="https://www.daraz.pk/catalog/?q={q}" target="_blank">🛍️ Daraz: {label}</a>'
        f"{pk_html}"
        f'<a class="buy-pill" href="https://www.amazon.com/s?k={q}" target="_blank">🛒 Amazon</a>'
        f'<a class="buy-pill" href="https://www.google.com/search?tbm=shop&q={q}" target="_blank">🔍 Google Shopping</a>'
    )


def get_client() -> Groq:
    api_key = st.secrets.get("GROQ_API_KEY", "")
    if not api_key:
        st.error("Missing GROQ_API_KEY in Streamlit Secrets.")
        st.stop()
    return Groq(api_key=api_key)


TEXT_MODEL = st.secrets.get("GROQ_TEXT_MODEL", "openai/gpt-oss-120b")
VISION_MODEL = st.secrets.get("GROQ_VISION_MODEL", "qwen/qwen3.8-27b")

history = st.session_state.user_history
profile = infer_user_profile(history)

with st.sidebar:
    st.markdown("### Appearance")
    st.session_state.ui_mode = st.radio(
        "Theme Mode",
        ["Dark", "Light"],
        index=0 if st.session_state.ui_mode == "Dark" else 1,
        horizontal=True,
    )
    st.divider()
    st.markdown("### Active ML Profile")
    st.metric("Saved Searches", len(history))
    st.write(f"**Preferred Module:** {profile['preferred_tab']}")
    st.write(f"**Top Interests:** {', '.join(profile['top_tags']) or 'Learning...'}")
    st.caption(f"Fallback focus: {profile['fallback_focus']}")

    imported = st.file_uploader("Import History (JSON)", type=["json"], key="import_history")
    if imported is not None:
        parsed = parse_history_json(imported.getvalue().decode("utf-8", errors="ignore"))
        if parsed:
            st.session_state.user_history = parsed
            history = parsed
            profile = infer_user_profile(history)
            st.success("Imported your private history.")

    if history:
        st.download_button(
            "Export History (JSON)",
            data=json.dumps(history, indent=2),
            file_name="nexus_search_history.json",
            mime="application/json",
            use_container_width=True,
        )
        if st.button("Clear My History", key="btn_clear_history", use_container_width=True):
            st.session_state.user_history = []
            st.rerun()

selected = st.radio(
    "Navigation",
    list(MODULES.keys()),
    horizontal=True,
    label_visibility="collapsed",
)
theme = MODULES[selected]
apply_theme(theme, st.session_state.ui_mode)

hero_title_color = "#0f172a" if st.session_state.ui_mode == "Light" else "#ffffff"
hero_sub_color = "#334155" if st.session_state.ui_mode == "Light" else "#e2e8f0"

st.markdown(
    f"""
    <div class="nexus-hero">
        <span class="nexus-badge">{theme["badge"]}</span>
        <h1 style="margin:0; font-size:2.1rem; color:{hero_title_color};">NEXUS // AI Command Suite</h1>
        <p style="margin:6px 0 0; color:{hero_sub_color}; font-size:0.98rem;">{theme["subtitle"]}</p>
    </div>
    """,
    unsafe_allow_html=True,
)

# ------------------------------------------------------------------
# MODULE 1: LAPTOP LAB
# ------------------------------------------------------------------
if theme["key"] == "laptop":
    st.markdown(
        '<div class="nexus-card"><div class="nexus-card-title">Step 1 — Choose Device Type & Parameters</div>'
        "Pick your device type first, then enter your field, desired specs, and location for recommendations with abilities, compromising points, and exact Pakistan + global buying spots.</div>",
        unsafe_allow_html=True,
    )
    device_type = st.selectbox(
        "What kind of device do you want?",
        [
            "Laptop (General / Student)",
            "Ultrabook (Lightweight & Long Battery)",
            "Workstation Laptop (VMs / CAD / Heavy Compute)",
            "Gaming Laptop (Dedicated GPU)",
            "2-in-1 Convertible / Touch Laptop",
            "MacBook / macOS Laptop",
            "Desktop PC / Mini PC",
        ],
    )
    c1, c2, c3 = st.columns(3)
    budget = c1.number_input("Budget", min_value=10000, value=150000, step=5000)
    currency = c2.selectbox("Currency", ["PKR", "USD", "EUR", "GBP", "AED"])
    priority = c3.select_slider("Priority", ["Battery", "Balanced", "Performance"], value="Balanced")

    c4, c5 = st.columns(2)
    major = c4.text_input("Field / Purpose / Work", placeholder="e.g., Cybersecurity labs, VMs, C++, video editing")
    location = c5.text_input("Where do you live? (City, Country)", placeholder="e.g., Kharian, Pakistan")

    specs = st.text_area(
        "Specifications you want / constraints",
        placeholder="e.g., 16GB+ RAM, 512GB SSD, Linux-friendly, matte screen, backlit keyboard",
    )

    if st.button("Generate Tech Recommendation", key="btn_laptop"):
        if not major.strip():
            st.warning("Enter your field, purpose, or workload first.")
        else:
            client = get_client()
            prompt = (
                f"Device type: {device_type}\n"
                f"Budget: {budget} {currency} | Priority: {priority}\n"
                f"Field / Purpose / Work: {major}\n"
                f"Desired Specifications: {specs or 'None specified'}\n"
                f"User Location: {location or 'Kharian, Pakistan'}\n"
                f"Learned user tags: {', '.join(profile['top_tags'])}"
            )
            try:
                with st.spinner("Matching devices..."):
                    resp = client.chat.completions.create(
                        model=TEXT_MODEL,
                        messages=[
                            {"role": "system", "content": LAPTOP_SYSTEM_PROMPT},
                            {"role": "user", "content": prompt},
                        ],
                    )
                raw = resp.choices[0].message.content or ""
                data = parse_json_response(raw)

                if data and data.get("models"):
                    st.success(data.get("headline", "Top Matched Devices"))
                    if data.get("quick_tip"):
                        st.info(f"💡 **Quick Tip:** {data['quick_tip']}")

                    for idx, m in enumerate(data["models"]):
                        img_url = fetch_wiki_image(m.get("wiki_query", ""), strict_match=True)

                        with st.container():
                            if img_url:
                                col_img, col_body = st.columns([1, 2])
                                with col_img:
                                    st.image(img_url, caption=m.get("name", "Device"), use_container_width=True)
                                    st.markdown(
                                        f'<span class="nexus-badge">{m.get("badge", "Match")}</span>',
                                        unsafe_allow_html=True,
                                    )
                            else:
                                col_body = st.container()

                            with col_body:
                                if not img_url:
                                    st.markdown(
                                        f'<span class="nexus-badge">{m.get("badge", "Match")}</span>',
                                        unsafe_allow_html=True,
                                    )
                                st.markdown(f"### {m.get('name', 'Recommended Device')} — `{m.get('price_estimate', '')}`")
                                st.caption(m.get("specs", ""))
                                st.write(m.get("why_it_fits", ""))

                                abilities = m.get("abilities", [])
                                lims = m.get("limitations", [])
                                c_ab, c_lim = st.columns(2)
                                with c_ab:
                                    st.markdown(
                                        '<div class="nexus-card" style="padding:10px 14px; margin:6px 0;">'
                                        '<div class="nexus-card-title">✅ Abilities & Strengths</div>'
                                        + ("<br>".join(f"• {a}" for a in abilities) if abilities else "—")
                                        + "</div>",
                                        unsafe_allow_html=True,
                                    )
                                with c_lim:
                                    st.markdown(
                                        '<div class="nexus-card" style="padding:10px 14px; margin:6px 0;">'
                                        '<div class="nexus-card-title">⚠️ Compromising Points / Limitations</div>'
                                        + ("<br>".join(f"• {l}" for l in lims) if lims else "—")
                                        + "</div>",
                                        unsafe_allow_html=True,
                                    )

                                st.markdown(
                                    f'<div class="nexus-card" style="padding:12px 14px; margin:8px 0;">'
                                    f'<div class="nexus-card-title">📍 Where to Buy</div>'
                                    f'<strong>🇵🇰 Pakistan:</strong> {m.get("buy_pakistan", "Dubai Plaza Rawalpindi, Blue Area Islamabad, Hafeez Centre Lahore, PakLap, Czone, Daraz")}<br>'
                                    f'<strong>🌍 Global:</strong> {m.get("buy_global", "Amazon, Best Buy, B&H, Newegg")}'
                                    f"</div>",
                                    unsafe_allow_html=True,
                                )
                                st.markdown(
                                    buy_links(m.get("name", major), m.get("name", "Search"), include_pk_stores=True),
                                    unsafe_allow_html=True,
                                )
                        st.divider()

                    if data.get("in_person_checklist"):
                        with st.expander("✅ In-Person Buying Checklist"):
                            for item in data["in_person_checklist"]:
                                st.checkbox(item, key=f"chk_lap_{item[:20]}")
                    summary_text = data.get("headline", raw[:500])
                else:
                    st.markdown(raw)
                    summary_text = raw

                st.session_state.user_history = record_search(
                    st.session_state.user_history,
                    "Laptop Lab",
                    f"{device_type} - {major} ({budget} {currency})",
                    [device_type, currency, priority, major, location],
                    summary_text,
                )
                matches = similar_past_searches(major, st.session_state.user_history[:-1])
                if matches:
                    st.info("Related past searches: " + ", ".join(m["query"] for m in matches))
            except RateLimitError:
                st.warning("Groq text rate/quota limit hit. Wait ~60s and retry.")
    else:
        st.markdown("#### Reference Hardware Classes")
        cols = st.columns(3)
        for col, (label, img_url) in zip(cols, LAPTOP_VISUALS):
            with col:
                st.image(img_url, caption=label, use_container_width=True)
                st.markdown(buy_links(f"{label} laptop {budget} {currency}", label, include_pk_stores=True), unsafe_allow_html=True)

# ------------------------------------------------------------------
# MODULE 2: SURVIVAL FIELD
# ------------------------------------------------------------------
elif theme["key"] == "survival":
    st.markdown(
        '<div class="nexus-card"><div class="nexus-card-title">Mountain & Field Mission Brief</div>'
        "Select from 16 environments to get interactive checklists, everyday essentials, <strong>where to buy gear</strong>, zero-tech survival, and <strong>civilian protection & rescue tips</strong>.</div>",
        unsafe_allow_html=True,
    )
    c1, c2, c3 = st.columns(3)
    scenario = c1.selectbox("Scenario / Environment (16)", SURVIVAL_SCENARIOS)
    duration = c2.slider("Duration (days)", 1, 30, 3)
    max_weight = c3.number_input("Max pack weight (kg)", min_value=1.0, value=10.0, step=0.5)

    c4, c5 = st.columns(2)
    current_place = c4.text_input("Current location (optional)", placeholder="e.g., Kharian, Pakistan")
    dest_place = c5.text_input("Destination country / place", placeholder="e.g., Gilgit-Baltistan / Alpine trail")

    c6, c7 = st.columns(2)
    budget_text = c6.text_input("Budget (free text)", placeholder="e.g., 45,000 PKR or $180 flexible")
    power_access = c7.selectbox("Power access", ["None", "Solar trickle", "Vehicle 12V", "Intermittent grid"])

    extra_eco = st.text_area(
        "Additional ecosystem / environment notes",
        placeholder="e.g., rocky river valley, night fog, altitude",
    )

    st.markdown("#### Essential Gear & Online Buying Links")
    scols = st.columns(3)
    for col, (label, img_url, q_term) in zip(scols, SURVIVAL_VISUALS):
        with col:
            st.image(img_url, caption=label, use_container_width=True)
            st.markdown(buy_links(q_term, label), unsafe_allow_html=True)

    if st.button("Build Adaptive Survival Plan", key="btn_survival"):
        client = get_client()
        prompt = (
            f"Scenario: {scenario} | Duration: {duration}d | Max weight: {max_weight}kg | Power: {power_access}\n"
            f"Current location: {current_place or 'Kharian, Pakistan'} | Destination: {dest_place or 'Not specified'}\n"
            f"Budget: {budget_text or 'Not specified'} | Extra ecosystem: {extra_eco or 'None'}\n"
            f"ML Profile: top_tags={profile['top_tags']}, fallback_focus={profile['fallback_focus']}"
        )
        try:
            with st.spinner("Building interactive field plan & essentials checklist..."):
                resp = client.chat.completions.create(
                    model=TEXT_MODEL,
                    messages=[
                        {"role": "system", "content": SURVIVAL_SYSTEM_PROMPT},
                        {"role": "user", "content": prompt},
                    ],
                )
            raw = resp.choices[0].message.content or ""
            data = parse_json_response(raw)

            if data:
                st.success(f"🧭 {data.get('headline', scenario)}")
                st.markdown(
                    f'<div class="nexus-card"><div class="nexus-card-title">Terrain & Weather Reality</div>'
                    f"{data.get('terrain_reality', '')}</div>",
                    unsafe_allow_html=True,
                )

                st.markdown("#### 🎒 Common Yet Crucial Everyday Essentials to Bring")
                ecols = st.columns(2)
                for idx, e in enumerate(data.get("common_essentials", [])):
                    with ecols[idx % 2]:
                        st.markdown(f"✅ **{e.get('item', '')}** — {e.get('why', '')}")

                if data.get("gear_loadout"):
                    st.markdown("#### ⚖️ Recommended Gear Loadout & Availability")
                    st.dataframe(data["gear_loadout"], use_container_width=True, hide_index=True)

                wtb = data.get("where_to_buy_summary", {})
                st.markdown(
                    f'<div class="nexus-card"><div class="nexus-card-title">🛒 Where to Buy This Gear</div>'
                    f'<strong>🇵🇰 Pakistan:</strong> {wtb.get("pakistan", "Saddar Rawalpindi, Raja Bazaar, Shah Alam Market Lahore, Jinnah Super Islamabad, trekking shops in Gilgit/Skardu, Daraz.pk")}<br>'
                    f'<strong>🌍 Global:</strong> {wtb.get("global", "Amazon, Decathlon, REI, Backcountry, local outdoor outfitters")}'
                    f"</div>",
                    unsafe_allow_html=True,
                )

                ovl = data.get("origin_vs_local", {})
                c_home, c_dest = st.columns(2)
                with c_home:
                    with st.expander("🏠 Pack From Home", expanded=True):
                        for item in ovl.get("pack_from_home", []):
                            st.write(f"• {item}")
                with c_dest:
                    with st.expander("📍 Source Near Destination", expanded=True):
                        for item in ovl.get("buy_near_destination", []):
                            st.write(f"• {item}")

                if data.get("civilian_protection_tips"):
                    with st.expander("🛡️ Civilian Protection & Helping Others in Danger", expanded=True):
                        for tip in data["civilian_protection_tips"]:
                            st.info(tip)

                if data.get("zero_tech_protocols"):
                    with st.expander("🔥 Zero-Tech / Natural Contingency Protocols"):
                        for z in data["zero_tech_protocols"]:
                            st.markdown(f"**{z.get('skill', '')}:** {z.get('action', '')}")

                if data.get("top_mistakes"):
                    st.warning("⚠️ **Avoid:** " + " · ".join(data["top_mistakes"]))
                summary_text = data.get("headline", raw[:500])
            else:
                st.markdown(raw)
                summary_text = raw

            st.session_state.user_history = record_search(
                st.session_state.user_history,
                "Survival Field",
                f"{scenario} -> {dest_place or 'General'} ({budget_text or 'no budget'})",
                [scenario, dest_place, power_access] + profile["top_tags"][:2],
                summary_text,
            )
        except RateLimitError:
            st.warning("Groq text rate/quota limit hit. Wait ~60s and retry.")

# ------------------------------------------------------------------
# MODULE 3: DEVICE & WEAPON OSINT
# ------------------------------------------------------------------
elif theme["key"] == "osint":
    st.markdown(
        '<div class="nexus-card"><div class="nexus-card-title">OSINT Evidence & Historical Recognition Intake</div>'
        "Upload an image or file for identification, <strong>origin country flag</strong>, "
        "<strong>historical use</strong>, configuration breakdown, and <strong>civilian protection & bystander safety</strong>.</div>",
        unsafe_allow_html=True,
    )
    uploaded = st.file_uploader(
        "Upload photo or file (image, PDF/TXT/MD/JSON/LOG)",
        type=["jpg", "jpeg", "png", "webp", "pdf", "txt", "md", "json", "log"],
    )
    context_note = st.text_input("Context note", placeholder="e.g., museum artifact, Lee-Enfield rifle, field radio")

    if uploaded:
        file_kb = uploaded.size / 1024
        st.caption(f"Attached: `{uploaded.name}` ({file_kb:.1f} KB)")
        if file_kb > MAX_UPLOAD_MB * 1024:
            st.error(f"File is too large ({file_kb / 1024:.1f} MB). Keep uploads under {MAX_UPLOAD_MB} MB.")
            st.stop()

    if uploaded and uploaded.type.startswith("image/"):
        col_img, col_info = st.columns([1.1, 1])
        with col_img:
            st.image(uploaded.getvalue(), caption=f"Uploaded Target: {uploaded.name}", width="content")
        with col_info:
            st.markdown(
                '<div class="nexus-card"><div class="nexus-card-title">Analysis Scope</div>'
                "• Identification & Origin Country Flag<br>"
                "• Historical Use & Deployment Era<br>"
                "• Part-by-Part Configuration Breakdown<br>"
                "• Strong Points vs. Weak Points<br>"
                "• Civilian Protection & Helping Others in Danger</div>",
                unsafe_allow_html=True,
            )
    else:
        rcols = st.columns(2)
        for col, (label, img_url) in zip(rcols, OSINT_REF_VISUALS):
            col.image(img_url, caption=label, use_container_width=True)

    if st.button("Run OSINT Recognition", key="btn_osint"):
        if not uploaded and not context_note.strip():
            st.warning("Upload a file or add a context note.")
        else:
            client = get_client()
            mime = uploaded.type if uploaded else ""
            with st.spinner("Running multimodal configuration & historical analysis..."):
                try:
                    if uploaded and mime.startswith("image/"):
                        b64, out_mime, out_bytes, out_dims = encode_image_compact(uploaded)
                        st.caption(
                            f"Optimized for Groq 8K TPM: {out_dims[0]}×{out_dims[1]} px · {out_bytes / 1024:.1f} KB"
                        )
                        messages = [
                            {
                                "role": "user",
                                "content": [
                                    {
                                        "type": "text",
                                        "text": f"{RECOGNITION_SYSTEM_PROMPT}\nContext: {context_note[:250]}",
                                    },
                                    {
                                        "type": "image_url",
                                        "image_url": {"url": f"data:{out_mime};base64,{b64}"},
                                    },
                                ],
                            }
                        ]
                        vision_candidates = [
                            VISION_MODEL,
                            "qwen/qwen3.8-27b",
                        ]
                        resp = None
                        last_err = None
                        for v_model in dict.fromkeys(vision_candidates):
                            try:
                                resp = client.chat.completions.create(
                                    model=v_model,
                                    messages=messages,
                                    max_tokens=900,
                                    temperature=0.2,
                                )
                                break
                            except Exception as err:
                                last_err = err
                                continue
                        if resp is None:
                            raise last_err
                    else:
                        raw_text = ""
                        if uploaded:
                            if uploaded.name.lower().endswith(".pdf"):
                                st.info("Raw PDF binary isn't decoded cleanly; add a context note for best results.")
                            else:
                                raw_text = uploaded.getvalue().decode("utf-8", errors="ignore")[:3000]
                        resp = client.chat.completions.create(
                            model=TEXT_MODEL,
                            messages=[
                                {"role": "system", "content": RECOGNITION_SYSTEM_PROMPT},
                                {"role": "user", "content": f"Context: {context_note}\nFile content:\n{raw_text}"},
                            ],
                            max_tokens=900,
                            temperature=0.2,
                        )

                    raw = resp.choices[0].message.content or ""
                    data = parse_json_response(raw)

                    if data:
                        cc = str(data.get("country_code", "")).strip().lower()
                        origin = data.get("origin_country", "Unknown")
                        flag_html = ""
                        if re.fullmatch(r"[a-z]{2}", cc):
                            flag_html = (
                                f'<div class="osint-flag">'
                                f'<img src="https://flagcdn.com/w160/{cc}.png" alt="{origin} flag">'
                                f"<span>{origin}</span></div>"
                            )

                        st.markdown(
                            f'<div class="nexus-card">{flag_html}'
                            f'<div class="nexus-card-title">{data.get("category", "OSINT Target")} · {data.get("era", "")}</div>'
                            f'<h2 style="margin:0 0 6px 0; padding-right:78px;">{data.get("name", "Identified Object")}</h2>'
                            f'<p style="margin:0; padding-right:78px;">{data.get("summary", "")}</p></div>',
                            unsafe_allow_html=True,
                        )

                        ref_img = fetch_wiki_image(data.get("wiki_query", "")) or fetch_wiki_image(data.get("name", ""))
                        if ref_img and not (uploaded and mime.startswith("image/")):
                            st.image(ref_img, caption=f"Reference: {data.get('name', '')}", width=340)

                        st.markdown(
                            f'<div class="nexus-card"><div class="nexus-card-title">📜 Historical Use & Context</div>'
                            f"{data.get('historical_use', 'No notable historical deployment documented.')}</div>",
                            unsafe_allow_html=True,
                        )

                        c_str, c_wk = st.columns(2)
                        with c_str:
                            with st.expander("💪 Strong Points", expanded=True):
                                for s in data.get("strong_points", []):
                                    st.write(f"• {s}")
                        with c_wk:
                            with st.expander("⚠️ Weak Points / Limitations", expanded=True):
                                for w in data.get("weak_points", []):
                                    st.write(f"• {w}")

                        if data.get("parts_breakdown"):
                            with st.expander("⚙️ Part Configuration Breakdown"):
                                for p in data["parts_breakdown"]:
                                    st.markdown(f"**{p.get('part', '')}:** {p.get('role', '')}")

                        if data.get("defensive_safety"):
                            with st.expander("🛡️ Citizen Defensive Safety Principles", expanded=True):
                                for d in data["defensive_safety"]:
                                    st.write(f"• {d}")

                        if data.get("protection_tips"):
                            with st.expander("🦺 Protection & Situational Response Tips", expanded=True):
                                for tip in data["protection_tips"]:
                                    st.info(tip)

                        if data.get("civilian_protection_tips"):
                            with st.expander("🚨 Protecting Yourself & Helping Others in Danger", expanded=True):
                                for ctip in data["civilian_protection_tips"]:
                                    st.warning(ctip)

                        summary_text = data.get("name", raw[:500])
                    else:
                        st.markdown(raw)
                        summary_text = raw

                    st.session_state.user_history = record_search(
                        st.session_state.user_history,
                        "OSINT Brief",
                        uploaded.name if uploaded else context_note,
                        ["osint", mime or "text"],
                        summary_text,
                    )
                except ValueError as e:
                    st.error(str(e))
                except RateLimitError as e:
                    st.warning(
                        f"Groq vision rate/quota limit hit ({str(e)[:140]}). "
                        "Wait ~60s, try a smaller image, or update GROQ_VISION_MODEL in Secrets."
                    )
                    if context_note.strip():
                        fallback = client.chat.completions.create(
                            model=TEXT_MODEL,
                            messages=[
                                {"role": "system", "content": RECOGNITION_SYSTEM_PROMPT},
                                {"role": "user", "content": f"Vision rate-limited. Text-only OSINT brief for context: {context_note}"},
                            ],
                            max_tokens=900,
                            temperature=0.2,
                        )
                        st.markdown(fallback.choices[0].message.content or "")
                except Exception as e:
                    st.error(f"OSINT vision error: {str(e)[:200]}")

# ------------------------------------------------------------------
# MODULE 4: HISTORY & ML
# ------------------------------------------------------------------
else:
    st.markdown(
        '<div class="nexus-card"><div class="nexus-card-title">ML Memory & Search Archive</div>'
        "Review learned interest tags and revisit previous outputs.</div>",
        unsafe_allow_html=True,
    )
    st.json(profile)
    history = st.session_state.user_history
    if not history:
        st.caption("No searches saved yet.")
    else:
        for idx, item in enumerate(reversed(history), 1):
            with st.expander(f"{idx}. [{item['tab']}] {item['query']}"):
                st.write(f"**Tags:** {', '.join(item.get('tags', []))}")
                st.markdown(item.get("preview", ""))
