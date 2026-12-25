import json, os, sys, shutil, tempfile
from pathlib import Path
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["STUDIO_REAL_BACKOFF"] = "0"


@pytest.fixture()
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_WORK", str(tmp_path / "out"))
    from studio import core
    monkeypatch.setattr(core, "ROOT", tmp_path / "root")
    (tmp_path / "root").mkdir()
    real = Path(__file__).resolve().parents[1]
    for d in ("episodes", "config"):
        (tmp_path / "root" / d).symlink_to(real / d)
    import studio.tracking.sheet as sh, studio.publish.instagram as ig
    monkeypatch.setattr(sh, "ROOT", tmp_path / "root"); monkeypatch.setattr(sh, "QUEUE", tmp_path / "root/state/q.jsonl"); monkeypatch.setattr(sh, "CSV", tmp_path / "root/state/log.csv")
    return tmp_path


def test_episode_has_all_required_content():
    ep = json.loads((Path(__file__).resolve().parents[1] / "episodes/ep01-full-stack-history/episode.json").read_text())
    assert len(ep["scenes"]) == 8
    text = " ".join(l["text"] for s in ep["scenes"] for l in s["lines"])
    for must in ["How was Full Stack Development actually born?", "That's a long story! Do you want to see how it all started?", "Of course!", "Then come with me!"]:
        assert must in text
    assert len([l for l in ep["scenes"][5]["lines"]]) == 10          # ten history concepts
    assert ep["series"] == "CODE THROUGH TIME" and ep["tagline"] == "Every Technology Has a Story."
    assert "BC" not in text.split()                                 # no false BC-era claim


def test_timeline_and_subtitles(env):
    from studio.voice import build_timeline
    from studio.compose import subtitles
    tl = build_timeline.build("ep01-full-stack-history")
    assert len(tl["scenes"]) == 8 and tl["total_seconds"] > 40
    for sc in tl["scenes"]:
        for ln in sc["lines"]:
            assert 0 <= ln["start"] < ln["end"] <= sc["duration"], (sc["id"], ln["id"])
    ass = Path(subtitles.build("ep01-full-stack-history")).read_text()
    assert "CODE\\NTHROUGH TIME" in ass and "Every Technology Has a Story." in ass and "From frontend to backend" in ass


def test_state_latch_and_retry(env):
    from studio.core import State, retry
    st = State("x"); st.set("publish", "done", media_id="1")
    assert State("x").get("publish")["media_id"] == "1"
    calls = []
    def flaky():
        calls.append(1)
        if len(calls) < 3: raise RuntimeError("boom")
        return "ok"
    assert retry(flaky, 3, (0,)) == "ok" and len(calls) == 3


class FakeSession:
    def __init__(self, existing=None):
        self.log, self.existing = [], existing or []
    def request(self, method, url, params=None, **kw):
        self.log.append((method, url.split("/v21.0/")[-1], dict(params or {})))
        class R:
            status_code = 200; text = ""
            def __init__(s, j): s.j = j
            def json(s): return s.j
        path = url.split("/v21.0/")[-1]
        if method == "POST" and path.endswith("/media"): return R({"id": "C1", "uri": "https://rupload.example/C1"})
        if method == "GET" and path == "C1": return R({"status_code": "FINISHED"})
        if method == "POST" and path.endswith("media_publish"): return R({"id": "M1"})
        if method == "GET" and path == "M1": return R({"permalink": "https://instagram.com/reel/abc"})
        if method == "GET" and path.endswith("/media"): return R({"data": self.existing})
        raise AssertionError(path)
    def post(self, url, **kw):
        self.log.append(("UPLOAD", url, {})); 
        class R: status_code = 200; text = ""
        return R()


def _ready(env, publishable=True):
    from studio.core import work_dir
    wd = work_dir("e1"); (wd / "final.mp4").write_bytes(b"x" * 100)
    (wd / "quality-report.json").write_text(json.dumps({"publishable": publishable, "failed": [] if publishable else ["real_voice_not_placeholder"]}))


EP = {"id": "e1", "caption": "c", "hashtags": ["#a"]}


def test_publish_blocked_without_credentials(env, monkeypatch):
    from studio.publish import instagram as ig
    monkeypatch.delenv("IG_USER_ID", raising=False); monkeypatch.delenv("IG_ACCESS_TOKEN", raising=False)
    _ready(env)
    with pytest.raises(ig.PublishBlocked, match="IG_USER_ID"):
        ig.publish("e1", EP, session=FakeSession())


def test_publish_blocked_when_qa_fails(env, monkeypatch):
    from studio.publish import instagram as ig
    monkeypatch.setenv("IG_USER_ID", "1"); monkeypatch.setenv("IG_ACCESS_TOKEN", "t")
    _ready(env, publishable=False)
    s = FakeSession()
    with pytest.raises(ig.PublishBlocked, match="QA"):
        ig.publish("e1", EP, session=s)
    assert not [l for l in s.log if l[0] == "UPLOAD"]


def test_publish_once_only(env, monkeypatch):
    from studio.publish import instagram as ig
    monkeypatch.setenv("IG_USER_ID", "1"); monkeypatch.setenv("IG_ACCESS_TOKEN", "t")
    _ready(env)
    s = FakeSession()
    r1 = ig.publish("e1", EP, session=s, poll_every=0)
    r2 = ig.publish("e1", EP, session=s, poll_every=0)
    assert r1["media_id"] == "M1" and r2["media_id"] == "M1"
    assert sum(1 for l in s.log if l[1].endswith("media_publish")) == 1


def test_publish_reconciles_instead_of_duplicating(env, monkeypatch):
    from studio.publish import instagram as ig
    monkeypatch.setenv("IG_USER_ID", "1"); monkeypatch.setenv("IG_ACCESS_TOKEN", "t")
    _ready(env)
    s = FakeSession(existing=[{"id": "OLD", "caption": "x [e1]", "permalink": "https://instagram.com/reel/old"}])
    r = ig.publish("e1", EP, session=s, poll_every=0)
    assert r["media_id"] == "OLD" and not [l for l in s.log if l[1].endswith("media_publish")]


def test_slot_logic(monkeypatch):
    from studio.publish import instagram as ig
    import datetime as dt
    from studio import core
    sleeps = []
    monkeypatch.setattr(ig.time, "sleep", lambda s: sleeps.append(s))
    def at(d, h, m):
        monkeypatch.setattr(ig, "now_ist", lambda: dt.datetime(2026, 12, d, h, m, tzinfo=core.IST))
    at(18, 17, 30); ig.wait_until_ist("15:00")            # 2.5 h late (GitHub delay) -> publish now
    at(18, 20, 0); ig.wait_until_ist("15:00")             # 5 h late -> still inside the 6 h window
    assert sleeps == []
    at(19, 4, 0)
    with pytest.raises(ig.PublishBlocked, match="away"):
        ig.wait_until_ist("15:00")                         # 13 h late and 11 h early -> refuse
    at(19, 14, 0); ig.wait_until_ist("15:00")             # 60 min early -> waits
    assert sleeps == [3600]


def test_daily_latch(tmp_path, monkeypatch):
    from studio.publish import instagram as ig
    monkeypatch.setattr(ig, "DAILY", tmp_path / "d.json")
    assert not ig.posted_today("quickbytes")
    ig.mark_posted_today("quickbytes")
    assert ig.posted_today("quickbytes") and not ig.posted_today("cinematic")


def test_quickbytes_validate_and_sample():
    from studio.quickbytes import generate as g
    s = json.loads((Path(__file__).resolve().parents[1] / "shorts/qb001-vscode-shortcuts/short.json").read_text())
    assert g.validate(s) == []
    bad = dict(s, beats=s["beats"][:2])
    assert "need exactly 3 beats" in g.validate(bad)


def test_quickbytes_generator_fake_llm(env, monkeypatch):
    from studio.quickbytes import generate as g
    from studio import core
    sample = json.loads((Path(__file__).resolve().parents[1] / "shorts/qb001-vscode-shortcuts/short.json").read_text())
    monkeypatch.setattr(g, "ROOT", core.ROOT)
    monkeypatch.setattr(g, "QUEUE", Path(__file__).resolve().parents[1] / "config/quickbytes_topics.json")
    (core.ROOT / "shorts").mkdir()
    answers = [{k: sample[k] for k in ("title", "hook", "beats", "cta", "caption", "hashtags", "claims")}, {"verdict": "fail", "issues": ["x"]}]
    monkeypatch.setattr(g, "chat", lambda *a, **k: answers.pop(0))
    sid = g.generate()
    out = json.loads((core.ROOT / "shorts" / sid / "short.json").read_text())
    assert sid == "qb001-vscode-shortcuts" and out["approved_for_publish"] is False and out["review_notes"]["issues"] == ["x"]


def test_tracker_never_marks_published_by_itself(env):
    from studio.tracking import sheet
    sheet.record("e1", **{"Publishing status": "NOT PUBLISHED - blocked", "Error details": "missing secrets"})
    rows = sheet._load_rows()
    assert rows["e1"]["Publishing status"].startswith("NOT PUBLISHED") and rows["e1"]["Instagram URL"] == ""
    assert sheet.sync()["status"] == "skipped"


def test_music_snap():
    from studio.audio import synth
    assert abs(synth.snap(1.0, 120) - 1.0) < 1e-9 and abs(synth.snap(0.74, 120) - 0.5) < 1e-9
    assert len(synth.music("alarm_bed", 2.0)) == 2 * synth.SR


def test_youtube_slots_and_metadata():
    import datetime as dt
    from studio import core
    from studio.publish import youtube as yt
    I = core.IST
    assert yt.next_slot(dt.datetime(2026, 12, 18, 1, 0, tzinfo=I)).hour == 3
    assert yt.next_slot(dt.datetime(2026, 12, 18, 2, 50, tzinfo=I)).hour == 15      # <20 min lead -> next slot
    assert yt.next_slot(dt.datetime(2026, 12, 18, 16, 0, tzinfo=I)) == dt.datetime(2026, 12, 19, 3, 0, tzinfo=I)
    m = yt.metadata({"title": "T", "series": "S", "caption": "c", "hashtags": ["#a"]}, dt.datetime(2026, 12, 18, 15, 0, tzinfo=I))
    assert m["status"]["publishAt"] == "2026-12-18T09:30:00Z" and m["status"]["privacyStatus"] == "private" and "#Shorts" in m["snippet"]["title"]


def test_youtube_publish_once_and_blocks(env, monkeypatch):
    from studio.publish import youtube as yt
    _ready(env)
    for n in ("YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN"):
        monkeypatch.delenv(n, raising=False)
    with pytest.raises(yt.PublishBlocked, match="YOUTUBE_CLIENT_ID"):
        yt.publish("e1", {**EP, "title": "T", "series": "S"}, session=None)
    for n in ("YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN"):
        monkeypatch.setenv(n, "x")
    calls = []
    class R:
        def __init__(s, code=200, j=None, h=None): s.status_code, s._j, s.headers, s.text = code, j or {}, h or {}, ""
        def json(s): return s._j
    class S:
        def post(s, url, **kw):
            calls.append(url)
            return R(j={"access_token": "t"}) if "oauth2" in url else R(h={"Location": "https://up/1"})
        def put(s, url, **kw): calls.append(url); return R(j={"id": "VID1"})
    ep = {**EP, "title": "T", "series": "S"}
    r1 = yt.publish("e1", ep, session=S()); r2 = yt.publish("e1", ep, session=S())
    assert r1["video_id"] == "VID1" == r2["video_id"] and sum(1 for c in calls if c == "https://up/1") == 1


def test_generator_with_fake_llm(env, monkeypatch):
    from studio.script import generate as g
    import shutil
    (env / "root" / "episodes").unlink()   # never write into the real repo
    shutil.copytree(Path(__file__).resolve().parents[1] / "episodes", env / "root" / "episodes")
    monkeypatch.setattr(g, "ROOT", env / "root")
    n_before = len(list((env / "root" / "episodes").iterdir()))
    good = {"question": "Where did the Internet come from?", "closing_line": "Every click travels a long road.", "caption": "Where did it start? Tell us!", "hashtags": ["#a", "#b", "#c", "#d"],
            "beats": [{"text": f"Beat number {i} happened in the year {1960+i} somewhere.", "label": f"{1960+i} - Thing"} for i in range(10)],
            "stack": [{"text": f"Step {i} does a thing", "label": "Node"} for i in range(6)], "claims": ["x"]}
    calls = []
    class R:
        status_code = 200
        def __init__(s, o): s.o = o
        def json(s): return {"choices": [{"message": {"content": json.dumps(s.o)}}]}
    class S:
        def post(s, url, **kw):
            calls.append(kw["json"]["model"]); return R(good if len(calls) == 1 else {"verdict": "pass", "issues": []})
    monkeypatch.setenv("GROQ_API_KEY", "k")
    ep_id = g.generate(session=S())
    ep = json.loads((env / "root" / "episodes" / ep_id / "episode.json").read_text())
    assert ep_id.startswith(f"ep{n_before + 1:02d}-") and ep["approved_for_publish"] is True and len(ep["scenes"]) == 6
    assert len(ep["scenes"][3]["lines"]) == 10 and ep["scenes"][4]["generic"]
    # a failed fact-check must NOT auto-approve
    calls.clear()
    class S2(S):
        def post(s, url, **kw):
            calls.append(1); return R(good if len(calls) == 1 else {"verdict": "fail", "issues": ["date wrong"]})
    ep2 = g.generate(session=S2())
    assert json.loads((env / "root" / "episodes" / ep2 / "episode.json").read_text())["approved_for_publish"] is False


def test_validate_rejects_bad_script():
    from studio.script import generate as g
    assert g.validate({"beats": [], "stack": []})


def test_generator_revises_after_failed_factcheck(env, monkeypatch):
    import shutil
    from studio.script import generate as g
    (env / "root" / "episodes").unlink()
    shutil.copytree(Path(__file__).resolve().parents[1] / "episodes", env / "root" / "episodes")
    monkeypatch.setattr(g, "ROOT", env / "root")
    base = {"question": "Q?", "closing_line": "Bye now friends.", "caption": "Cap?", "hashtags": ["#a", "#b", "#c", "#d"],
            "beats": [{"text": f"Beat number {i} happened in the year {1960+i} somewhere.", "label": f"{1960+i} - Thing"} for i in range(10)],
            "stack": [{"text": f"Step {i} does a thing", "label": "Node"} for i in range(6)], "claims": []}
    fixed = {k: base[k] for k in ("beats", "stack", "claims")}  # revision omits caption/hashtags on purpose
    seq = iter([base, {"verdict": "fail", "issues": ["x wrong"]}, fixed, {"verdict": "pass", "issues": []}])
    class R:
        status_code = 200
        def __init__(s, o): s.o = o
        def json(s): return {"choices": [{"message": {"content": json.dumps(s.o)}}]}
    class S:
        def post(s, url, **kw): return R(next(seq))
    monkeypatch.setenv("GROQ_API_KEY", "k")
    ep_id = g.generate(session=S())
    ep = json.loads((env / "root" / "episodes" / ep_id / "episode.json").read_text())
    assert ep["approved_for_publish"] is True and ep["caption"] == "Cap?"


FAKE_TAMIL = {
    "title": "3 Git commands to undo mistakes",
    "lines": [
        {"who": "priya", "say": "கிட்ல தப்பு பண்ணிட்டா பயப்படாத!", "caption": "Git-ல தப்பு பண்ணிட்டா பயப்படாத!", "english": "Don't panic about Git mistakes", "screen": {"kind": "card", "text": "3 Git UNDO tricks"}},
        {"who": "arun", "say": "நான் தப்பான ஃபைல மாத்திட்டேன்!", "caption": "நான் தப்பான file-ஐ மாத்திட்டேன்!", "english": "I changed the wrong file", "screen": {"kind": "terminal", "lines": ["$ git status", "modified: app.js"]}},
        {"who": "priya", "say": "கிட் ரிஸ்டோர் போடு.", "caption": "git restore போடு.", "english": "Use git restore", "screen": {"kind": "terminal", "lines": ["$ git restore app.js"]}},
        {"who": "arun", "say": "கமிட் மெசேஜ் தப்பா இருக்கு!", "caption": "Commit message தப்பா இருக்கு!", "english": "The commit message is wrong", "screen": {"kind": "code", "file": "notes.txt", "lines": ["fix bug"], "highlight": [0]}},
        {"who": "priya", "say": "கிட் கமிட் அமெண்ட் போடு.", "caption": "git commit --amend போடு.", "english": "Use git commit --amend", "screen": {"kind": "terminal", "lines": ["$ git commit --amend"]}},
        {"who": "arun", "say": "பழைய கமிட்ட கேன்சல் பண்ணணும்.", "caption": "பழைய commit-ஐ cancel பண்ணணும்.", "english": "I need to undo an old commit", "screen": {"kind": "card", "text": "Undo old commit?"}},
        {"who": "priya", "say": "கிட் ரிவர்ட் போடு. ஹிஸ்டரி அழியாது.", "caption": "git revert போடு. History அழியாது.", "english": "Use git revert; history is kept", "screen": {"kind": "terminal", "lines": ["$ git revert a1b2c3d"]}},
        {"who": "arun", "say": "தினமும் ஒரு டெக் டிரிக் வேணும்னா ஃபாலோ பண்ணுங்க!", "caption": "தினமும் ஒரு டெக் டிரிக் வேணும்னா Follow பண்ணுங்க!", "english": "Follow for a daily tech trick", "screen": {"kind": "follow"}},
    ],
    "caption": "Git தப்புகளை எப்படி சரி பண்றது? 👇", "hashtags": ["#git", "#tamilcoding", "#multimax", "#coding", "#tech"],
    "claims": ["git restore discards working-tree changes", "git commit --amend edits the last commit", "git revert makes a new commit that undoes an old one"],
}


def test_tamil_validate():
    from studio.quickbytes import tamil
    assert tamil.validate(FAKE_TAMIL) == []
    bad = json.loads(json.dumps(FAKE_TAMIL)); bad["lines"][2]["say"] = "git restore போடு"
    assert any("English letters" in e for e in tamil.validate(bad))


def test_tamil_generator_fake_llm(env, monkeypatch):
    from studio.quickbytes import tamil
    from studio import core
    monkeypatch.setattr(tamil, "ROOT", core.ROOT)
    monkeypatch.setattr(tamil, "QUEUE", Path(__file__).resolve().parents[1] / "config/quickbytes_topics.json")
    (core.ROOT / "shorts").mkdir()
    answers = [FAKE_TAMIL, {"verdict": "pass", "issues": []}]
    monkeypatch.setattr(tamil, "chat", lambda *a, **k: answers.pop(0))
    sid = tamil.generate()
    conv = json.loads((core.ROOT / "shorts" / sid / "conversation.json").read_text())
    assert sid.endswith("-tamil") and conv["approved_for_publish"] is True and conv["speakers"]["priya"]["parler"].startswith("Jaya")


def test_bharth_slots(tmp_path, monkeypatch):
    from studio.publish import instagram as ig
    from studio import core
    import datetime as dt
    monkeypatch.setattr(ig, "DAILY", tmp_path / "d.json")
    def at(d, h, m):
        monkeypatch.setattr(ig, "now_ist", lambda: dt.datetime(2026, 12, d, h, m, tzinfo=core.IST))
    at(23, 2, 30); assert ig.pick_slot(["03:00", "15:00"]) == ("03:00", "2026-12-23T03:00")
    at(23, 7, 0); assert ig.pick_slot(["03:00", "15:00"])[1] == "2026-12-23T03:00"      # 4 h late, still that slot
    at(23, 14, 0); assert ig.pick_slot(["03:00", "15:00"])[1] == "2026-12-23T15:00"
    at(23, 1, 30); assert ig.pick_slot(["03:00", "15:00"])[1] == "2026-12-23T03:00"     # yesterday 15:00 is 10.5 h ago
    at(23, 11, 0)
    with pytest.raises(ig.PublishBlocked):
        ig.pick_slot(["03:00", "15:00"])
    assert not ig.slot_done("3bharth", "2026-12-23T03:00")
    ig.mark_slot("3bharth", "2026-12-23T03:00")
    assert ig.slot_done("3bharth", "2026-12-23T03:00") and not ig.slot_done("3bharth", "2026-12-23T15:00")


def test_bharth_youtube_slots(tmp_path, monkeypatch):
    from studio.quickbytes import pipeline as P
    from studio import core
    import datetime as dt
    monkeypatch.setattr(P, "YT_SLOTS", tmp_path / "s.json")
    now = dt.datetime(2026, 12, 22, 23, 0, tzinfo=core.IST)
    assert P.youtube_slot(now).isoformat() == "2026-12-23T03:30:00+05:30"
    (tmp_path / "s.json").write_text(json.dumps(["2026-12-23T03:30:00+05:30"]))
    assert P.youtube_slot(now).isoformat() == "2026-12-23T15:30:00+05:30"
    (tmp_path / "s.json").write_text(json.dumps(["2026-12-23T03:30:00+05:30", "2026-12-23T15:30:00+05:30"]))
    assert P.youtube_slot(now).isoformat() == "2026-12-24T03:30:00+05:30"


def test_bharth_youtube_reschedule(tmp_path, monkeypatch):
    from studio.quickbytes import pipeline as P
    from studio.publish import youtube
    import datetime as dt
    monkeypatch.setattr(P, "YT_SLOTS", tmp_path / "s.json")
    (tmp_path / "s.json").write_text(json.dumps(["2026-12-23T03:00:00+05:30"]))
    store = {"video_id": "v1", "status": "done", "scheduled_public_at_ist": "2099-12-23T03:00:00+05:30"}
    class S:
        def __init__(self, sid): pass
        def get(self, k): return dict(store)
        def set(self, k, status, **e): store.clear(); store.update(e, status=status)
    monkeypatch.setattr(P, "State", S)
    moved = []
    monkeypatch.setattr(youtube, "reschedule", lambda vid, slot: moved.append((vid, slot)))
    monkeypatch.setattr(P, "youtube_slot", lambda ignore=(): dt.datetime.fromisoformat("2099-12-23T03:30:00+05:30"))
    assert P.reschedule_youtube("qbX") == 0
    assert moved[0][0] == "v1" and store["scheduled_public_at_ist"].startswith("2099-12-23T03:30")
    assert "2099-12-23T03:30:00+05:30" in json.loads((tmp_path / "s.json").read_text())


def test_instagram_graph_base(monkeypatch):
    from studio.publish import instagram as ig
    monkeypatch.setattr(ig, "GRAPH", "")
    monkeypatch.setenv("IG_ACCESS_TOKEN", "IGAAxyz")
    assert ig.graph_base().startswith("https://graph.instagram.com")
    monkeypatch.setenv("IG_ACCESS_TOKEN", "EAAxyz")
    assert ig.graph_base().startswith("https://graph.facebook.com")


def test_tamilise_and_repair(monkeypatch):
    from studio.quickbytes import tamil as T
    assert T.tamilise("VS Code ல Ctrl P அழுத்து") == "வி எஸ் கோட் ல கண்ட்ரோல் பி அழுத்து"
    d = {"lines": [{"say": "இது Ctrl P ட்ரிக்"}, {"say": "சூப்பர்"}]}
    monkeypatch.setattr(T, "chat", lambda *a, **k: {"say": ["இது கண்ட்ரோல் பி ட்ரிக்"]})
    T.repair_say(d)
    assert d["lines"][0]["say"] == "இது கண்ட்ரோல் பி ட்ரிக்" and d["lines"][1]["say"] == "சூப்பர்"


def test_bharth_slot_needed(tmp_path, monkeypatch):
    from studio.quickbytes import pipeline as P
    from studio import core
    import datetime as dt
    monkeypatch.setattr(P, "YT_SLOTS", tmp_path / "s.json")
    now = dt.datetime(2026, 12, 23, 23, 30, tzinfo=core.IST)
    assert P.slot_needed(now)
    (tmp_path / "s.json").write_text(json.dumps(["2026-12-24T03:30:00+05:30"]))
    assert not P.slot_needed(now)
    assert P.slot_needed(dt.datetime(2026, 12, 24, 9, 30, tzinfo=core.IST))


def test_refill_topics(tmp_path, monkeypatch):
    from studio.quickbytes import tamil as T
    q = tmp_path / "q.json"
    q.write_text(json.dumps({"topics": [{"slug": "a-b", "brief": "x"}]}))
    monkeypatch.setattr(T, "QUEUE", q)
    monkeypatch.setattr(T, "used", lambda: set())
    monkeypatch.setattr(T, "chat", lambda *a, **k: {"topics": [{"slug": "css-grid-tricks", "brief": "3 CSS grid tricks"}, {"slug": "a-b", "brief": "dup"}, {"slug": "Bad Slug", "brief": "y"}]})
    assert T.refill_topics() == 1
    assert [t["slug"] for t in json.loads(q.read_text())["topics"]] == ["a-b", "css-grid-tricks"]
