import argparse
import datetime
import json
import os
from pathlib import Path
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
SLOTS_IST = [(3, 45), (15, 45)]
STATE_PATH = Path("3.45-work/state/youtube-345-slots.json")


def next_slot_ist() -> datetime.datetime:
    now = datetime.datetime.now(IST)
    candidates = []
    for day_offset in (0, 1, 2):
        day = (now + datetime.timedelta(days=day_offset)).date()
        for hh, mm in SLOTS_IST:
            dt = datetime.datetime(day.year, day.month, day.day, hh, mm, tzinfo=IST)
            if dt > now + datetime.timedelta(minutes=5):
                candidates.append(dt)
    return sorted(candidates)[0]


def load_state() -> dict:
    if STATE_PATH.exists():
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    return {"slots": {}}


def save_state(state: dict):
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, indent=2), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check-slot", action="store_true")
    parser.add_argument("--video")
    parser.add_argument("--script")
    args = parser.parse_args()

    slot_dt = next_slot_ist()
    slot_key = slot_dt.strftime("%Y-%m-%dT%H:%M+05:30")
    state = load_state()

    if args.check_slot:
        print("no" if slot_key in state.get("slots", {}) else "yes")
        return

    if not args.video or not args.script:
        raise SystemExit("Provide --video and --script")

    if slot_key in state.get("slots", {}):
        print(f"Slot {slot_key} already uploaded; skipping duplicate.")
        return

    script = json.loads(Path(args.script).read_text(encoding="utf-8"))
    creds = Credentials(
        token=None,
        refresh_token=os.environ["YOUTUBE_REFRESH_TOKEN"],
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ["YOUTUBE_CLIENT_ID"],
        client_secret=os.environ["YOUTUBE_CLIENT_SECRET"],
        scopes=["https://www.googleapis.com/auth/youtube.upload"],
    )
    yt = build("youtube", "v3", credentials=creds)
    publish_at_utc = slot_dt.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    body = {
        "snippet": {
            "title": script["title"][:100],
            "description": script["description"],
            "tags": script.get("tags", ["shorts", "ai", "coding"]),
            "categoryId": "28",
        },
        "status": {
            "privacyStatus": "private",
            "publishAt": publish_at_utc,
            "selfDeclaredMadeForKids": False,
        },
    }
    media = MediaFileUpload(args.video, chunksize=-1, resumable=True, mimetype="video/mp4")
    res = yt.videos().insert(part="snippet,status", body=body, media_body=media).execute()
    vid = res["id"]

    state.setdefault("slots", {})[slot_key] = {
        "youtube_video_id": vid,
        "script_id": script["id"],
        "publish_at_utc": publish_at_utc,
    }
    save_state(state)
    print(f"Scheduled YouTube Short {vid} for {slot_key} ({publish_at_utc})")


if __name__ == "__main__":
    main()
