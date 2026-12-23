"""Daily AI backgrounds: FLUX.1 schnell on Cloudflare Workers AI (free daily allowance)."""
import base64
import io
import os

import requests
from PIL import Image

MODEL = "@cf/black-forest-labs/flux-1-schnell"


def background(prompt, path, style):
    """Return the saved image path, or None so the card falls back to the plain background."""
    account, token = os.getenv("CF_ACCOUNT_ID"), os.getenv("CF_API_TOKEN")
    if not (account and token and prompt):
        return None
    url = f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{MODEL}"
    for attempt in (1, 2):
        try:
            r = requests.post(url, headers={"Authorization": f"Bearer {token}"}, timeout=120,
                              json={"prompt": f"{prompt[:1500]}. {style}", "steps": 8})
            r.raise_for_status()
            data = base64.b64decode(r.json()["result"]["image"])
            Image.open(io.BytesIO(data)).convert("RGB").save(path, "JPEG", quality=95)
            return path
        except Exception as exc:  # an image must never block publishing
            print(f"Image attempt {attempt} failed: {exc}")
    return None
