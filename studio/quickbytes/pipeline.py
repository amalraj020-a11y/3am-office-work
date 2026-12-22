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


def publish(sid: str, now: bool = False) -> int:
    from ..publish import instagram
    s = load_any(sid)
    if not s.get("approved_for_publish"):
        print(f"NOT PUBLISHED - {sid} is not approved (approved_for_publish=false)"); return 3
    if not now and instagram.posted_today("quickbytes"):
        print("NOT PUBLISHED - a QUICK BYTES Reel already went out today"); return 0
    try:
        if not now:
            instagram.wait_until_ist(config().get("quickbytes_publish_time_ist", "19:00"))
        res = instagram.publish(sid, s)
        instagram.mark_posted_today("quickbytes")
    except instagram.PublishBlocked as e:
        print(f"NOT PUBLISHED - blocked: {e}"); return 3
    print(json.dumps(res)); return 0


def main(argv=None):
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("generate"); sp.add_parser("next"); sp.add_parser("generate-tamil")
    r = sp.add_parser("render"); r.add_argument("id")
    p = sp.add_parser("publish"); p.add_argument("id"); p.add_argument("--now", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "generate":
        from .generate import generate
        print(generate())
    elif a.cmd == "generate-tamil":
        from .tamil import generate
        print(generate())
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
