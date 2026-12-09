import base64
import json
import os
import re
import requests
from dotenv import load_dotenv

load_dotenv()

GEMINI_MODEL_URLS = (
    "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent",
    "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent",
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
        "objects ordered from most likely to least likely, each with keys:\n"
        '- "name": short common food name (1-3 words)\n'
        '- "confidence": number 0-100\n'
        '- "fat_g": estimated total fat in grams per standard serving (number)\n'
        '- "carbohydrates_g": estimated total carbohydrates in grams per standard serving (number)\n'
        '- "protein_g": estimated protein in grams per standard serving (number)\n'
        '- "cholesterol_mg": estimated cholesterol in mg per standard serving (number)\n'
        '- "sodium_mg": estimated sodium in mg per standard serving (number)\n'
        'Example: [{"name":"pomegranate","confidence":96,"fat_g":1.8,"carbohydrates_g":29,"protein_g":2.6,"cholesterol_mg":0,"sodium_mg":5}]'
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
    resp = None
    last_exc = None
    for url in GEMINI_MODEL_URLS:
        try:
            resp = requests.post(
                url,
                headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
                json=payload,
                timeout=20,
            )
            resp.raise_for_status()
            break
        except Exception as exc:
            last_exc = exc
            resp = None
    if resp is None:
        raise last_exc
    data = resp.json()
    text = (
        data.get("candidates", [{}])[0]
        .get("content", {})
        .get("parts", [{}])[0]
        .get("text", "")
        .strip()
    )
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.MULTILINE).strip()
    parsed = json.loads(text)
    results = []
    for item in parsed[:top_k]:
        name = str(item.get("name", "")).strip()
        if name:
            nutrients_mg = {
                "fat": round(float(item.get("fat_g", 0) or 0) * 1000.0, 2),
                "carbohydrates": round(float(item.get("carbohydrates_g", 0) or 0) * 1000.0, 2),
                "protein": round(float(item.get("protein_g", 0) or 0) * 1000.0, 2),
                "cholesterol": round(float(item.get("cholesterol_mg", 0) or 0), 2),
                "sodium": round(float(item.get("sodium_mg", 0) or 0), 2),
            }
            results.append(
                {
                    "name": name,
                    "confidence": round(float(item.get("confidence", 85)), 1),
                    "nutrients_mg": nutrients_mg,
                }
            )
    if not results:
        raise RuntimeError("Gemini returned no food concepts.")
    return results


def food_identifier_candidates(image_data, top_k=5, filename=None):
    """
    Identify food candidates from `image_data` (bytes).
    Uses GEMINI_API_KEY if configured; falls back to descriptive filename hint if available.
    """
    gemini_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if gemini_key:
        try:
            return _identify_with_gemini(image_data, gemini_key, top_k=top_k)
        except Exception as exc:
            print(f"Gemini vision error: {exc}")
            hint = _guess_from_filename(filename)
            if hint:
                return [{"name": hint, "confidence": 65.0, "nutrients_mg": None}]
            raise RuntimeError(f"AI vision request failed: {exc}") from exc

    hint = _guess_from_filename(filename)
    if hint:
        return [{"name": hint, "confidence": 60.0, "nutrients_mg": None}]

    raise RuntimeError(
        "AI photo recognition requires GEMINI_API_KEY in Vercel Environment Variables. "
        "You can still type the dish name manually below."
    )


def food_identifier(image_data, filename=None):
    """Return the top predicted food item name for `image_data`."""
    candidates = food_identifier_candidates(image_data, top_k=1, filename=filename)
    return candidates[0]["name"]
