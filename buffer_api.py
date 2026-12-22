import base64
import json
import os
import time
import requests

API = "https://api.buffer.com"
UPLOAD = "https://uploads.buffer.com/uploads"
calls = 0
MAX_CALLS = 20  # hard cap per run; free plan allows far more


def auth():
    return {"Authorization": f"Bearer {os.environ['BUFFER_ACCESS_TOKEN']}"}


def gql(query, variables=None):
    global calls
    calls += 1
    if calls > MAX_CALLS:
        raise RuntimeError("Safety cap reached: too many Buffer calls in one run")
    # No blind retry: retrying createPost could publish twice.
    r = requests.post(API, headers=auth(), json={"query": query, "variables": variables or {}}, timeout=60)
    r.raise_for_status()
    data = r.json()
    if data.get("errors"):
        raise RuntimeError(json.dumps(data["errors"], ensure_ascii=False))
    return data["data"]


def instagram_channel():
    found = []
    for org in gql("{ account { organizations { id } } }")["account"]["organizations"]:
        q = "query($o: OrganizationId!){ channels(input:{organizationId:$o}){ id service type } }"
        found += [(org["id"], c) for c in gql(q, {"o": org["id"]})["channels"]
                  if c["service"].lower() == "instagram"]
    if len(found) != 1:
        raise RuntimeError(f"Expected exactly 1 Instagram channel, found {len(found)}")
    org_id, ch = found[0]
    if (ch.get("type") or "").lower() == "profile":
        raise RuntimeError("Instagram must be a Creator/Business account for automatic publishing")
    return org_id, ch["id"]


def posts(org, channel, status):
    q = """query($i: PostsInput!){ posts(first: 100, input: $i){ edges { node {
        id FIELDS } } } }"""
    q = q.replace("FIELDS", "text dueAt metrics { type value }" if status == "sent" else "")
    i = {"organizationId": org, "filter": {"status": [status], "channelIds": [channel]},
         "sort": {"field": "dueAt", "direction": "desc"}}
    return [e["node"] for e in gql(q, {"i": i})["posts"]["edges"]]


def upload(org, path):
    b64 = lambda s: base64.b64encode(s.encode()).decode()
    data = path.read_bytes()
    headers = {**auth(), "Tus-Resumable": "1.0.0", "Content-Type": "application/offset+octet-stream",
               "Upload-Length": str(len(data)),
               "Upload-Metadata": f"filename {b64(path.name)},organizationId {b64(org)}"}
    for attempt in range(3):  # uploading twice is harmless
        r = requests.post(UPLOAD, headers=headers, data=data, timeout=180)
        if r.status_code == 201:
            break
        if attempt == 2:
            raise RuntimeError(f"Upload failed {r.status_code}: {r.text[:500]}")
        time.sleep(20)
    asset = r.json()
    if asset.get("status") != "ready":
        raise RuntimeError(f"Asset not ready: {asset}")
    return asset["id"]


def create_post(channel, text, assets, kind, due):
    q = """mutation($input: CreatePostInput!){ createPost(input:$input){
        ... on PostActionSuccess { post { id } } ... on MutationError { message } } }"""
    result = gql(q, {"input": {
        "text": text, "channelId": channel, "schedulingType": "automatic",
        "mode": "customScheduled", "dueAt": due, "assets": assets,
        "metadata": {"instagram": {"type": kind, "shouldShareToFeed": kind != "story"}},
    }})["createPost"]
    if not result.get("post"):
        raise RuntimeError(result.get("message", str(result)))
    return result["post"]["id"]
