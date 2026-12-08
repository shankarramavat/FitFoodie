import base64
import os
import requests
from dotenv import load_dotenv

load_dotenv()

CLARIFAI_FOOD_MODEL_URL = (
    "https://api.clarifai.com/v2/users/clarifai/apps/main/models/"
    "food-item-recognition/versions/1d5fd481e0cf4826aa72ec3ff049e044/outputs"
)


def food_identifier_candidates(image_data, top_k=5):
    """
    Given `image_data` (bytes), call Clarifai food-item-recognition REST API
    and return a list of top predicted items: [{"name": str, "confidence": float}, ...].
    """
    clarifai_key = os.getenv("CLARIFAI_API_KEY")
    if not clarifai_key:
        raise RuntimeError("CLARIFAI_API_KEY is not configured in environment variables.")

    encoded_image = base64.b64encode(image_data).decode("utf-8")
    headers = {
        "Authorization": f"Key {clarifai_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "inputs": [
            {
                "data": {
                    "image": {
                        "base64": encoded_image,
                    }
                }
            }
        ]
    }

    try:
        response = requests.post(
            CLARIFAI_FOOD_MODEL_URL,
            headers=headers,
            json=payload,
            timeout=20,
        )
        response.raise_for_status()
        data = response.json()
    except requests.RequestException as exc:
        raise RuntimeError(f"Error calling Clarifai API: {exc}") from exc

    status = data.get("status", {})
    if status.get("code") != 10000:
        raise RuntimeError(
            f"Clarifai API returned failure: code={status.get('code')}, "
            f"description={status.get('description')}"
        )

    outputs = data.get("outputs") or []
    if not outputs:
        raise RuntimeError("Clarifai returned no outputs.")

    concepts = outputs[0].get("data", {}).get("concepts") or []
    if not concepts:
        raise RuntimeError("Clarifai output missing food concepts.")

    return [
        {
            "name": c["name"],
            "confidence": round(float(c.get("value", 0)) * 100, 1),
        }
        for c in concepts[:top_k]
    ]


def food_identifier(image_data):
    """Return the top predicted food item name for `image_data`."""
    candidates = food_identifier_candidates(image_data, top_k=1)
    return candidates[0]["name"]
