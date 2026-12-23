"""QUICK BYTES CLI.
  python -m studio.quickbytes.pipeline generate            write the next short (LLM + fact-check), print its id
  python -m studio.quickbytes.pipeline render  ID          voice, music, frames, final.mp4, cover, QA report
  python -m studio.quickbytes.pipeline next                print the oldest approved short not yet on Instagram
  python -m studio.quickbytes.pipeline publish ID [--now]  post to Instagram (official Graph API) at the QUICK BYTES slot
Publishing reuses studio.publish.instagram: owner approval + QA gates + idempotent latch, nothing reported as
published unless Instagram returned a media id."""
from __future__ import annotations
import argparse, json, sys
from ..core import ROOT, State, config
from . import render as R


def load_any(sid: str) -> dict:
    d = ROOT / "shorts" / sid
    f = d / "conversation.json" if (d / "conversation.json").exists() else d / "short.json"
    return json.loads(f.read_text())


def next_unposted() -> str:
    d = ROOT / "shorts"
    for p in sorted(d.iterdir()) if d.exists() else []:
        if not ((p / "short.json").exists() or (p / "conversation.json").exists()):
            continue
        s = load_any(p.name)
        if s.get("approved_for_publish") and not State(s["id"]).get("publish").get("media_id"):
            return s["id"]
    return ""


SERIES_KEY = "3bharth"


def publish(sid: str, now: bool = False) -> int:
    """Posts at the 3bharth video slots (config "3bharth_slots_ist", default 03:30 and 15:30 IST), one Reel per slot."""
    from ..publish import instagram
    s = load_any(sid)
    if not s.get("approved_for_publish"):
        print(f"NOT PUBLISHED - {sid} is not approved (approved_for_publish=false)"); return 3
    try:
        if not now:
            slot, key = instagram.pick_slot(config().get("3bharth_slots_ist", ["03:30", "15:30"]))
            if instagram.slot_done(SERIES_KEY, key):
                print(f"NOT PUBLISHED - the {slot} IST Reel for {key[:10]} already went out"); return 0
            instagram.wait_for(key)
        res = instagram.publish(sid, s)
        if not now:
            instagram.mark_slot(SERIES_KEY, key)
    except instagram.PublishBlocked as e:
        print(f"NOT PUBLISHED - blocked: {e}"); return 3
    print(json.dumps(res)); return 0


YT_SLOTS = ROOT / "state" / "youtube-3bharth-slots.json"


def bharth_slots():
    """3bharth video slots (config "3bharth_slots_ist"). 3:30 so it never lands with CODE THROUGH TIME at 3:00."""
    return [tuple(int(x) for x in t.split(":")) for t in config().get("3bharth_slots_ist", ["03:30", "15:30"])]


def youtube_slot(now=None, ignore=()):
    """Next 3bharth slot not already taken by another 3bharth video, so there is one per slot."""
    from ..publish import youtube
    import datetime as dt
    taken = (set(json.loads(YT_SLOTS.read_text())) if YT_SLOTS.exists() else set()) - set(ignore)
    slots = bharth_slots()
    slot = youtube.next_slot(now, slots)
    while slot.isoformat() in taken:
        slot = youtube.next_slot(slot + dt.timedelta(minutes=1) - dt.timedelta(minutes=youtube.MIN_LEAD_MIN), slots)
    return slot


def slot_needed(now=None) -> bool:
    """True when the next 3bharth slot has no video yet (lets several late-proof make triggers run safely)."""
    from ..publish import youtube
    taken = set(json.loads(YT_SLOTS.read_text())) if YT_SLOTS.exists() else set()
    return youtube.next_slot(now, bharth_slots()).isoformat() not in taken


def reschedule_youtube(sid: str) -> int:
    """Moves an already-scheduled 3bharth video onto the current slot times (used when the slots change)."""
    from ..publish import youtube
    import datetime as dt
    st = State(sid); y = st.get("youtube")
    if not y.get("video_id"):
        print(f"nothing to move - {sid} is not on YouTube"); return 3
    old = y.get("scheduled_public_at_ist", "")
    if old and dt.datetime.fromisoformat(old) <= dt.datetime.now(dt.timezone.utc):
        print(f"not moved - {sid} already went public at {old}"); return 3
    slot = youtube_slot(ignore=[old])
    if slot.isoformat() == old:
        print(json.dumps(y)); return 0
    try:
        youtube.reschedule(y["video_id"], slot)
    except youtube.PublishBlocked as e:
        print(f"not moved - {e}"); return 3
    extra = {k: v for k, v in y.items() if k not in ("status", "updated")}
    st.set("youtube", y.get("status", "done"), **{**extra, "scheduled_public_at_ist": slot.isoformat(), "rescheduled_from_ist": old})
    taken = [t for t in (json.loads(YT_SLOTS.read_text()) if YT_SLOTS.exists() else []) if t != old]
    YT_SLOTS.write_text(json.dumps(taken + [slot.isoformat()], indent=2))
    print(f"moved {sid} {old} -> {slot.isoformat()}"); return 0


def publish_youtube(sid: str) -> int:
    from ..publish import youtube
    s = load_any(sid)
    if not s.get("approved_for_publish"):
        print(f"NOT UPLOADED - {sid} is not approved"); return 3
    prev = State(sid).get("youtube")
    if prev.get("video_id"):
        print(json.dumps(prev)); return 0
    try:
        slot = youtube_slot()
        res = youtube.publish(sid, s, slot=slot)
    except youtube.PublishBlocked as e:
        print(f"NOT UPLOADED - blocked: {e}"); return 3
    taken = json.loads(YT_SLOTS.read_text()) if YT_SLOTS.exists() else []
    YT_SLOTS.parent.mkdir(exist_ok=True)
    YT_SLOTS.write_text(json.dumps((taken + [res["scheduled_public_at_ist"]])[-120:], indent=2))
    print(json.dumps(res)); return 0


def next_for_youtube() -> str:
    d = ROOT / "shorts"
    for p in sorted(d.iterdir()) if d.exists() else []:
        if not (p / "conversation.json").exists():
            continue
        s = load_any(p.name)
        if s.get("approved_for_publish") and not State(s["id"]).get("youtube").get("video_id"):
            return s["id"]
    return ""


def main(argv=None):
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("generate"); sp.add_parser("next"); sp.add_parser("generate-tamil"); sp.add_parser("next-youtube")
    y = sp.add_parser("youtube"); y.add_argument("id")
    yr = sp.add_parser("youtube-reschedule"); yr.add_argument("id")
    sp.add_parser("slot-needed")
    r = sp.add_parser("render"); r.add_argument("id")
    p = sp.add_parser("publish"); p.add_argument("id"); p.add_argument("--now", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "generate":
        from .generate import generate
        print(generate())
    elif a.cmd == "generate-tamil":
        from .tamil import generate
        print(generate())
    elif a.cmd == "next-youtube":
        print(next_for_youtube())
    elif a.cmd == "slot-needed":
        print("yes" if slot_needed() else "no")
    elif a.cmd == "youtube-reschedule":
        sys.exit(reschedule_youtube(a.id))
    elif a.cmd == "youtube":
        sys.exit(publish_youtube(a.id))
    elif a.cmd == "next":
        print(next_unposted())
    elif a.cmd == "render":
        conv = ROOT / "shorts" / a.id / "conversation.json"
        if conv.exists():
            from . import convo
            convo.render(str(conv), str(conv.parent / "voices"))
            R.qa(a.id, json.loads((R.work_dir(a.id) / "timeline.json").read_text()))
        else:
            R.render(a.id)
        q = json.loads((R.work_dir(a.id) / "quality-report.json").read_text())
        print(json.dumps(q)); sys.exit(0 if q["publishable"] else 4)
    else:
        sys.exit(publish(a.id, a.now))


if __name__ == "__main__":
    main()
