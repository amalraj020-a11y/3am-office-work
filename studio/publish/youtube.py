"""YouTube Shorts publishing through the official YouTube Data API v3 (same OAuth secrets as automated-YT-operations).

Sharp 3:00 AM / 3:00 PM IST: the video is uploaded as PRIVATE with `status.publishAt` set to the exact slot, so YouTube itself
flips it public on the second. A late or delayed GitHub cron therefore cannot make the release late, as long as the job
starts at least ~20 minutes before the slot. Idempotent: a video id in state means 'already uploaded'. If a previous run died
between upload start and saving the id, the episode is parked for a manual check instead of risking a duplicate."""
from __future__ import annotations
import datetime as dt, json, os
import requests
from ..core import State, IST, log, now_ist, work_dir

SLOTS_IST = [(3, 0), (15, 0)]
MIN_LEAD_MIN = 20


class PublishBlocked(Exception):
    pass


def next_slot(now: dt.datetime | None = None, slots=None) -> dt.datetime:
    now = now or now_ist()
    for day in (0, 1):
        for h, m in (slots or SLOTS_IST):
            t = (now + dt.timedelta(days=day)).replace(hour=h, minute=m, second=0, microsecond=0)
            if t - now >= dt.timedelta(minutes=MIN_LEAD_MIN):
                return t
    raise AssertionError("unreachable")


def access_token(session=requests) -> str:
    miss = [n for n in ("YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN") if not os.environ.get(n)]
    if miss:
        raise PublishBlocked(f"Missing GitHub secrets: {', '.join(miss)}")
    r = session.post("https://oauth2.googleapis.com/token", data={"client_id": os.environ["YOUTUBE_CLIENT_ID"], "client_secret": os.environ["YOUTUBE_CLIENT_SECRET"],
                     "refresh_token": os.environ["YOUTUBE_REFRESH_TOKEN"], "grant_type": "refresh_token"}, timeout=30)
    if r.status_code >= 400:
        raise RuntimeError(f"YouTube OAuth refresh failed {r.status_code}: {r.text[:200]}")
    return r.json()["access_token"]


def metadata(ep: dict, slot: dt.datetime) -> dict:
    title = f"{ep['title']} | {ep['series']} #Shorts"[:100]
    desc = f"{ep['caption']}\n\n{' '.join(ep['hashtags'])} #Shorts\n\nAnimated with original characters. Voices and visuals are AI/computer generated."
    return {"snippet": {"title": title, "description": desc, "tags": [h.lstrip('#') for h in ep["hashtags"]] + ["Shorts"], "categoryId": "27"},
            "status": {"privacyStatus": "private", "publishAt": slot.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                       "selfDeclaredMadeForKids": False, "containsSyntheticMedia": True}}


def publish(ep_id: str, ep: dict, session=requests, now: dt.datetime | None = None, slot: dt.datetime | None = None) -> dict:
    wd, st = work_dir(ep_id), State(ep_id)
    prev = st.get("youtube")
    if prev.get("video_id"):
        return prev
    if prev.get("status") == "uploading":
        raise PublishBlocked("A previous upload may have completed without saving its id. Check YouTube Studio for this title, then set state youtube.video_id by hand. Not retrying to avoid a duplicate.")
    qa = wd / "quality-report.json"
    if not qa.exists() or not json.loads(qa.read_text()).get("publishable"):
        raise PublishBlocked("QA gates not passed: " + (str(json.loads(qa.read_text()).get("failed")) if qa.exists() else "no quality-report.json"))
    slot = slot or next_slot(now)
    tok = access_token(session)
    video = wd / "final.mp4"
    st.set("youtube", "uploading", slot=slot.isoformat())      # latch BEFORE the irreversible upload
    init = session.post("https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status&notifySubscribers=true",
                        headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json; charset=UTF-8", "X-Upload-Content-Type": "video/mp4",
                                 "X-Upload-Content-Length": str(video.stat().st_size)}, data=json.dumps(metadata(ep, slot)), timeout=60)
    if init.status_code >= 400:
        st.set("youtube", "failed", error=init.text[:300])
        raise RuntimeError(f"YouTube init failed {init.status_code}: {init.text[:300]}")
    up = session.put(init.headers["Location"], headers={"Content-Type": "video/mp4"}, data=video.read_bytes(), timeout=1800)
    if up.status_code >= 400:
        st.set("youtube", "failed", error=up.text[:300])
        raise RuntimeError(f"YouTube upload failed {up.status_code}: {up.text[:300]}")
    vid = up.json()["id"]
    res = {"status": "done", "video_id": vid, "url": f"https://youtube.com/shorts/{vid}", "scheduled_public_at_ist": slot.isoformat(), "uploaded_at": now_ist().isoformat(timespec="seconds")}
    st.set("youtube", **res)
    log(ep_id, "youtube", f"uploaded {vid}, goes public at {slot.isoformat()}")
    return res


def reschedule(video_id: str, slot: dt.datetime, session=requests) -> dict:
    """Moves a still-private scheduled video to a new publishAt, keeping every other status field."""
    tok = access_token(session)
    h = {"Authorization": f"Bearer {tok}"}
    r = session.get("https://www.googleapis.com/youtube/v3/videos", params={"id": video_id, "part": "status"}, headers=h, timeout=60)
    if r.status_code >= 400 or not r.json().get("items"):
        raise RuntimeError(f"YouTube lookup failed {r.status_code}: {r.text[:300]}")
    st = r.json()["items"][0]["status"]
    if st.get("privacyStatus") != "private":
        raise PublishBlocked(f"{video_id} is already {st.get('privacyStatus')}; not moving it")
    keep = {k: st[k] for k in ("privacyStatus", "embeddable", "license", "publicStatsViewable", "selfDeclaredMadeForKids", "containsSyntheticMedia") if k in st}
    keep["publishAt"] = slot.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    u = session.put("https://www.googleapis.com/youtube/v3/videos?part=status", json={"id": video_id, "status": keep}, headers=h, timeout=60)
    if u.status_code >= 400:
        raise RuntimeError(f"YouTube reschedule failed {u.status_code}: {u.text[:300]}")
    return u.json()["status"]
