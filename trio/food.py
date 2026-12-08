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


def get_nutrient_value(text_list, nutrient_name):
    """
    Extract nutrient value (converted to mg) from tokenized WolframAlpha output.
    """
    try:
        index = -1
        target = nutrient_name.lower()
        for i, word in enumerate(text_list):
            if word.lower().strip(",:;") == target:
                index = i
                break

        if index == -1 or index + 1 >= len(text_list):
            return 0.0

        raw_value = text_list[index + 1]
        unit = text_list[index + 2].lower() if index + 2 < len(text_list) else "mg"

        match = re.search(r"[\d.]+", raw_value)
        if not match:
            return 0.0

        numeric_value = float(match.group(0))

        if unit.startswith("g"):
            return round(numeric_value * 1000.0, 2)
        if unit.startswith("μg") or unit.startswith("mcg"):
            return round(numeric_value / 1000.0, 4)
        return round(numeric_value, 2)
    except (ValueError, IndexError):
        return 0.0


def _fallback_openfoodfacts(food):
    """
    Free fallback lookup via OpenFoodFacts (per 100g serving, converted to mg)
    when WolframAlpha returns no macro values.
    """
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
            timeout=8,
        )
        resp.raise_for_status()
        products = resp.json().get("products") or []
        if not products:
            return None
        nutriments = products[0].get("nutriments") or {}
        # OpenFoodFacts stores *_100g in grams (sodium in grams too)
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


def nutrients(food, servings=1.0):
    """
    Query WolframAlpha v2 JSON API for food nutritional information, with
    OpenFoodFacts fallback if unavailable.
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
            response = requests.get(WOLFRAM_QUERY_URL, params=params, timeout=15)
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

                tokens = result_text.split()
                nutrients_data = {
                    "fat": get_nutrient_value(tokens, "fat"),
                    "carbohydrates": get_nutrient_value(tokens, "carbohydrates"),
                    "cholesterol": get_nutrient_value(tokens, "cholesterol"),
                    "protein": get_nutrient_value(tokens, "protein"),
                    "sodium": get_nutrient_value(tokens, "sodium"),
                }
        except requests.RequestException as exc:
            print(f"Error querying WolframAlpha: {exc}")

    if not any(v > 0 for v in nutrients_data.values()):
        fallback = _fallback_openfoodfacts(food)
        if fallback:
            nutrients_data = fallback

    if servings != 1.0:
        nutrients_data = scale_nutrients(nutrients_data, servings)

    return [nutrients_data, image_url]
