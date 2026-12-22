"""Orchestrator CLI.
  python -m studio.pipeline prepare  EP                      research + voice + subtitles + audio + shard plan
  python -m studio.pipeline render   EP SCENE START END      render one shard (Blender)
  python -m studio.pipeline finish   EP [--quality Q]        assemble + qa (+ transcript gate when available)
  python -m studio.pipeline publish  EP [--now]              wait for 15:00 IST, post Reel, update tracker
  python -m studio.pipeline run      EP --quality preview    everything locally (no publish)"""
from __future__ import annotations
import argparse, json, os, subprocess, sys
from pathlib import Path
from . import core
from .core import State, load_episode, work_dir, config, log, retry
from .tracking import sheet


def _track(ep_id, ep, **kw):
    base = dict(Date=core.now_ist().date().isoformat(), **{"Scheduled publish (IST)": f"{core.now_ist().date()} {config()['publish_time_ist']}",
                "Video category": ep["category"], "Topic": ep["title"], "GitHub project": ep.get("github_project", "n/a (educational story)")})
    base.update(kw)
    sheet.record(ep_id, **base)


def stage(ep_id, name, fn, *, st: State, force=False):
    if st.done(name) and not force:
        log(ep_id, name, "already done - skipped")
        return st.get(name)
    st.set(name, "running")
    try:
        res = retry(fn, attempts=config()["retries"]["max_attempts"], backoff=config()["retries"]["backoff_seconds"], ep_id=ep_id, stage=name)
        st.set(name, "done")
        return res
    except Exception as e:  # noqa: BLE001
        st.set(name, "failed", error=str(e)[:800])
        raise


def prepare(ep_id: str, shard_frames: int = 12, quality: str = "production"):
    from .voice import build_timeline
    from .compose import subtitles
    from .audio import mix
    from .research import music
    ep, st = load_episode(ep_id), State(ep_id)
    _track(ep_id, ep, **{"Video generation status": "preparing", "Rendering status": "pending", "Publishing status": "not published"})
    stage(ep_id, "research", lambda: music.report(ep_id), st=st)
    tl = stage(ep_id, "voice", lambda: build_timeline.build(ep_id), st=st) and json.loads((work_dir(ep_id) / "timeline.json").read_text())
    stage(ep_id, "subtitles", lambda: subtitles.build(ep_id), st=st)
    lic = stage(ep_id, "audio", lambda: mix.build(ep_id), st=st)
    lic = json.loads((work_dir(ep_id) / "audio-licence-log.json").read_text())
    fps = config()["render"][quality]["anim_fps"]
    matrix = []
    for sc in tl["scenes"]:
        n = int(round(sc["duration"] * fps))
        for a in range(0, n, shard_frames):
            matrix.append({"scene": sc["id"], "start": a, "end": min(n, a + shard_frames)})
    (work_dir(ep_id) / "shards.json").write_text(json.dumps({"include": matrix}))
    (work_dir(ep_id) / "RENDER_QUALITY").write_text(quality)
    _track(ep_id, ep, **{"Song / audio source": "Original procedural music + SFX (synth.py)", "Audio licensing status": "CLEARED (original, 0 third-party items)",
                         "Video generation status": f"script+voice+audio ready ({len(matrix)} render shards)"})
    sheet_res = sheet.sync()
    log(ep_id, "prepare", f"{len(matrix)} shards; sheet={sheet_res['status']}")
    return matrix


def render(ep_id, scene, start, end, quality="production"):
    wd = work_dir(ep_id)
    cmd = [sys.executable, "-m", "studio.anim.render_scene", "--timeline", str(wd / "timeline.json"), "--scene", scene, "--quality", quality,
           "--out", str(wd / "frames"), "--start", str(start), "--end", str(end)]
    log(ep_id, "render", f"{scene} frames {start}-{end} ({quality})")
    subprocess.run(cmd, check=True, cwd=core.ROOT)


def finish(ep_id, quality="production"):
    from .compose import assemble
    from .qa import validate
    ep, st = load_episode(ep_id), State(ep_id)
    _track(ep_id, ep, **{"Rendering status": "assembling"})
    try:
        stage(ep_id, "assemble", lambda: assemble.build(ep_id, quality), st=st, force=True)
    except Exception as e:  # noqa: BLE001
        _track(ep_id, ep, **{"Rendering status": "FAILED", "Error details": str(e)[:300]})
        sheet.sync()
        raise
    res = validate.check(ep_id)
    if os.environ.get("QA_WHISPER") == "1":
        from .qa import transcript
        try:
            t = transcript.check(ep_id)
        except Exception as e:  # never throw away a finished 4K render because the checker broke; block publishing instead
            log(ep_id, "transcript", f"checker crashed: {type(e).__name__}: {e}", level="error")
            t = {"ok": False}
        res["gates"]["transcript_matches_script"] = t["ok"]
        res["publishable"] = all(res["gates"].values())
        res["failed"] = [k for k, v in res["gates"].items() if not v]
        (work_dir(ep_id) / "quality-report.json").write_text(json.dumps(res, indent=2))
    st.set("qa", "done" if res["publishable"] else "failed", failed=res["failed"])
    _track(ep_id, ep, **{"Rendering status": "rendered", "Video generation status": "complete",
                         "Error details": "" if res["publishable"] else "QA blocked: " + ", ".join(res["failed"])})
    sheet.sync()
    return res


def publish(ep_id, now=False):
    from .publish import instagram
    ep, st = load_episode(ep_id), State(ep_id)
    if not now and instagram.posted_today("cinematic"):
        log(ep_id, "publish", "a CODE THROUGH TIME Reel already went out today; leaving this one for tomorrow")
        return 0
    try:
        if not now:
            instagram.wait_until_ist(config()["publish_time_ist"])
        res = instagram.publish(ep_id, ep)
        instagram.mark_posted_today("cinematic")
        _track(ep_id, ep, **{"Publishing status": "PUBLISHED", "Instagram URL": res.get("permalink") or "", "Error details": ""})
        out = 0
    except instagram.PublishBlocked as e:
        st.set("publish_attempt", "blocked", reason=str(e))
        _track(ep_id, ep, **{"Publishing status": "NOT PUBLISHED - blocked", "Error details": str(e)[:300]})
        log(ep_id, "publish", f"BLOCKED: {e}", level="error")
        out = 3
    except Exception as e:  # noqa: BLE001
        _track(ep_id, ep, **{"Publishing status": "NOT PUBLISHED - failed (will retry)", "Error details": str(e)[:300]})
        log(ep_id, "publish", f"FAILED: {e}", level="error")
        out = 1
    print(json.dumps(sheet.sync()))
    return out


def publish_youtube(ep_id):
    from .publish import youtube
    ep, st = load_episode(ep_id), State(ep_id)
    try:
        r = youtube.publish(ep_id, ep)
        _track(ep_id, ep, **{"YouTube status": f"SCHEDULED public at {r['scheduled_public_at_ist']} (uploaded private)", "YouTube URL": r["url"], "Error details": ""})
        out = 0
    except youtube.PublishBlocked as e:
        _track(ep_id, ep, **{"YouTube status": "NOT PUBLISHED - blocked", "Error details": str(e)[:300]})
        log(ep_id, "youtube", f"BLOCKED: {e}", level="error")
        out = 3
    except Exception as e:  # noqa: BLE001
        _track(ep_id, ep, **{"YouTube status": "NOT PUBLISHED - failed", "Error details": str(e)[:300]})
        log(ep_id, "youtube", f"FAILED: {e}", level="error")
        out = 1
    print(json.dumps(sheet.sync()))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("prepare"); p.add_argument("ep"); p.add_argument("--quality", default="production")
    p = sp.add_parser("render"); p.add_argument("ep"); p.add_argument("scene"); p.add_argument("start", type=int); p.add_argument("end", type=int); p.add_argument("--quality", default="production")
    p = sp.add_parser("finish"); p.add_argument("ep"); p.add_argument("--quality", default="production")
    p = sp.add_parser("publish"); p.add_argument("ep"); p.add_argument("--now", action="store_true")
    p = sp.add_parser("publish-youtube"); p.add_argument("ep")
    p = sp.add_parser("run"); p.add_argument("ep"); p.add_argument("--quality", default="preview")
    a = ap.parse_args(argv)
    if a.cmd == "prepare":
        prepare(a.ep, quality=a.quality)
    elif a.cmd == "render":
        render(a.ep, a.scene, a.start, a.end, a.quality)
    elif a.cmd == "finish":
        r = finish(a.ep, a.quality); print(json.dumps(r["gates"], indent=1))
    elif a.cmd == "publish":
        sys.exit(publish(a.ep, a.now))
    elif a.cmd == "publish-youtube":
        sys.exit(publish_youtube(a.ep))
    elif a.cmd == "run":
        m = prepare(a.ep, quality=a.quality)
        for s in m:
            render(a.ep, s["scene"], s["start"], s["end"], a.quality)
        r = finish(a.ep, a.quality); print(json.dumps(r, indent=1))


if __name__ == "__main__":
    main()
