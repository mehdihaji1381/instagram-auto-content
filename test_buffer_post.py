import base64
import html
import json
import os
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

import requests

BUFFER_TOKEN = os.environ["BUFFER_ACCESS_TOKEN"]
BUFFER_API = "https://api.buffer.com"
BUFFER_UPLOAD = "https://uploads.buffer.com/uploads"

# Free-to-use Pexels photo page; the image itself is resolved from its og:image tag.
PHOTO_PAGE = "https://www.pexels.com/photo/black-electric-guitar-with-amplifier-in-studio-36288923/"

CAPTION = """صدای راک از جزئیات ساخته می‌شه؛ از انتخاب صدای آمپ تا کنترل نویز و میوتینگ. 🎸

تو بیشتر طرفدار ریف‌های سنگین‌تری یا لیدهای ملودیک؟

برای نت و تبلچر گیتار راک و متال، سری به https://frued.ir بزن.

عکس: William Finn / Pexels"""

class MetaImageParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.image = None

    def handle_starttag(self, tag, attrs):
        if tag.lower() != "meta":
            return
        values = dict(attrs)
        if values.get("property", "").lower() == "og:image":
            self.image = values.get("content")
        elif values.get("name", "").lower() == "twitter:image" and not self.image:
            self.image = values.get("content")


def gql(query, variables=None):
    response = requests.post(
        BUFFER_API,
        headers={
            "Authorization": f"Bearer {BUFFER_TOKEN}",
            "Content-Type": "application/json",
        },
        json={"query": query, "variables": variables or {}},
        timeout=45,
    )
    response.raise_for_status()
    payload = response.json()
    if payload.get("errors"):
        raise RuntimeError(json.dumps(payload["errors"], ensure_ascii=False))
    return payload["data"]


def main():
    # 1) Resolve a direct image URL from the Pexels photo page.
    page = requests.get(
        PHOTO_PAGE,
        headers={"User-Agent": "Mozilla/5.0 (compatible; FruedContentBot/1.0)"},
        timeout=45,
    )
    page.raise_for_status()
    parser = MetaImageParser()
    parser.feed(page.text)
    image_url = parser.image
    if not image_url or not image_url.startswith("https://"):
        raise RuntimeError("Could not find a direct image URL on the Pexels photo page.")

    photo = requests.get(image_url, headers={"User-Agent": "Mozilla/5.0"}, timeout=60)
    photo.raise_for_status()
    content_type = photo.headers.get("Content-Type", "").lower()
    if not content_type.startswith("image/"):
        raise RuntimeError(f"Pexels returned a non-image file: {content_type}")

    extension = ".png" if "png" in content_type else ".jpg"
    filename = f"frued-test-guitar{extension}"
    image_path = Path(filename)
    image_path.write_bytes(photo.content)

    # 2) Find the Instagram channel in the Buffer account.
    account = gql("""
      query {
        account {
          organizations {
            id
            name
          }
        }
      }
    """)
    matches = []
    for org in account["account"]["organizations"]:
        channels = gql(f"""
          query {{
            channels(input: {{ organizationId: "{org['id']}" }}) {{
              id
              name
              service
            }}
          }}
        """)["channels"]
        for channel in channels:
            if (channel.get("service") or "").lower() == "instagram":
                matches.append((org, channel))

    if len(matches) == 0:
        raise RuntimeError("No Instagram channel was found in this Buffer account.")
    if len(matches) > 1:
        names = [f"{org['name']} / {channel['name']}" for org, channel in matches]
        raise RuntimeError(
            "More than one Instagram channel was found. To avoid posting to the wrong page, "
            "please select one first: " + " | ".join(names)
        )

    org, channel = matches[0]

    # 3) Upload the image to Buffer (one-request tus upload, suitable for this small image).
    encoded_filename = base64.b64encode(filename.encode()).decode()
    encoded_org = base64.b64encode(org["id"].encode()).decode()
    upload = requests.post(
        BUFFER_UPLOAD,
        headers={
            "Authorization": f"Bearer {BUFFER_TOKEN}",
            "Tus-Resumable": "1.0.0",
            "Content-Type": "application/offset+octet-stream",
            "Upload-Length": str(image_path.stat().st_size),
            "Upload-Metadata": f"filename {encoded_filename},organizationId {encoded_org}",
        },
        data=image_path.read_bytes(),
        timeout=90,
    )
    if upload.status_code not in (200, 201):
        raise RuntimeError(
            f"Buffer image upload failed ({upload.status_code}): {upload.text[:1000]}. "
            "The API key may need the assets:write permission."
        )
    asset = upload.json()
    if asset.get("status") not in (None, "ready"):
        raise RuntimeError(f"Buffer image is not ready: {json.dumps(asset, ensure_ascii=False)}")

    # 4) Publish exactly one image post immediately to the discovered Instagram channel.
    mutation = """
      mutation CreateFruedTestPost($input: CreatePostInput!) {
        createPost(input: $input) {
          ... on PostActionSuccess {
            post { id text status }
          }
          ... on MutationError {
            message
          }
        }
      }
    """
    result = gql(mutation, {
        "input": {
            "text": CAPTION,
            "channelId": channel["id"],
            "schedulingType": "automatic",
            "mode": "shareNow",
            "assets": [{"image": {"id": asset["id"]}}],
            "metadata": {
                "instagram": {
                    "type": "post",
                    "shouldShareToFeed": True
                }
            }
        }
    })["createPost"]

    if result.get("message"):
        raise RuntimeError(f"Buffer could not create the Instagram post: {result['message']}")
    post = result.get("post")
    if not post:
        raise RuntimeError(f"Unexpected Buffer response: {json.dumps(result, ensure_ascii=False)}")

    print("POST_REQUEST_ACCEPTED")
    print(f"Instagram channel: {channel['name']}")
    print(f"Buffer post ID: {post['id']}")
    print(f"Returned status: {post.get('status', 'not provided')}")
    print("The post was submitted for immediate publishing. Check Buffer/Instagram for final delivery status.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
