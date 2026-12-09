import json
import os
import re
import requests
from dotenv import load_dotenv

load_dotenv()

WOLFRAM_QUERY_URL = "https://api.wolframalpha.com/v2/query"
OPENFOODFACTS_SEARCH_URL = "https://world.openfoodfacts.org/cgi/search.pl"
GEMINI_MODEL_URLS = (
    "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent",
    "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent",
)

DEFAULT_NUTRIENTS = {
    "fat": 0.0,
    "carbohydrates": 0.0,
    "cholesterol": 0.0,
    "protein": 0.0,
    "sodium": 0.0,
}

# Built-in fallback nutrition values (in mg per standard serving) for common foods
COMMON_FOODS_MG = {
    "apple": {"fat": 300.0, "carbohydrates": 25000.0, "cholesterol": 0.0, "protein": 500.0, "sodium": 2.0},
    "banana": {"fat": 400.0, "carbohydrates": 27000.0, "cholesterol": 0.0, "protein": 1300.0, "sodium": 1.0},
    "pomegranate": {"fat": 1800.0, "carbohydrates": 29000.0, "cholesterol": 0.0, "protein": 2600.0, "sodium": 5.0},
    "mango": {"fat": 600.0, "carbohydrates": 25000.0, "cholesterol": 0.0, "protein": 1400.0, "sodium": 2.0},
    "orange": {"fat": 200.0, "carbohydrates": 15400.0, "cholesterol": 0.0, "protein": 1200.0, "sodium": 0.0},
    "watermelon": {"fat": 200.0, "carbohydrates": 11500.0, "cholesterol": 0.0, "protein": 900.0, "sodium": 2.0},
    "grapes": {"fat": 200.0, "carbohydrates": 27000.0, "cholesterol": 0.0, "protein": 1100.0, "sodium": 3.0},
    "strawberry": {"fat": 400.0, "carbohydrates": 11700.0, "cholesterol": 0.0, "protein": 1000.0, "sodium": 1.5},
    "egg": {"fat": 5000.0, "carbohydrates": 600.0, "cholesterol": 186.0, "protein": 6300.0, "sodium": 71.0},
    "boiled egg": {"fat": 5000.0, "carbohydrates": 600.0, "cholesterol": 186.0, "protein": 6300.0, "sodium": 71.0},
    "omelette": {"fat": 14000.0, "carbohydrates": 1500.0, "cholesterol": 370.0, "protein": 13000.0, "sodium": 320.0},
    "chicken breast": {"fat": 3600.0, "carbohydrates": 0.0, "cholesterol": 85.0, "protein": 31000.0, "sodium": 74.0},
    "chicken": {"fat": 7000.0, "carbohydrates": 0.0, "cholesterol": 88.0, "protein": 27000.0, "sodium": 82.0},
    "fish": {"fat": 5000.0, "carbohydrates": 0.0, "cholesterol": 65.0, "protein": 22000.0, "sodium": 70.0},
    "paneer": {"fat": 20000.0, "carbohydrates": 1200.0, "cholesterol": 56.0, "protein": 18000.0, "sodium": 18.0},
    "rice": {"fat": 400.0, "carbohydrates": 45000.0, "cholesterol": 0.0, "protein": 4300.0, "sodium": 2.0},
    "brown rice": {"fat": 1800.0, "carbohydrates": 45000.0, "cholesterol": 0.0, "protein": 5000.0, "sodium": 10.0},
    "biryani": {"fat": 12000.0, "carbohydrates": 52000.0, "cholesterol": 45.0, "protein": 18000.0, "sodium": 580.0},
    "oats": {"fat": 3500.0, "carbohydrates": 27000.0, "cholesterol": 0.0, "protein": 5000.0, "sodium": 2.0},
    "oatmeal": {"fat": 3500.0, "carbohydrates": 27000.0, "cholesterol": 0.0, "protein": 5000.0, "sodium": 115.0},
    "roti": {"fat": 1500.0, "carbohydrates": 22000.0, "cholesterol": 0.0, "protein": 3500.0, "sodium": 120.0},
    "chapati": {"fat": 1500.0, "carbohydrates": 22000.0, "cholesterol": 0.0, "protein": 3500.0, "sodium": 120.0},
    "paratha": {"fat": 9000.0, "carbohydrates": 32000.0, "cholesterol": 0.0, "protein": 5000.0, "sodium": 260.0},
    "dal": {"fat": 3000.0, "carbohydrates": 24000.0, "cholesterol": 0.0, "protein": 9000.0, "sodium": 240.0},
    "rajma": {"fat": 4000.0, "carbohydrates": 32000.0, "cholesterol": 0.0, "protein": 11000.0, "sodium": 310.0},
    "chole": {"fat": 6000.0, "carbohydrates": 35000.0, "cholesterol": 0.0, "protein": 10000.0, "sodium": 350.0},
    "khichdi": {"fat": 4500.0, "carbohydrates": 38000.0, "cholesterol": 0.0, "protein": 9500.0, "sodium": 320.0},
    "poha": {"fat": 4500.0, "carbohydrates": 34000.0, "cholesterol": 0.0, "protein": 4000.0, "sodium": 280.0},
    "upma": {"fat": 5000.0, "carbohydrates": 32000.0, "cholesterol": 0.0, "protein": 5000.0, "sodium": 290.0},
    "masala dosa": {"fat": 12000.0, "carbohydrates": 48000.0, "cholesterol": 0.0, "protein": 8000.0, "sodium": 420.0},
    "dosa": {"fat": 5000.0, "carbohydrates": 29000.0, "cholesterol": 0.0, "protein": 4000.0, "sodium": 220.0},
    "idli": {"fat": 400.0, "carbohydrates": 16000.0, "cholesterol": 0.0, "protein": 2500.0, "sodium": 150.0},
    "sambar": {"fat": 2500.0, "carbohydrates": 18000.0, "cholesterol": 0.0, "protein": 5000.0, "sodium": 340.0},
    "milk": {"fat": 8000.0, "carbohydrates": 12000.0, "cholesterol": 24.0, "protein": 8000.0, "sodium": 107.0},
    "curd": {"fat": 4000.0, "carbohydrates": 7000.0, "cholesterol": 15.0, "protein": 5000.0, "sodium": 70.0},
    "bread": {"fat": 1000.0, "carbohydrates": 15000.0, "cholesterol": 0.0, "protein": 2700.0, "sodium": 140.0},
    "sandwich": {"fat": 9000.0, "carbohydrates": 30000.0, "cholesterol": 20.0, "protein": 11000.0, "sodium": 480.0},
    "salad": {"fat": 2000.0, "carbohydrates": 10000.0, "cholesterol": 0.0, "protein": 3000.0, "sodium": 80.0},
    "tofu": {"fat": 4800.0, "carbohydrates": 1900.0, "cholesterol": 0.0, "protein": 8000.0, "sodium": 7.0},
    "pasta": {"fat": 6000.0, "carbohydrates": 44000.0, "cholesterol": 0.0, "protein": 9000.0, "sodium": 320.0},
    "noodles": {"fat": 7000.0, "carbohydrates": 42000.0, "cholesterol": 0.0, "protein": 8000.0, "sodium": 550.0},
    "pizza": {"fat": 10000.0, "carbohydrates": 33000.0, "cholesterol": 25.0, "protein": 11000.0, "sodium": 600.0},
    "burger": {"fat": 14000.0, "carbohydrates": 30000.0, "cholesterol": 45.0, "protein": 15000.0, "sodium": 520.0},
    "momo": {"fat": 6000.0, "carbohydrates": 28000.0, "cholesterol": 15.0, "protein": 9000.0, "sodium": 380.0},
    "momos": {"fat": 6000.0, "carbohydrates": 28000.0, "cholesterol": 15.0, "protein": 9000.0, "sodium": 380.0},
    "smoothie": {"fat": 5000.0, "carbohydrates": 36000.0, "cholesterol": 8.0, "protein": 9000.0, "sodium": 80.0},
    "coffee": {"fat": 1500.0, "carbohydrates": 6000.0, "cholesterol": 5.0, "protein": 1500.0, "sodium": 25.0},
    "tea": {"fat": 1500.0, "carbohydrates": 8000.0, "cholesterol": 5.0, "protein": 1200.0, "sodium": 20.0},
}


def estimate_calories(nutrients_dict):
    """Estimate calories (kcal) from macro values stored in milligrams."""
    fat_g = float(nutrients_dict.get("fat", 0) or 0) / 1000.0
    carbs_g = float(nutrients_dict.get("carbohydrates", 0) or 0) / 1000.0
    protein_g = float(nutrients_dict.get("protein", 0) or 0) / 1000.0
    return round(fat_g * 9.0 + carbs_g * 4.0 + protein_g * 4.0, 1)


def scale_nutrients(nutrients_dict, servings=1.0):
    """Scale nutrient values by a serving multiplier."""
    return {
        key: round(float(val or 0) * servings, 2)
        for key, val in nutrients_dict.items()
    }


def _to_mg(value_float, unit_str):
    unit = (unit_str or "mg").lower()
    if unit.startswith("g"):
        return round(value_float * 1000.0, 2)
    if unit.startswith(("μg", "ug", "mcg")):
        return round(value_float / 1000.0, 4)
    return round(value_float, 2)


def _extract_from_text(text, patterns):
    lowered = text.lower()
    for pat in patterns:
        match = re.search(pat, lowered)
        if match:
            try:
                return _to_mg(float(match.group(1)), match.group(2))
            except ValueError:
                continue
    return 0.0


def get_nutrient_value(text_or_tokens, nutrient_name):
    """
    Extract nutrient value (converted to mg) from WolframAlpha plaintext or token list.
    Avoids false matches like 'fat calories' by prioritizing 'total fat'.
    """
    text = " ".join(text_or_tokens) if isinstance(text_or_tokens, list) else str(text_or_tokens)
    name = nutrient_name.lower()

    if name == "fat":
        patterns = [
            r"total\s+fat\s+([\d.]+)\s*(μg|mcg|ug|mg|g)",
            r"(?<!saturated\s)(?<!trans\s)\bfat\s+([\d.]+)\s*(μg|mcg|ug|mg|g)",
        ]
    elif name in ("carbohydrates", "carbohydrate"):
        patterns = [
            r"total\s+carbohydrates?\s+([\d.]+)\s*(μg|mcg|ug|mg|g)",
            r"\bcarbohydrates?\s+([\d.]+)\s*(μg|mcg|ug|mg|g)",
        ]
    else:
        patterns = [rf"\b{re.escape(name)}\s+([\d.]+)\s*(μg|mcg|ug|mg|g)"]

    return _extract_from_text(text, patterns)


def _fallback_gemini(food):
    gemini_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not gemini_key:
        return None
    prompt = (
        f"Give standard single-serving nutrition facts for '{food}'. Return ONLY valid JSON with keys: "
        '"fat_g", "carbohydrates_g", "protein_g", "cholesterol_mg", "sodium_mg" (all numbers).'
    )
    try:
        resp = None
        for url in GEMINI_MODEL_URLS:
            candidate_resp = requests.post(
                url,
                headers={"x-goog-api-key": gemini_key, "Content-Type": "application/json"},
                json={"contents": [{"parts": [{"text": prompt}]}]},
                timeout=10,
            )
            if candidate_resp.ok:
                resp = candidate_resp
                break
        if resp is None:
            return None
        text = (
            resp.json()
            .get("candidates", [{}])[0]
            .get("content", {})
            .get("parts", [{}])[0]
            .get("text", "")
            .strip()
        )
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.MULTILINE).strip()
        parsed = json.loads(text)
        data = {
            "fat": round(float(parsed.get("fat_g", 0) or 0) * 1000.0, 2),
            "carbohydrates": round(float(parsed.get("carbohydrates_g", 0) or 0) * 1000.0, 2),
            "protein": round(float(parsed.get("protein_g", 0) or 0) * 1000.0, 2),
            "cholesterol": round(float(parsed.get("cholesterol_mg", 0) or 0), 2),
            "sodium": round(float(parsed.get("sodium_mg", 0) or 0), 2),
        }
        if any(v > 0 for v in data.values()):
            return data
    except Exception as exc:
        print(f"Gemini nutrition fallback error: {exc}")
    return None


def _fallback_openfoodfacts(food):
    """Free fallback lookup via OpenFoodFacts (per 100g serving, converted to mg)."""
    try:
        resp = requests.get(
            OPENFOODFACTS_SEARCH_URL,
            params={
                "search_terms": food,
                "search_simple": 1,
                "action": "process",
                "json": 1,
                "page_size": 5,
            },
            headers={"User-Agent": "FitFoodie/1.0 (https://fit-foodie-e7ix.vercel.app)"},
            timeout=6,
        )
        resp.raise_for_status()
        for product in resp.json().get("products") or []:
            nutriments = product.get("nutriments") or {}
            data = {
                "fat": round(float(nutriments.get("fat_100g", 0) or 0) * 1000.0, 2),
                "carbohydrates": round(float(nutriments.get("carbohydrates_100g", 0) or 0) * 1000.0, 2),
                "cholesterol": round(float(nutriments.get("cholesterol_100g", 0) or 0) * 1000.0, 2),
                "protein": round(float(nutriments.get("proteins_100g", 0) or 0) * 1000.0, 2),
                "sodium": round(float(nutriments.get("sodium_100g", 0) or 0) * 1000.0, 2),
            }
            if any(v > 0 for v in data.values()):
                return data
    except Exception as exc:
        print(f"OpenFoodFacts fallback error: {exc}")
    return None


def _fallback_common_foods(food):
    key = food.lower().strip()
    if key in COMMON_FOODS_MG:
        return COMMON_FOODS_MG[key].copy()
    for candidate, vals in COMMON_FOODS_MG.items():
        if candidate in key:
            return vals.copy()
    return None


def nutrients(food, servings=1.0):
    """
    Query WolframAlpha v2 JSON API for food nutritional information, with
    Gemini, built-in common foods, and OpenFoodFacts fallbacks if unavailable.
    Returns [nutrients_dict_in_mg, nutrition_label_image_url].
    """
    app_id = os.getenv("WOLFRAM_APP_ID")
    image_url = ""
    nutrients_data = DEFAULT_NUTRIENTS.copy()

    if app_id:
        params = {
            "input": f"{food} nutritional info",
            "appid": app_id,
            "output": "json",
        }
        try:
            response = requests.get(WOLFRAM_QUERY_URL, params=params, timeout=12)
            response.raise_for_status()
            payload = response.json()
            query_result = payload.get("queryresult", {})
            pods = query_result.get("pods") or []

            if query_result.get("success") and pods:
                for pod in pods:
                    if "nutrition" in pod.get("title", "").lower():
                        subpods = pod.get("subpods") or []
                        if subpods and subpods[0].get("img", {}).get("src"):
                            image_url = subpods[0]["img"]["src"]
                            break
                if not image_url and len(pods) > 1:
                    subpods = pods[1].get("subpods") or []
                    if subpods and subpods[0].get("img", {}).get("src"):
                        image_url = subpods[0]["img"]["src"]

                result_text = ""
                for pod in pods:
                    if pod.get("primary"):
                        subpods = pod.get("subpods") or []
                        if subpods:
                            result_text = subpods[0].get("plaintext", "")
                            break
                if not result_text and len(pods) > 1:
                    subpods = pods[1].get("subpods") or []
                    if subpods:
                        result_text = subpods[0].get("plaintext", "")

                nutrients_data = {
                    "fat": get_nutrient_value(result_text, "fat"),
                    "carbohydrates": get_nutrient_value(result_text, "carbohydrates"),
                    "cholesterol": get_nutrient_value(result_text, "cholesterol"),
                    "protein": get_nutrient_value(result_text, "protein"),
                    "sodium": get_nutrient_value(result_text, "sodium"),
                }
        except requests.RequestException as exc:
            print(f"Error querying WolframAlpha: {exc}")

    if not any(v > 0 for v in nutrients_data.values()):
        fallback = (
            _fallback_gemini(food)
            or _fallback_common_foods(food)
            or _fallback_openfoodfacts(food)
        )
        if fallback:
            nutrients_data = fallback

    if servings != 1.0:
        nutrients_data = scale_nutrients(nutrients_data, servings)

    return [nutrients_data, image_url]
