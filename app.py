import base64
import io
from urllib.parse import urlparse

import requests
import streamlit as st
from groq import Groq
from PIL import Image, ImageOps

from config.prompts import (
    LAPTOP_PROMPT_TEMPLATE,
    SURVIVAL_PROMPT_TEMPLATE,
    SYSTEM_GUARDRAILS,
    VISION_ANALYSIS_PROMPT,
)

MAX_IMAGE_BYTES = 8 * 1024 * 1024  # 8 MB
ALLOWED_SCHEMES = {"http", "https"}

DEFAULT_TEXT_MODEL = "openai/gpt-oss-120b"
DEFAULT_VISION_MODEL = "qwen/qwen3.8-27b"

st.set_page_config(
    page_title="AI Hardware, Survival & OSINT Suite",
    page_icon="🛡️",
    layout="wide",
)


def get_secret_value(key: str, default: str = "") -> str:
    try:
        val = st.secrets.get(key, default)
        return str(val).strip() if val is not None else default
    except Exception:
        return default


@st.cache_resource
def get_groq_client(api_key: str) -> Groq:
    return Groq(api_key=api_key)


def get_models() -> tuple[str, str]:
    text_model = get_secret_value("GROQ_TEXT_MODEL", DEFAULT_TEXT_MODEL) or DEFAULT_TEXT_MODEL
    vision_model = get_secret_value("GROQ_VISION_MODEL", DEFAULT_VISION_MODEL) or DEFAULT_VISION_MODEL
    return text_model, vision_model


def load_and_validate_image(uploaded_file=None, image_url: str = "") -> Image.Image | None:
    raw_bytes: bytes | None = None

    if uploaded_file is not None:
        raw_bytes = uploaded_file.getvalue()
    elif image_url.strip():
        clean_url = image_url.strip()
        parsed = urlparse(clean_url)
        if parsed.scheme.lower() not in ALLOWED_SCHEMES or not parsed.netloc:
            st.error("Enter a valid http:// or https:// image URL.")
            return None
        try:
            resp = requests.get(
                clean_url,
                timeout=10,
                headers={"User-Agent": "Mozilla/5.0 (AcademicDemo/1.0)"},
            )
            resp.raise_for_status()
            content_type = resp.headers.get("Content-Type", "").lower()
            if not content_type.startswith("image/"):
                st.error("URL did not return a supported image.")
                return None
            raw_bytes = resp.content
        except requests.RequestException as exc:
            st.error(f"Could not fetch image from URL: {exc}")
            return None

    if raw_bytes is None:
        return None

    if len(raw_bytes) > MAX_IMAGE_BYTES:
        st.error("Image exceeds the 8 MB limit.")
        return None

    try:
        img = Image.open(io.BytesIO(raw_bytes))
        img = ImageOps.exif_transpose(img).convert("RGB")
        img.thumbnail((1280, 1280))
        return img
    except Exception:
        st.error("Uploaded or fetched file is not a valid image.")
        return None


def image_to_data_url(image: Image.Image) -> str:
    buf = io.BytesIO()
    image.save(buf, format="JPEG", quality=85)
    b64 = base64.b64encode(buf.getvalue()).decode("utf-8")
    return f"data:image/jpeg;base64,{b64}"


def run_text_completion(client: Groq, model: str, user_prompt: str) -> str:
    completion = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": SYSTEM_GUARDRAILS},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.35,
    )
    return completion.choices[0].message.content or "No response returned."


def run_vision_completion(
    client: Groq,
    model: str,
    image: Image.Image,
    context_note: str,
) -> str:
    prompt_text = VISION_ANALYSIS_PROMPT.format(context_note=context_note.strip() or "None")
    data_url = image_to_data_url(image)
    completion = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": SYSTEM_GUARDRAILS},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt_text},
                    {"type": "image_url", "image_url": {"url": data_url}},
                ],
            },
        ],
        temperature=0.25,
    )
    return completion.choices[0].message.content or "No analysis returned."


st.title("AI Hardware, Survival & OSINT Recognition Suite")
st.caption("Streamlit + Groq multimodal app with input validation, secrets, and guardrails.")

api_key = get_secret_value("GROQ_API_KEY", "")
if not api_key:
    st.warning(
        "Missing GROQ_API_KEY. Add it to .streamlit/secrets.toml locally or to Streamlit Cloud Secrets."
    )
    st.stop()

text_model, vision_model = get_models()
client = get_groq_client(api_key)

with st.sidebar:
    st.markdown("### Active Configuration")
    st.code(f"Text:   {text_model}\nVision: {vision_model}", language="text")

tab1, tab2, tab3 = st.tabs(
    [
        "1. Student Laptop Advisor",
        "2. Survival Gadget Advisor",
        "3. Device & Weapon Recognizer",
    ]
)

with tab1:
    st.subheader("Student Laptop Recommendations")
    col1, col2, col3 = st.columns(3)
    budget = col1.number_input("Budget", min_value=200, max_value=5000000, value=150000, step=5000)
    currency = col2.selectbox("Currency", ["PKR", "USD", "EUR", "GBP"])
    portability = col3.select_slider(
        "Priority",
        options=["Battery & Lightness", "Balanced", "GPU / Heavy Compute"],
        value="Balanced",
    )
    workload = st.text_input(
        "Major / Workload",
        placeholder="e.g., Cybersecurity labs, VMs, C++, note-taking",
    )
    notes = st.text_area("Additional constraints", placeholder="e.g., Prefer 16GB RAM, matte screen")

    if st.button("Recommend Laptops", type="primary"):
        if not workload.strip():
            st.error("Please enter a major or workload.")
        else:
            prompt = LAPTOP_PROMPT_TEMPLATE.format(
                budget=budget,
                currency=currency,
                workload=workload.strip(),
                portability_priority=portability,
                notes=notes.strip() or "None",
            )
            with st.spinner("Evaluating options..."):
                try:
                    st.markdown(run_text_completion(client, text_model, prompt))
                except Exception as exc:
                    st.error(f"Groq API error: {exc}")

with tab2:
    st.subheader("Survival Gadget Recommendations")
    col1, col2, col3 = st.columns(3)
    scenario = col1.selectbox(
        "Scenario",
        ["Multi-day power outage", "Mountain trek", "Flood / heavy rain", "Remote field kit"],
    )
    days = col2.slider("Duration (days)", min_value=1, max_value=30, value=3)
    max_weight = col3.number_input("Max pack weight (kg)", min_value=1.0, max_value=40.0, value=10.0)
    power_access = st.selectbox("Power access", ["None", "Intermittent solar", "Vehicle 12V"])

    if st.button("Build Survival Kit", type="primary"):
        prompt = SURVIVAL_PROMPT_TEMPLATE.format(
            scenario=scenario,
            days=days,
            max_weight_kg=max_weight,
            power_access=power_access,
        )
        with st.spinner("Generating kit..."):
            try:
                st.markdown(run_text_completion(client, text_model, prompt))
            except Exception as exc:
                st.error(f"Groq API error: {exc}")

with tab3:
    st.subheader("Device & Weapon Recognition (Educational OSINT)")
    source_mode = st.radio("Image source", ["Upload file", "Image URL"], horizontal=True)
    uploaded = None
    url_input = ""

    if source_mode == "Upload file":
        uploaded = st.file_uploader("Upload JPG/PNG/WEBP", type=["jpg", "jpeg", "png", "webp"])
    else:
        url_input = st.text_input("Direct image URL", placeholder="https://example.com/item.jpg")

    context_note = st.text_input("Optional context note", placeholder="e.g., museum display, field photo")

    if st.button("Analyze Image", type="primary"):
        image = load_and_validate_image(uploaded_file=uploaded, image_url=url_input)
        if image is None and (uploaded is not None or url_input.strip()):
            st.stop()
        if image is None:
            st.error("Provide an image first.")
        else:
            st.image(image, caption="Validated Input Image", use_container_width=True)
            with st.spinner("Analyzing capabilities and limitations..."):
                try:
                    st.markdown(run_vision_completion(client, vision_model, image, context_note))
                except Exception as exc:
                    st.error(f"Groq vision error: {exc}")