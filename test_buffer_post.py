
import base64
import json
import os
import sys
from pathlib import Path

import requests

BUFFER_TOKEN = os.environ["BUFFER_ACCESS_TOKEN"]
BUFFER_API = "https://api.buffer.com"
BUFFER_UPLOAD = "https://uploads.buffer.com/uploads"

# Direct image URL - no webpage scraping
IMAGE_URL = (
    "https://images.unsplash.com/photo-1721159625645-917ff3aa7525"
    "?auto=format&fit=crop&fm=jpg&crop=entropy&w=1080&h=1350&q=85"
)

CAPTION = """صدای راک از جزئیات ساخته می‌شه؛ از انتخاب صدای آمپ تا کنترل نویز و میوتینگ. 🎸

تو بیشتر طرفدار ریف‌های سنگین‌تری یا لیدهای ملودیک؟

برای نت و تبلچر گیتار راک و متال، سری به https://frued.ir بزن.

عکس: Nikolas Mitsiggas / Unsplash"""


def gql(query, variables=None):
    response = requests.post(
        BUFFER_API,
        headers={
            "Authorization": f"Bearer {BUFFER_TOKEN}",
            "Content-Type": "application/json",
        },
        json={
            "query": query,
            "variables": variables or {}
        },
        timeout=45,
    )

    response.raise_for_status()
    payload = response.json()

    if payload.get("errors"):
        raise RuntimeError(
            json.dumps(payload["errors"], ensure_ascii=False)
        )

    return payload["data"]


def main():

    # 1. Download guitar image directly
    photo = requests.get(
        IMAGE_URL,
        headers={"User-Agent": "Mozilla/5.0"},
        timeout=60,
    )

    photo.raise_for_status()

    if not photo.headers.get("Content-Type", "").lower().startswith("image/"):
        raise RuntimeError("Image URL did not return an image.")

    image_path = Path("frued-test-guitar.jpg")
    image_path.write_bytes(photo.content)

    print("Image downloaded successfully.")

    # 2. Find Instagram channel in Buffer
    organizations = gql("""
        query GetOrganizations {
            account {
                organizations {
                    id
                    name
                }
            }
        }
    """)["account"]["organizations"]

    matches = []

    for org in organizations:

        channels = gql("""
            
query GetChannels($organizationId: OrganizationId!) {

                channels(input: {
                    organizationId: $organizationId
                }) {
                    id
                    name
                    service
                    type
                }
            }
        """, {
            "organizationId": org["id"]
        })["channels"]

        for channel in channels:

            if (channel.get("service") or "").lower() == "instagram":
                matches.append((org, channel))

    if not matches:
        raise RuntimeError("No Instagram channel found in Buffer.")

    if len(matches) > 1:
        names = [
            f"{o['name']} / {c['name']}"
            for o, c in matches
        ]

        raise RuntimeError(
            "Multiple Instagram channels found: " + " | ".join(names)
        )

    org, channel = matches[0]

    channel_type = (channel.get("type") or "").lower()

    scheduling_type = (
        "notification"
        if channel_type == "profile"
        else "automatic"
    )

    print("Instagram channel found:", channel["name"])

    # 3. Upload image to Buffer
    filename = base64.b64encode(
        image_path.name.encode()
    ).decode()

    organization_id = base64.b64encode(
        org["id"].encode()
    ).decode()

    upload = requests.post(
        BUFFER_UPLOAD,
        headers={
            "Authorization": f"Bearer {BUFFER_TOKEN}",
            "Tus-Resumable": "1.0.0",
            "Content-Type": "application/offset+octet-stream",
            "Upload-Length": str(image_path.stat().st_size),
            "Upload-Metadata": (
                f"filename {filename},"
                f"organizationId {organization_id}"
            ),
        },
        data=image_path.read_bytes(),
        timeout=90,
    )

    if upload.status_code != 201:
        raise RuntimeError(
            f"Buffer upload failed ({upload.status_code}): "
            f"{upload.text[:1200]}"
        )

    asset = upload.json()

    if asset.get("status") != "ready":
        raise RuntimeError(
            "Buffer image is not ready: "
            + json.dumps(asset, ensure_ascii=False)
        )

    print("Image uploaded to Buffer.")

    # 4. Create exactly one Instagram feed post
    mutation = """
        mutation CreateFruedTestPost($input: CreatePostInput!) {
            createPost(input: $input) {
                ... on PostActionSuccess {
                    post {
                        id
                        text
                        status
                    }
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
            "schedulingType": scheduling_type,
            "mode": "shareNow",
            "assets": [
                {
                    "image": {
                        "id": asset["id"]
                    }
                }
            ],
            "metadata": {
                "instagram": {
                    "type": "post",
                    "shouldShareToFeed": True
                }
            }
        }
    })["createPost"]

    if result.get("message"):
        raise RuntimeError(result["message"])

    post = result.get("post")

    if not post:
        raise RuntimeError(
            "Unexpected Buffer response: "
            + json.dumps(result, ensure_ascii=False)
        )

    print("POST_REQUEST_ACCEPTED")
    print("Instagram:", channel["name"])
    print("Buffer post ID:", post["id"])
    print("Status:", post.get("status"))

    print(
        "Check Buffer and Instagram for final publishing status."
    )


if __name__ == "__main__":

    try:
        main()

    except Exception as exc:
        print("ERROR:", exc, file=sys.stderr)
        sys.exit(1)
