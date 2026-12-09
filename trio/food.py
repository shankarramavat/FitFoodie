import os
import re
import requests
from dotenv import load_dotenv

load_dotenv()

WOLFRAM_QUERY_URL = "https://api.wolframalpha.com/v2/query"
OPENFOODFACTS_SEARCH_URL = "https://world.openfoodfacts.org/cgi/search.pl"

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
    "egg": {"fat": 5000.0, "carbohydrates": 600.0, "cholesterol": 186.0, "protein": 6300.0, "sodium": 71.0},
    "boiled egg": {"fat": 5000.0, "carbohydrates": 600.0, "cholesterol": 186.0, "protein": 6300.0, "sodium": 71.0},
    "chicken breast": {"fat": 3600.0, "carbohydrates": 0.0, "cholesterol": 85.0, "protein": 31000.0, "sodium": 74.0},
    "paneer": {"fat": 20000.0, "carbohydrates": 1200.0, "cholesterol": 56.0, "protein": 18000.0, "sodium": 18.0},
    "rice": {"fat": 400.0, "carbohydrates": 45000.0, "cholesterol": 0.0, "protein": 4300.0, "sodium": 2.0},
    "brown rice": {"fat": 1800.0, "carbohydrates": 45000.0, "cholesterol": 0.0, "protein": 5000.0, "sodium": 10.0},
    "oats": {"fat": 3500.0, "carbohydrates": 27000.0, "cholesterol": 0.0, "protein": 5000.0, "sodium": 2.0},
    "oatmeal": {"fat": 3500.0, "carbohydrates": 27000.0, "cholesterol": 0.0, "protein": 5000.0, "sodium": 115.0},
    "roti": {"fat": 1500.0, "carbohydrates": 22000.0, "cholesterol": 0.0, "protein": 3500.0, "sodium": 120.0},
    "dal": {"fat": 3000.0, "carbohydrates": 24000.0, "cholesterol": 0.0, "protein": 9000.0, "sodium": 240.0},
    "masala dosa": {"fat": 12000.0, "carbohydrates": 48000.0, "cholesterol": 0.0, "protein": 8000.0, "sodium": 420.0},
    "dosa": {"fat": 5000.0, "carbohydrates": 29000.0, "cholesterol": 0.0, "protein": 4000.0, "sodium": 220.0},
    "idli": {"fat": 400.0, "carbohydrates": 16000.0, "cholesterol": 0.0, "protein": 2500.0, "sodium": 150.0},
    "milk": {"fat": 8000.0, "carbohydrates": 12000.0, "cholesterol": 24.0, "protein": 8000.0, "sodium": 107.0},
    "curd": {"fat": 4000.0, "carbohydrates": 7000.0, "cholesterol": 15.0, "protein": 5000.0, "sodium": 70.0},
    "bread": {"fat": 1000.0, "carbohydrates": 15000.0, "cholesterol": 0.0, "protein": 2700.0, "sodium": 140.0},
    "salad": {"fat": 2000.0, "carbohydrates": 10000.0, "cholesterol": 0.0, "protein": 3000.0, "sodium": 80.0},
    "tofu": {"fat": 4800.0, "carbohydrates": 1900.0, "cholesterol": 0.0, "protein": 8000.0, "sodium": 7.0},
    "pizza": {"fat": 10000.0, "carbohydrates": 33000.0, "cholesterol": 25.0, "protein": 11000.0, "sodium": 600.0},
    "burger": {"fat": 14000.0, "carbohydrates": 30000.0, "cholesterol": 45.0, "protein": 15000.0, "sodium": 520.0},
    "momo": {"fat": 6000.0, "carbohydrates": 28000.0, "cholesterol": 15.0, "protein": 9000.0, "sodium": 380.0},
    "momos": {"fat": 6000.0, "carbohydrates": 28000.0, "cholesterol": 15.0, "protein": 9000.0, "sodium": 380.0},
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
                "page_size": 1,
            },
            timeout=6,
        )
        resp.raise_for_status()
        products = resp.json().get("products") or []
        if not products:
            return None
        nutriments = products[0].get("nutriments") or {}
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
    OpenFoodFacts and built-in common-food fallbacks if unavailable.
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
        fallback = _fallback_common_foods(food) or _fallback_openfoodfacts(food)
        if fallback:
            nutrients_data = fallback

    if servings != 1.0:
        nutrients_data = scale_nutrients(nutrients_data, servings)

    return [nutrients_data, image_url]
