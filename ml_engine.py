import json
from collections import Counter
from pathlib import Path
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

DATA_DIR = Path("data")
HISTORY_FILE = DATA_DIR / "search_history.json"


def load_history() -> list[dict]:
    if not HISTORY_FILE.exists():
        return []
    try:
        return json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
    except Exception:
        return []


def save_history(records: list[dict]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    HISTORY_FILE.write_text(json.dumps(records[-200:], indent=2), encoding="utf-8")


def record_search(tab: str, query_summary: str, tags: list[str], output_preview: str) -> list[dict]:
    history = load_history()
    history.append({
        "tab": tab,
        "query": query_summary,
        "tags": tags,
        "preview": output_preview[:600],
    })
    save_history(history)
    return history


def infer_user_profile(history: list[dict]) -> dict:
    if not history:
        return {"top_tags": [], "preferred_tab": "Balanced", "fallback_focus": "General redundancy & water safety"}

    tag_counts = Counter()
    tab_counts = Counter()
    for item in history:
        tab_counts[item.get("tab", "")] += 1
        for t in item.get("tags", []):
            if t:
                tag_counts[t.lower()] += 1

    top_tags = [k for k, _ in tag_counts.most_common(5)]
    preferred_tab = tab_counts.most_common(1)[0][0] if tab_counts else "Balanced"

    if any(x in " ".join(top_tags) for x in ["cyber", "vm", "linux", "osint", "radio"]):
        fallback_focus = "Offline documentation, Faraday/EMP basics, analog signaling"
    elif any(x in " ".join(top_tags) for x in ["cold", "alpine", "desert", "heat", "flood"]):
        fallback_focus = "Microclimate layering, passive solar stills, route discipline"
    else:
        fallback_focus = "Modular rationing, community shelter coordination, low-profile movement"

    return {
        "top_tags": top_tags,
        "preferred_tab": preferred_tab,
        "fallback_focus": fallback_focus,
    }


def similar_past_searches(current_text: str, history: list[dict], top_k: int = 3) -> list[dict]:
    docs = [f"{h.get('query', '')} {' '.join(h.get('tags', []))}" for h in history]
    if len(docs) < 2 or not current_text.strip():
        return []
    vec = TfidfVectorizer(stop_words="english")
    matrix = vec.fit_transform(docs + [current_text])
    scores = cosine_similarity(matrix[-1], matrix[:-1]).flatten()
    ranked = sorted(zip(scores, history), key=lambda x: x[0], reverse=True)
    return [item for score, item in ranked[:top_k] if score > 0.05]