"""Official Instagram Graph API Reels publishing (Content Publishing API, resumable upload).
No browser automation, no unofficial endpoints. Idempotent: a media_id in state means 'already published' and
the function returns it instead of posting again; an interrupted publish is reconciled against recent media."""
from __future__ import annotations
import os, time
from pathlib import Path
import requests
from ..core import State, log, now_ist, work_dir, IST, config
import datetime as dt

GRAPH = os.environ.get("IG_GRAPH_BASE", "")


def graph_base() -> str:
    """Instagram Login tokens (start with "IG") use graph.instagram.com; Facebook Login tokens use graph.facebook.com."""
    if GRAPH:
        return GRAPH
    tok = os.environ.get("IG_ACCESS_TOKEN", "")
    return "https://graph.instagram.com/v21.0" if tok.startswith("IG") else "https://graph.facebook.com/v21.0"


class PublishBlocked(Exception):
    """A precondition is missing (credentials, QA). Never reported as published."""


def _check_env():
    miss = [n for n in ("IG_USER_ID", "IG_ACCESS_TOKEN") if not os.environ.get(n)]
    if miss:
        raise PublishBlocked(f"Missing GitHub secrets: {', '.join(miss)} (Instagram Professional account + Meta app with instagram_content_publish)")


def wait_until_ist(hhmm: str, max_wait_min: int = 120, max_late_min: int = 360):
    """Wait for today's slot, or accept a late start.

    GitHub delays scheduled runs by hours, and a run that lands after midnight IST used to look at *today's*
    slot (15+ hours away) and give up. Now the slot is the nearest one: if we are within `max_late_min` after
    the latest slot (yesterday's included) we publish now; if the next slot is within `max_wait_min` we wait."""
    h, m = map(int, hhmm.split(":"))
    now = now_ist()
    today = now.replace(hour=h, minute=m, second=0, microsecond=0)
    last = today if today <= now else today - dt.timedelta(days=1)
    nxt = today if today > now else today + dt.timedelta(days=1)
    late = (now - last).total_seconds() / 60
    if late <= max_late_min:
        return
    secs = (nxt - now).total_seconds()
    if secs > max_wait_min * 60:
        raise PublishBlocked(f"Slot {hhmm} IST is {secs/60:.0f} min away (> {max_wait_min} min wait cap) and the last one passed {late:.0f} min ago")
    log("-", "publish", f"waiting {secs:.0f}s until {hhmm} IST")
    time.sleep(secs)


def pick_slot(slots: list[str], max_wait_min: int = 120, max_late_min: int = 360) -> tuple[str, str]:
    """For a series that posts several times a day: the slot this run belongs to, and its latch key
    (e.g. "2026-12-23T03:00"). Raises PublishBlocked when no slot is within reach."""
    now = now_ist()
    best = None
    for hhmm in slots:
        h, m = map(int, hhmm.split(":"))
        today = now.replace(hour=h, minute=m, second=0, microsecond=0)
        for cand in (today - dt.timedelta(days=1), today, today + dt.timedelta(days=1)):
            diff = (now - cand).total_seconds() / 60   # >0 late, <0 early
            if -max_wait_min <= diff <= max_late_min and (best is None or abs(diff) < abs(best[1])):
                best = (cand, diff)
    if best is None:
        raise PublishBlocked(f"No slot of {slots} IST within reach right now")
    cand, _ = best
    return cand.strftime("%H:%M"), cand.strftime("%Y-%m-%dT%H:%M")


def wait_for(slot_key: str):
    target = dt.datetime.strptime(slot_key, "%Y-%m-%dT%H:%M").replace(tzinfo=IST)
    secs = (target - now_ist()).total_seconds()
    if secs > 0:
        log("-", "publish", f"waiting {secs:.0f}s until {slot_key} IST")
        time.sleep(secs)


DAILY = Path(__file__).resolve().parents[2] / "state" / "instagram-daily.json"


def slot_done(series: str, key: str) -> bool:
    import json
    d = json.loads(DAILY.read_text()) if DAILY.exists() else {}
    return key in d.get(f"{series}:slots", [])


def mark_slot(series: str, key: str):
    import json
    d = json.loads(DAILY.read_text()) if DAILY.exists() else {}
    d[f"{series}:slots"] = (d.get(f"{series}:slots", []) + [key])[-60:]
    DAILY.parent.mkdir(exist_ok=True)
    DAILY.write_text(json.dumps(d, indent=2))


def posted_today(series: str) -> bool:
    """One Reel per series per IST day, even when several delayed scheduled runs arrive."""
    import json
    d = json.loads(DAILY.read_text()) if DAILY.exists() else {}
    return d.get(series) == now_ist().date().isoformat()


def mark_posted_today(series: str):
    import json
    d = json.loads(DAILY.read_text()) if DAILY.exists() else {}
    d[series] = now_ist().date().isoformat()
    DAILY.parent.mkdir(exist_ok=True)
    DAILY.write_text(json.dumps(d, indent=2))


def _api(method, path, token, session=requests, **kw):
    params = kw.pop("params", {})
    params["access_token"] = token
    r = session.request(method, f"{graph_base()}/{path}", params=params, timeout=60, **kw)
    if r.status_code >= 400:
        raise RuntimeError(f"Graph API {r.status_code}: {r.text[:500]}")
    return r.json()


def build_caption(ep: dict) -> str:
    return f"{ep['caption']}\n\n{' '.join(ep['hashtags'])}\n\n[{ep['id']}]"


def publish(ep_id: str, ep: dict, session=requests, poll_every=10, poll_max=60) -> dict:
    wd = work_dir(ep_id)
    st = State(ep_id)
    prev = st.get("publish")
    if prev.get("media_id"):
        log(ep_id, "publish", "already published; returning existing result", media_id=prev["media_id"])
        return prev
    _check_env()
    qa = (wd / "quality-report.json")
    import json
    if not qa.exists() or not json.loads(qa.read_text()).get("publishable"):
        raise PublishBlocked("QA gates not passed: " + (str(json.loads(qa.read_text()).get("failed")) if qa.exists() else "no quality-report.json"))
    uid, tok = os.environ["IG_USER_ID"], os.environ["IG_ACCESS_TOKEN"]
    video = wd / "final.mp4"
    caption = build_caption(ep)
    # reconcile ALWAYS: a previous run may have published and died before its state was committed
    if True:
        recent = _api("GET", f"{uid}/media", tok, session, params={"fields": "id,caption,permalink,timestamp", "limit": 10}).get("data", [])
        for m in recent:
            if f"[{ep_id}]" in (m.get("caption") or ""):
                res = {"status": "done", "media_id": m["id"], "permalink": m.get("permalink"), "reconciled": True}
                st.set("publish", **res)
                return res
    cid = prev.get("container_id")
    if not cid:
        c = _api("POST", f"{uid}/media", tok, session, params={"media_type": "REELS", "upload_type": "resumable", "caption": caption, "share_to_feed": "true"})
        cid = c["id"]
        size = video.stat().st_size
        r = session.post(c["uri"], headers={"Authorization": f"OAuth {tok}", "offset": "0", "file_size": str(size)}, data=video.read_bytes(), timeout=600)
        if r.status_code >= 400:
            raise RuntimeError(f"Upload failed {r.status_code}: {r.text[:300]}")
        st.set("publish", status="uploaded", container_id=cid)
    for _ in range(poll_max):
        s = _api("GET", cid, tok, session, params={"fields": "status_code,status"})
        if s.get("status_code") == "FINISHED":
            break
        if s.get("status_code") in ("ERROR", "EXPIRED"):
            st.set("publish", status="failed", container_id=None, error=str(s))
            raise RuntimeError(f"Instagram processing failed: {s}")
        time.sleep(poll_every)
    else:
        raise RuntimeError("Instagram processing timed out (container kept for resume)")
    st.set("publish", status="publishing", container_id=cid)   # latch BEFORE the irreversible call
    m = _api("POST", f"{uid}/media_publish", tok, session, params={"creation_id": cid})
    info = _api("GET", m["id"], tok, session, params={"fields": "permalink"})
    res = {"status": "done", "media_id": m["id"], "permalink": info.get("permalink"), "published_at": now_ist().isoformat(timespec="seconds")}
    st.set("publish", container_id=cid, **res)
    return res
