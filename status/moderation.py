"""Automatic nudity check for donation photos (Hugging Face free Inference API).

Fail-closed: if the check cannot run, the photo is "pending" and is NOT shown publicly.
"""
import json
import os
import urllib.error
import urllib.request

DEFAULT_URL = "https://router.huggingface.co/hf-inference/models/Falconsai/nsfw_image_detection"


class ModerationError(Exception):
    pass


def nsfw_score(image_bytes):
    token = os.environ.get("HF_API_TOKEN")
    if not token:
        raise ModerationError("HF_API_TOKEN is not set")
    request = urllib.request.Request(
        os.environ.get("HF_MODEL_URL", DEFAULT_URL),
        data=image_bytes,
        method="POST",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/octet-stream"},
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            payload = json.loads(response.read().decode())
    except (urllib.error.URLError, TimeoutError, ValueError) as error:
        raise ModerationError(str(error)) from error
    if isinstance(payload, list) and payload and isinstance(payload[0], list):
        payload = payload[0]
    if isinstance(payload, list):
        for item in payload:
            if isinstance(item, dict) and str(item.get("label", "")).lower() == "nsfw":
                return float(item["score"])
    raise ModerationError("Unexpected response from moderation API")


def classify_image(image_bytes):
    """Return (status, score). status is "safe", "rejected" or "pending"."""
    try:
        score = nsfw_score(image_bytes)
    except ModerationError:
        return "pending", None
    threshold = float(os.environ.get("NSFW_THRESHOLD", "0.5"))
    return ("rejected" if score >= threshold else "safe"), score
