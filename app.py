import base64
import io
import json
import urllib.parse
from groq import Groq, RateLimitError
from PIL import Image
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

MAX_UPLOAD_MB = 8
MAX_B64_CHARS = 1_200_000

SVG_LAPTOP = urllib.parse.quote(
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 220" opacity="0.16">'
    '<g stroke="#38bdf8" stroke-width="1.5" fill="none">'
    '<path d="M0 180 L800 180 M100 0 L100 220 M250 0 L250 220 M400 0 L400 220 M550 0 L550 220 M700 0 L700 220"/>'
    '<rect x="520" y="38" width="180" height="112" rx="8" stroke-width="3"/>'
    '<path d="M495 162 L725 162 L705 150 L515 150 Z" fill="#38bdf8" fill-opacity="0.2"/>'
    '<circle cx="610" cy="94" r="24" stroke-dasharray="6 4"/>'
    "</g></svg>"
)

SVG_MOUNTAINS = urllib.parse.quote(
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 220" opacity="0.24">'
    '<polygon points="0,220 140,85 280,220" fill="#f59e0b" fill-opacity="0.22"/>'
    '<polygon points="180,220 360,40 540,220" fill="#f59e0b" fill-opacity="0.34"/>'
    '<polygon points="430,220 610,70 790,220" fill="#f59e0b" fill-opacity="0.26"/>'
    '<polygon points="580,220 710,110 800,220" fill="#d97706" fill-opacity="0.3"/>'
    '<polyline points="325,75 360,40 395,75 375,68 360,82 345,68 325,75" fill="#fef3c7" fill-opacity="0.5"/>'
    "</svg>"
)

SVG_OSINT = urllib.parse.quote(
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 220" opacity="0.20">'
    '<g stroke="#f43f5e" stroke-width="1.5" fill="none">'
    '<circle cx="640" cy="110" r="76"/>'
    '<circle cx="640" cy="110" r="46" stroke-dasharray="8 6"/>'
    '<circle cx="640" cy="110" r="14"/>'
    '<line x1="540" y1="110" x2="740" y2="110"/>'
    '<line x1="640" y1="15" x2="640" y2="205"/>'
    '<rect x="40" y="30" width="120" height="36" rx="4" stroke-dasharray="4 4"/>'
    "</g></svg>"
)

MODULES = {
    "💻 Laptop Lab": {
        "key": "laptop",
        "accent": "#38bdf8",
        "accent_glow": "rgba(56, 189, 248, 0.28)",
        "bg": "radial-gradient(circle at top right, #0a2540, #060b14 55%)",
        "surface": "rgba(11, 24, 42, 0.88)",
        "hero_svg": SVG_LAPTOP,
        "badge": "TECH LAB // HARDWARE ARCHITECTURE",
        "subtitle": "Benchmark-driven laptop matching with visual showcases and online buying links.",
    },
    "🧭 Survival Field": {
        "key": "survival",
        "accent": "#f59e0b",
        "accent_glow": "rgba(245, 158, 11, 0.28)",
        "bg": "radial-gradient(circle at top right, #331f07, #090806 55%)",
        "surface": "rgba(28, 19, 9, 0.88)",
        "hero_svg": SVG_MOUNTAINS,
        "badge": "FIELD OPS // MOUNTAIN & SURVIVAL",
        "subtitle": "16 environments, origin-to-destination gear sourcing, visuals, and zero-tech contingency protocols.",
    },
    "🛡️ Device & Weapon OSINT": {
        "key": "osint",
        "accent": "#f43f5e",
        "accent_glow": "rgba(244, 63, 94, 0.28)",
        "bg": "radial-gradient(circle at top right, #330d1d, #0b0609 55%)",
        "surface": "rgba(30, 12, 20, 0.88)",
        "hero_svg": SVG_OSINT,
        "badge": "OSINT BRIEF // TACTICAL RECOGNITION",
        "subtitle": "Multimodal device identification, part configuration breakdown, weak/strong points, and safety principles.",
    },
    "📊 History & ML": {
        "key": "history",
        "accent": "#10b981",
        "accent_glow": "rgba(16, 185, 129, 0.28)",
        "bg": "radial-gradient(circle at top right, #082b20, #060b09 55%)",
        "surface": "rgba(9, 26, 20, 0.88)",
        "hero_svg": SVG_LAPTOP,
        "badge": "ML ENGINE // PERSISTENT MEMORY",
        "subtitle": "Active TF-IDF similarity profiling, learned interest signals, and saved query archive.",
    },
}

LAPTOP_VISUALS = [
    ("Ultrabook / Coding", "https://images.unsplash.com/photo-1517336714731-489689fd1ca8?w=600&q=80"),
    ("Workstation / VMs", "https://images.unsplash.com/photo-1593642632823-8f785ba67e45?w=600&q=80"),
    ("Performance / Lab", "https://images.unsplash.com/photo-1603302576837-37561b2e2302?w=600&q=80"),
]

SURVIVAL_VISUALS = [
    (
        "Multi-tool & Fire",
        "https://images.unsplash.com/photo-1504280390367-361c6d9f38f4?w=600&q=80",
        "survival multitool fire starter",
    ),
    (
        "Water Filter & Pack",
        "https://images.unsplash.com/photo-1551632811-561732d1e306?w=600&q=80",
        "portable water filter hiking",
    ),
    (
        "Solar Power & Headlamp",
        "https://images.unsplash.com/photo-1464822759023-fed622ff2c3b?w=600&q=80",
        "solar power bank camping headlamp",
    ),
]

OSINT_REF_VISUALS = [
    ("Optics & Sensors", "https://images.unsplash.com/photo-1516035069371-29a1b244cc32?w=600&q=80"),
    ("Field Communications", "https://images.unsplash.com/photo-1581092160607-ee22621dd758?w=600&q=80"),
]


def apply_theme(t: dict) -> None:
    st.markdown(
        f"""
        <style>
        .stApp {{
            background: {t["bg"]};
            color: #f8fafc;
        }}
        .nexus-hero {{
            border: 1px solid {t["accent"]}99;
            box-shadow: 0 0 36px {t["accent_glow"]};
            background:
                url("data:image/svg+xml,{t["hero_svg"]}") right center / cover no-repeat,
                linear-gradient(135deg, {t["surface"]}, rgba(8, 10, 16, 0.96));
            border-radius: 16px;
            padding: 24px 28px;
            margin-bottom: 18px;
        }}
        .nexus-badge {{
            display: inline-block;
            padding: 4px 12px;
            border-radius: 999px;
            font-size: 11px;
            font-weight: 800;
            letter-spacing: 0.08em;
            color: #05070a;
            background: {t["accent"]};
            margin-bottom: 10px;
        }}
        .nexus-card {{
            border: 1px solid {t["accent"]}55;
            background: {t["surface"]};
            border-radius: 12px;
            padding: 14px 18px;
            margin: 10px 0 18px 0;
        }}
        .nexus-card-title {{
            font-size: 12px;
            font-weight: 800;
            color: {t["accent"]};
            letter-spacing: 0.06em;
            text-transform: uppercase;
            margin-bottom: 4px;
        }}
        .buy-pill {{
            display: inline-block;
            padding: 4px 10px;
            margin: 4px 6px 0 0;
            border-radius: 8px;
            border: 1px solid {t["accent"]}88;
            color: #f8fafc !important;
            text-decoration: none;
            font-size: 12px;
            background: rgba(255,255,255,0.06);
        }}
        .buy-pill:hover {{
            background: {t["accent"]};
            color: #05070a !important;
        }}
        div[role="radiogroup"] {{
            gap: 10px;
            margin-bottom: 16px;
        }}
        div[role="radiogroup"] > label {{
            background: rgba(255, 255, 255, 0.05);
            border: 1px solid rgba(255, 255, 255, 0.16);
            border-radius: 10px;
            padding: 8px 16px !important;
        }}
        div[role="radiogroup"] > label:hover {{
            border-color: {t["accent"]};
            background: {t["accent_glow"]};
        }}
        .stTextInput input, .stTextArea textarea, .stNumberInput input, div[data-baseweb="select"] > div {{
            background-color: rgba(15, 23, 42, 0.92) !important;
            border: 1px solid rgba(255, 255, 255, 0.22) !important;
            color: #f8fafc !important;
            border-radius: 10px !important;
        }}
        div.stButton > button {{
            background: {t["accent"]} !important;
            color: #05070a !important;
            font-weight: 800 !important;
            border: none !important;
            border-radius: 10px !important;
            padding: 0.55rem 1.4rem !important;
            box-shadow: 0 0 18px {t["accent_glow"]};
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def encode_image_compact(uploaded_file) -> tuple[str, str, int]:
    uploaded_file.seek(0)
    raw_bytes = uploaded_file.getvalue()
    if len(raw_bytes) > MAX_UPLOAD_MB * 1024 * 1024:
        raise ValueError(f"File exceeds {MAX_UPLOAD_MB} MB limit.")

    img = Image.open(io.BytesIO(raw_bytes))
    if img.mode in ("RGBA", "P", "LA"):
        img = img.convert("RGB")

    data = b""
    b64 = ""
    for max_side, quality in [(1024, 75), (768, 65), (512, 55)]:
        work = img.copy()
        work.thumbnail((max_side, max_side))
        buf = io.BytesIO()
        work.save(buf, format="JPEG", quality=quality, optimize=True)
        data = buf.getvalue()
        b64 = base64.b64encode(data).decode("utf-8")
        if len(b64) <= MAX_B64_CHARS:
            break

    return b64, "image/jpeg", len(data)


def buy_links(query: str, label: str = "Search Online") -> str:
    q = urllib.parse.quote_plus(query)
    return (
        f'<a class="buy-pill" href="https://www.amazon.com/s?k={q}" target="_blank">🛒 Amazon: {label}</a>'
        f'<a class="buy-pill" href="https://www.daraz.pk/catalog/?q={q}" target="_blank">🛍️ Daraz: {label}</a>'
        f'<a class="buy-pill" href="https://www.google.com/search?tbm=shop&q={q}" target="_blank">🔍 Google Shopping</a>'
    )


def get_client() -> Groq:
    api_key = st.secrets.get("GROQ_API_KEY", "")
    if not api_key:
        st.error("Missing GROQ_API_KEY in Streamlit Secrets.")
        st.stop()
    return Groq(api_key=api_key)


TEXT_MODEL = st.secrets.get("GROQ_TEXT_MODEL", "llama-3.3-70b-versatile")
VISION_MODEL = st.secrets.get("GROQ_VISION_MODEL", "meta-llama/llama-4-scout-17b-16e-instruct")

history = st.session_state.user_history
profile = infer_user_profile(history)

selected = st.radio(
    "Navigation",
    list(MODULES.keys()),
    horizontal=True,
    label_visibility="collapsed",
)
theme = MODULES[selected]
apply_theme(theme)

st.markdown(
    f"""
    <div class="nexus-hero">
        <span class="nexus-badge">{theme["badge"]}</span>
        <h1 style="margin:0; font-size:2.1rem; color:#ffffff;">NEXUS // AI Command Suite</h1>
        <p style="margin:6px 0 0; color:#e2e8f0; font-size:0.98rem;">{theme["subtitle"]}</p>
    </div>
    """,
    unsafe_allow_html=True,
)

with st.sidebar:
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

if theme["key"] == "laptop":
    st.markdown(
        '<div class="nexus-card"><div class="nexus-card-title">Hardware Parameters</div>'
        "Configure budget, priority balance, and technical workload below.</div>",
        unsafe_allow_html=True,
    )
    c1, c2, c3 = st.columns(3)
    budget = c1.number_input("Budget", min_value=10000, value=150000, step=5000)
    currency = c2.selectbox("Currency", ["PKR", "USD", "EUR", "GBP", "AED"])
    priority = c3.select_slider("Priority", ["Battery", "Balanced", "Performance"], value="Balanced")
    major = st.text_input("Major / Workload", placeholder="e.g., Cybersecurity labs, VMs, C++, CAD")
    notes = st.text_area("Constraints", placeholder="e.g., 16GB+ RAM, matte display, Linux-friendly")

    st.markdown("#### Reference Hardware Classes")
    cols = st.columns(3)
    for col, (label, img_url) in zip(cols, LAPTOP_VISUALS):
        with col:
            st.image(img_url, caption=label, use_container_width=True)
            st.markdown(buy_links(f"{label} laptop {budget} {currency}", label), unsafe_allow_html=True)

    if st.button("Generate Tech Recommendation", key="btn_laptop"):
        if not major.strip():
            st.warning("Enter your major or workload first.")
        else:
            client = get_client()
            prompt = (
                f"Budget: {budget} {currency}, Priority: {priority}, Major: {major}, Notes: {notes}\n"
                f"Learned user tags: {', '.join(profile['top_tags'])}"
            )
            try:
                with st.spinner("Analyzing hardware options..."):
                    resp = client.chat.completions.create(
                        model=TEXT_MODEL,
                        messages=[
                            {"role": "system", "content": LAPTOP_SYSTEM_PROMPT},
                            {"role": "user", "content": prompt},
                        ],
                    )
                answer = resp.choices[0].message.content or ""
                st.markdown(answer)
                st.markdown(
                    buy_links(f"best laptop for {major} {budget} {currency}", "Matched Laptops"),
                    unsafe_allow_html=True,
                )
                st.session_state.user_history = record_search(
                    st.session_state.user_history,
                    "Laptop Lab",
                    f"{major} ({budget} {currency})",
                    [currency, priority, major],
                    answer,
                )
                matches = similar_past_searches(major, st.session_state.user_history[:-1])
                if matches:
                    st.info("Related past searches: " + ", ".join(m["query"] for m in matches))
            except RateLimitError:
                st.warning("Groq text rate/quota limit hit. Wait ~60s and retry.")

elif theme["key"] == "survival":
    st.markdown(
        '<div class="nexus-card"><div class="nexus-card-title">Mountain & Field Mission Brief</div>'
        "Select from 16 environments, add origin/destination, and get gadget buying links + zero-tech natural survival.</div>",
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
            f"Current location: {current_place or 'Not specified'} | Destination: {dest_place or 'Not specified'}\n"
            f"Budget: {budget_text or 'Not specified'} | Extra ecosystem: {extra_eco or 'None'}\n"
            f"ML Profile: top_tags={profile['top_tags']}, fallback_focus={profile['fallback_focus']}"
        )
        try:
            with st.spinner("Building mountain/field logistics & contingency plan..."):
                resp = client.chat.completions.create(
                    model=TEXT_MODEL,
                    messages=[
                        {"role": "system", "content": SURVIVAL_SYSTEM_PROMPT},
                        {"role": "user", "content": prompt},
                    ],
                )
            answer = resp.choices[0].message.content or ""
            st.markdown(answer)
            st.session_state.user_history = record_search(
                st.session_state.user_history,
                "Survival Field",
                f"{scenario} -> {dest_place or 'General'} ({budget_text or 'no budget'})",
                [scenario, dest_place, power_access] + profile["top_tags"][:2],
                answer,
            )
        except RateLimitError:
            st.warning("Groq text rate/quota limit hit. Wait ~60s and retry.")

elif theme["key"] == "osint":
    st.markdown(
        '<div class="nexus-card"><div class="nexus-card-title">OSINT Evidence & Part Configuration Intake</div>'
        "Upload an image or technical file for identification, era, strong/weak parts, and citizen defensive safety.</div>",
        unsafe_allow_html=True,
    )
    uploaded = st.file_uploader(
        "Upload photo or file (image, PDF/TXT/MD/JSON/LOG)",
        type=["jpg", "jpeg", "png", "webp", "pdf", "txt", "md", "json", "log"],
    )
    context_note = st.text_input("Context note", placeholder="e.g., museum artifact, field report, radar/sensor spec")

    if uploaded:
        file_kb = uploaded.size / 1024
        st.caption(f"Attached: `{uploaded.name}` ({file_kb:.1f} KB)")
        if file_kb > MAX_UPLOAD_MB * 1024:
            st.error(f"File is too large ({file_kb / 1024:.1f} MB). Keep uploads under {MAX_UPLOAD_MB} MB.")
            st.stop()

    if uploaded and uploaded.type.startswith("image/"):
        col_img, col_info = st.columns([1.1, 1])
        with col_img:
            st.image(uploaded, caption=f"Uploaded Target: {uploaded.name}", use_container_width=True)
        with col_info:
            st.markdown(
                '<div class="nexus-card"><div class="nexus-card-title">Analysis Scope</div>'
                "• Identification & Invention Era<br>"
                "• Strong Points & Special Capabilities<br>"
                "• Weak Points & Structural Limitations<br>"
                "• Citizen Defensive Safety Principles</div>",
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
            with st.spinner("Running multimodal configuration analysis..."):
                try:
                    if uploaded and mime.startswith("image/"):
                        b64, out_mime, out_bytes = encode_image_compact(uploaded)
                        st.caption(f"Compressed for analysis: {out_bytes / 1024:.1f} KB")
                        messages = [
                            {
                                "role": "user",
                                "content": [
                                    {
                                        "type": "text",
                                        "text": f"{RECOGNITION_SYSTEM_PROMPT[:1800]}\nContext: {context_note[:300]}",
                                    },
                                    {
                                        "type": "image_url",
                                        "image_url": {"url": f"data:{out_mime};base64,{b64}"},
                                    },
                                ],
                            }
                        ]
                        resp = client.chat.completions.create(model=VISION_MODEL, messages=messages)
                    else:
                        raw_text = ""
                        if uploaded:
                            if uploaded.name.lower().endswith(".pdf"):
                                st.info(
                                    "Raw PDF binary isn't decoded cleanly; paste text or add a context note for best results."
                                )
                            else:
                                raw_text = uploaded.getvalue().decode("utf-8", errors="ignore")[:4000]
                        resp = client.chat.completions.create(
                            model=TEXT_MODEL,
                            messages=[
                                {"role": "system", "content": RECOGNITION_SYSTEM_PROMPT},
                                {"role": "user", "content": f"Context: {context_note}\nFile content:\n{raw_text}"},
                            ],
                        )
                    answer = resp.choices[0].message.content or ""
                    st.markdown(answer)
                    st.session_state.user_history = record_search(
                        st.session_state.user_history,
                        "OSINT Brief",
                        uploaded.name if uploaded else context_note,
                        ["osint", mime or "text"],
                        answer,
                    )
                except ValueError as e:
                    st.error(str(e))
                except RateLimitError:
                    st.warning(
                        "Groq vision rate/quota limit hit. Wait ~60s, try a smaller image, or update GROQ_VISION_MODEL in Secrets."
                    )
                    if context_note.strip():
                        fallback = client.chat.completions.create(
                            model=TEXT_MODEL,
                            messages=[
                                {"role": "system", "content": RECOGNITION_SYSTEM_PROMPT},
                                {
                                    "role": "user",
                                    "content": f"Vision rate-limited. Text-only OSINT brief for context: {context_note}",
                                },
                            ],
                        )
                        st.markdown(fallback.choices[0].message.content or "")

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
