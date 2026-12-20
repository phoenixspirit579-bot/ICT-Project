import json
import streamlit as st
from groq import Groq
from config.prompts import (
    LAPTOP_SYSTEM_PROMPT,
    RECOGNITION_SYSTEM_PROMPT,
    SURVIVAL_SCENARIOS,
    SURVIVAL_SYSTEM_PROMPT,
)
from ml_engine import infer_user_profile, load_history, record_search, similar_past_searches

st.set_page_config(page_title="NEXUS // AI Suite", layout="wide")

THEMES = {
    "laptop": {"accent": "#38bdf8", "badge": "TECH LAB", "surface": "#0b1320"},
    "survival": {"accent": "#f59e0b", "badge": "FIELD OPS", "surface": "#17120b"},
    "osint": {"accent": "#f43f5e", "badge": "OSINT BRIEF", "surface": "#190d14"},
}

def apply_theme(mode: str) -> None:
    t = THEMES[mode]
    st.markdown(
        f"""
        <style>
        .nexus-header {{
            border: 1px solid {t["accent"]}55;
            background: linear-gradient(135deg, {t["surface"]}, #0f1117);
            border-radius: 14px;
            padding: 18px 22px;
            margin-bottom: 14px;
        }}
        .nexus-pill {{
            display: inline-block;
            padding: 3px 10px;
            border-radius: 999px;
            font-size: 12px;
            font-weight: 700;
            color: #090b10;
            background: {t["accent"]};
            margin-bottom: 6px;
        }}
        div.stButton > button {{
            border-color: {t["accent"]} !important;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )

def get_client() -> Groq:
    api_key = st.secrets.get("GROQ_API_KEY", "")
    if not api_key:
        st.error("Missing GROQ_API_KEY in Streamlit Secrets.")
        st.stop()
    return Groq(api_key=api_key)

TEXT_MODEL = st.secrets.get("GROQ_TEXT_MODEL", "llama-3.3-70b-versatile")
VISION_MODEL = st.secrets.get("GROQ_VISION_MODEL", "meta-llama/llama-4-scout-17b-16e-instruct")

history = load_history()
profile = infer_user_profile(history)

if "active_mode" not in st.session_state:
    st.session_state.active_mode = "laptop"

apply_theme(st.session_state.active_mode)

st.markdown(
    f"""
    <div class="nexus-header">
        <span class="nexus-pill">{THEMES[st.session_state.active_mode]["badge"]}</span>
        <h2 style="margin:0;">NEXUS // Hardware, Survival & OSINT Suite</h2>
        <p style="margin:4px 0 0;opacity:0.8;">Unified workspace with adaptive module styling, active ML profiling, and persistent search history.</p>
    </div>
    """,
    unsafe_allow_html=True,
)

with st.sidebar:
    st.subheader("Active ML Profile")
    st.write(f"**Saved searches:** {len(history)}")
    st.write(f"**Top interests:** {', '.join(profile['top_tags']) or 'Learning...'}")
    st.caption(f"Fallback focus: {profile['fallback_focus']}")
    if history:
        st.download_button(
            "Export History (JSON)",
            data=json.dumps(history, indent=2),
            file_name="nexus_search_history.json",
            mime="application/json",
        )

tab1, tab2, tab3, tab4 = st.tabs([
    "1. Laptop Lab",
    "2. Survival Field",
    "3. Device & Weapon OSINT",
    "4. History & ML",
])

with tab1:
    st.session_state.active_mode = "laptop"
    c1, c2, c3 = st.columns(3)
    budget = c1.number_input("Budget", min_value=10000, value=150000, step=5000)
    currency = c2.selectbox("Currency", ["PKR", "USD", "EUR", "GBP", "AED"])
    priority = c3.select_slider("Priority", ["Battery", "Balanced", "Performance"], value="Balanced")
    major = st.text_input("Major / Workload", placeholder="e.g., Cybersecurity labs, VMs, C++, CAD")
    notes = st.text_area("Constraints", placeholder="e.g., 16GB+ RAM, matte display, Linux-friendly")

    if st.button("Generate Tech Recommendation", key="btn_laptop"):
        if not major.strip():
            st.warning("Enter your major or workload first.")
        else:
            client = get_client()
            prompt = (
                f"Budget: {budget} {currency}, Priority: {priority}, Major: {major}, Notes: {notes}\n"
                f"Learned user tags: {', '.join(profile['top_tags'])}"
            )
            resp = client.chat.completions.create(
                model=TEXT_MODEL,
                messages=[{"role": "system", "content": LAPTOP_SYSTEM_PROMPT}, {"role": "user", "content": prompt}],
            )
            answer = resp.choices[0].message.content or ""
            st.markdown(answer)
            history = record_search("Laptop Lab", f"{major} ({budget} {currency})", [currency, priority, major], answer)
            matches = similar_past_searches(major, history[:-1])
            if matches:
                st.info("Related past searches: " + ", ".join(m["query"] for m in matches))

with tab2:
    st.session_state.active_mode = "survival"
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

    extra_eco = st.text_area("Additional ecosystem / environment notes", placeholder="e.g., rocky river valley, night fog, altitude")

    if st.button("Build Adaptive Survival Plan", key="btn_survival"):
        client = get_client()
        prompt = (
            f"Scenario: {scenario} | Duration: {duration}d | Max weight: {max_weight}kg | Power: {power_access}\n"
            f"Current location: {current_place or 'Not specified'} | Destination: {dest_place or 'Not specified'}\n"
            f"Budget: {budget_text or 'Not specified'} | Extra ecosystem: {extra_eco or 'None'}\n"
            f"ML Profile: top_tags={profile['top_tags']}, fallback_focus={profile['fallback_focus']}"
        )
        resp = client.chat.completions.create(
            model=TEXT_MODEL,
            messages=[{"role": "system", "content": SURVIVAL_SYSTEM_PROMPT}, {"role": "user", "content": prompt}],
        )
        answer = resp.choices[0].message.content or ""
        st.markdown(answer)
        record_search(
            "Survival Field",
            f"{scenario} -> {dest_place or 'General'} ({budget_text or 'no budget'})",
            [scenario, dest_place, power_access] + profile["top_tags"][:2],
            answer,
        )

with tab3:
    st.session_state.active_mode = "osint"
    uploaded = st.file_uploader(
        "Upload photo or file (image, PDF/TXT/MD/JSON/LOG)",
        type=["jpg", "jpeg", "png", "webp", "pdf", "txt", "md", "json", "log"],
    )
    context_note = st.text_input("Context note", placeholder="e.g., museum artifact, field report, radar/sensor spec")

    if st.button("Run OSINT Recognition", key="btn_osint"):
        if not uploaded and not context_note.strip():
            st.warning("Upload a file or add a context note.")
        else:
            client = get_client()
            mime = uploaded.type if uploaded else ""
            if uploaded and mime.startswith("image/"):
                import base64
                b64 = base64.b64encode(uploaded.getvalue()).decode("utf-8")
                messages = [{
                    "role": "user",
                    "content": [
                        {"type": "text", "text": f"{RECOGNITION_SYSTEM_PROMPT}\nContext: {context_note}"},
                        {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
                    ],
                }]
                resp = client.chat.completions.create(model=VISION_MODEL, messages=messages)
            else:
                raw_text = uploaded.getvalue().decode("utf-8", errors="ignore")[:8000] if uploaded else ""
                resp = client.chat.completions.create(
                    model=TEXT_MODEL,
                    messages=[
                        {"role": "system", "content": RECOGNITION_SYSTEM_PROMPT},
                        {"role": "user", "content": f"Context: {context_note}\nFile content:\n{raw_text}"},
                    ],
                )
            answer = resp.choices[0].message.content or ""
            st.markdown(answer)
            record_search("OSINT Brief", uploaded.name if uploaded else context_note, ["osint", mime or "text"], answer)

with tab4:
    st.subheader("Saved Search History & Learned ML Signals")
    st.json(profile)
    if not history:
        st.caption("No searches saved yet.")
    else:
        for idx, item in enumerate(reversed(history), 1):
            with st.expander(f"{idx}. [{item['tab']}] {item['query']}"):
                st.write(f"**Tags:** {', '.join(item.get('tags', []))}")
                st.markdown(item.get("preview", ""))
