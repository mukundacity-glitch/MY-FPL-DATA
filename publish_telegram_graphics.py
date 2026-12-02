"""Private graphics-only Telegram delivery; no Excel, Sheets or X publishing."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo

import requests
from dashboard import SHEETS, slug
from validate_delivery import validate

STATE = Path("output/telegram_graphics_receipts.json")
ET = ZoneInfo("America/New_York")
GAP = timedelta(minutes=45)


def persist(state):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    temp = STATE.with_suffix(".tmp")
    temp.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n")
    temp.replace(STATE)
    for args in (["git", "add", "--", str(STATE)],
                 ["git", "commit", "-m", "Save Telegram delivery receipt [skip ci]", "--", str(STATE)],
                 ["git", "push", "origin", "HEAD:main"]):
        result = subprocess.run(args, capture_output=True, timeout=45)
        if result.returncode:
            raise RuntimeError("Could not persist Telegram delivery receipt")


def choose(payload, state, now):
    # A new timestamp alone is not a reason to post. Each distinct report is
    # sent at most once per Eastern day, and only when its factual rows change.
    if state.get("last_attempt") and now - datetime.fromisoformat(state["last_attempt"]) < GAP:
        return None
    today = now.astimezone(ET).date().isoformat()
    entries = state.get("reports", {})
    candidates = []
    for index, name in enumerate(SHEETS):
        report = payload["sheets"][name]
        # Keep forecasts explicitly marked research-only out of automatic advice.
        if name == "Transfer Picks" and not payload.get("model_production_flags", {}).get("phase10_decision_release_ready"):
            continue
        identity = hashlib.sha256(json.dumps([payload["gameweek"], report["headers"], report["rows"]],
                                                sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        prior = entries.get(name, {})
        if prior.get("identity") == identity or prior.get("day") == today or prior.get("status") == "attempted":
            continue
        candidates.append((prior.get("at", ""), index, name, identity))
    return min(candidates)[2:] if candidates else None


def send(root, now=None, session=None):
    now = now or datetime.now(timezone.utc)
    validate(root, now, graphics_only=True)
    if os.environ.get("GITHUB_REF") != "refs/heads/main" or os.environ.get("GITHUB_EVENT_NAME") not in ("schedule", "workflow_dispatch"):
        raise RuntimeError("Telegram delivery is allowed only on the main scheduled or manual workflow")
    if not (5, 30) <= (now.astimezone(ET).hour, now.astimezone(ET).minute) < (23, 0):
        print("Outside graphics delivery window")
        return
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    chat = os.environ.get("TELEGRAM_CHAT_ID", "")
    if not token or not chat:
        raise RuntimeError("Telegram destination secrets are not configured in this repository")
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    payload = json.loads((root / "analytics.json").read_text())
    selected = choose(payload, state, now)
    if selected is None:
        print("No changed, eligible graphic due")
        return
    name, identity = selected
    key = slug(name)
    image = root / "Graphics" / (key + ".png")
    caption = (root / "Graphics" / (key + "_post.txt")).read_text()
    if image.stat().st_size > 10_000_000:
        raise ValueError("Graphic exceeds Telegram photo size")
    from PIL import Image
    with Image.open(image) as im:
        if sum(im.size) > 10000 or max(im.size)/min(im.size)>20:
            raise ValueError("Graphic exceeds Telegram photo dimension limits")
    state["last_attempt"] = now.isoformat()
    entry = {"identity": identity, "status": "attempted", "at": now.isoformat(),
             "day": now.astimezone(ET).date().isoformat()}
    state.setdefault("reports", {})[name] = entry
    # An uncertain network outcome is fenced durably; never replay it blindly.
    persist(state)
    client = session or requests.Session()
    try:
        with image.open("rb") as photo:
            response = client.post("https://api.telegram.org/bot" + token + "/sendPhoto",
                                   data={"chat_id": chat, "caption": caption},
                                   files={"photo": (image.name, photo, "image/png")},
                                   timeout=(15, 120), allow_redirects=False)
        if response.status_code != 200:
            if 400 <= response.status_code < 500:
                entry["status"] = "rejected"
                persist(state)
            raise RuntimeError("Telegram returned HTTP " + str(response.status_code))
        result = response.json()
        mid = result.get("result", {}).get("message_id")
        if not result.get("ok") or type(mid) is not int or mid <= 0:
            raise RuntimeError("Telegram message confirmation missing")
    except (requests.RequestException, ValueError):
        raise RuntimeError("Telegram delivery outcome uncertain; inspect destination before retry") from None
    entry.update(status="confirmed", message_id=mid)
    persist(state)
    print("Confirmed Telegram graphic:", name)


if __name__ == "__main__":
    import sys
    send(Path(sys.argv[1]))
