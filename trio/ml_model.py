import base64
import json
import os
import re
import requests
from dotenv import load_dotenv

load_dotenv()

GEMINI_MODEL_URL = (
    "https://generativelanguage.googleapis.com/v1beta/models/"
    "gemini-2.5-flash:generateContent"
)

GENERIC_FILENAME_WORDS = {
    "image", "img", "photo", "pic", "picture", "upload", "file", "download",
    "screenshot", "capture", "food", "meal", "dish", "camera", "dcim", "whatsapp",
}


def _guess_from_filename(filename):
    """Extract a human food hint from descriptive filenames like 'apple.jpg'."""
    if not filename:
        return None
    stem = os.path.splitext(os.path.basename(filename))[0].lower()
    cleaned = re.sub(r"[^a-z\s_-]+", " ", stem).replace("_", " ").replace("-", " ")
    words = [w for w in cleaned.split() if len(w) >= 3 and w not in GENERIC_FILENAME_WORDS]
    if words:
        return " ".join(words[:3])
    return None


def _identify_with_gemini(image_data, api_key, top_k=5):
    encoded_image = base64.b64encode(image_data).decode("utf-8")
    prompt = (
        f"Identify the food item(s) in this photo. Return ONLY a valid JSON array of up to {top_k} "
        "objects ordered from most likely to least likely, each with keys "
        '"name" (short common food name, 1-3 words) and "confidence" (number 0-100). '
        'Example: [{"name": "masala dosa", "confidence": 94}, {"name": "crepe", "confidence": 70}]'
    )
    payload = {
        "contents": [
            {
                "parts": [
                    {"text": prompt},
                    {
                        "inline_data": {
                            "mime_type": "image/jpeg",
                            "data": encoded_image,
                        }
                    },
                ]
            }
        ]
    }
    resp = requests.post(
        GEMINI_MODEL_URL,
        params={"key": api_key},
        json=payload,
        timeout=20,
    )
    resp.raise_for_status()
    data = resp.json()
    text = (
        data.get("candidates", [{}])[0]
        .get("content", {})
        .get("parts", [{}])[0]
        .get("text", "")
        .strip()
    )
    # Strip optional markdown code fences
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.MULTILINE).strip()
    parsed = json.loads(text)
    results = []
    for item in parsed[:top_k]:
        name = str(item.get("name", "")).strip()
        if name:
            results.append(
                {
                    "name": name,
                    "confidence": round(float(item.get("confidence", 85)), 1),
                }
            )
    if not results:
        raise RuntimeError("Gemini returned no food concepts.")
    return results


def food_identifier_candidates(image_data, top_k=5, filename=None):
    """
    Identify food candidates from `image_data` (bytes).
    Uses GEMINI_API_KEY if configured; returns fallback hint or raises clear message.
    """
    gemini_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if gemini_key:
        try:
            return _identify_with_gemini(image_data, gemini_key, top_k=top_k)
        except Exception as exc:
            print(f"Gemini vision error: {exc}")
            hint = _guess_from_filename(filename)
            if hint:
                return [{"name": hint, "confidence": 65.0}]
            raise RuntimeError(f"AI vision request failed: {exc}") from exc

    # Clarifai retired its public api.clarifai.com endpoints in 2026;
    # fall back cleanly to filename hint if descriptive, otherwise raise clear setup hint.
    hint = _guess_from_filename(filename)
    if hint:
        return [{"name": hint, "confidence": 60.0}]

    raise RuntimeError(
        "AI photo recognition requires GEMINI_API_KEY in Vercel Environment Variables "
        "(Clarifai public endpoints were shut down). You can still type the dish name manually below."
    )


def food_identifier(image_data, filename=None):
    """Return the top predicted food item name for `image_data`."""
    candidates = food_identifier_candidates(image_data, top_k=1, filename=filename)
    return candidates[0]["name"]
