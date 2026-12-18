"""Episode generator: topic queue -> LLM script -> second-pass fact check -> episodes/<id>/episode.json.
Uses the OpenAI-compatible Groq endpoint (GROQ_API_KEY already exists in your YouTube repo). The script is only
auto-approved when an independent verification pass returns 'pass' with zero issues; otherwise the episode is written
with approved_for_publish=false and the issues are listed in `review_notes` (nothing publishes until you approve)."""
from __future__ import annotations
import json, os, re
import requests
from ..core import ROOT, log

API = os.environ.get("LLM_BASE_URL", "https://api.groq.com/openai/v1/chat/completions")
GEN_MODEL = os.environ.get("GEN_MODEL", "llama-3.3-70b-versatile")
VERIFY_MODEL = os.environ.get("VERIFY_MODEL", "llama-3.3-70b-versatile")
FIXED = {"series": "CODE THROUGH TIME", "tagline": "Every Technology Has a Story."}


PREFERRED = ["llama-3.3-70b-versatile", "openai/gpt-oss-120b", "qwen/qwen3-32b", "meta-llama/llama-4-scout-17b-16e-instruct",
             "openai/gpt-oss-20b", "llama-3.1-8b-instant"]
_avail: list[str] | None = None


def _models(key: str, session) -> list[str]:
    """Models this API key can really use (cached). Empty list if the lookup fails."""
    global _avail
    if _avail is None:
        try:
            r = session.get(API.rsplit("/chat/", 1)[0] + "/models", headers={"Authorization": f"Bearer {key}"}, timeout=30)
            _avail = [m["id"] for m in r.json().get("data", [])] if r.status_code < 400 else []
        except Exception:
            _avail = []
    return _avail


def chat(model: str, system: str, user: str, session=requests) -> dict:
    key = os.environ.get("GROQ_API_KEY")
    if not key:
        raise RuntimeError("GROQ_API_KEY missing")
    have = _models(key, session) if hasattr(session, "get") else []
    cands = [model] + [m for m in PREFERRED if m != model]
    if have:
        cands = [m for m in cands if m in have] or [m for m in have if "whisper" not in m and "guard" not in m and "tts" not in m][:3]
    last = ""
    import time
    for m in cands:
        for attempt in range(3):  # small models sometimes return empty/invalid JSON: retry the same model
            r = session.post(API, headers={"Authorization": f"Bearer {key}"}, timeout=180,
                             json={"model": m, "temperature": 0.2 + 0.2 * attempt, "response_format": {"type": "json_object"},
                                   "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
            if r.status_code < 400:
                try:
                    return json.loads(r.json()["choices"][0]["message"]["content"])
                except Exception as e:
                    last = f"{m}: bad JSON ({e})"
                    continue
            last = f"{m}: {r.status_code} {r.text[:200]}"
            if r.status_code in (401, 403, 404):
                break
            if attempt < 2:
                time.sleep(3 * (attempt + 1))
        if "401" in last or "403" in last:
            break
    raise RuntimeError(f"LLM failed - {last}")


GEN_SYS = """You write 90-second educational animated shorts for the series CODE THROUGH TIME. A curious young developer and his time-travelling robot companion visit the past.
Return ONLY JSON: {"question": str (<=12 words, what the developer wonders), "beats": [10 objects {"text": str (6-13 words, spoken by the robot, factually exact, include the year when you know it), "label": str (<=4 words, on-screen era title e.g. "1969 - ARPANET")}],
"stack": [6 objects {"text": str (<=9 words), "label": str (<=3 words)}] (how the modern version works, in order), "closing_line": str (<=12 words), "caption": str (<=280 chars, ends with a question that invites comments), "hashtags": [6-8 strings starting with #], "claims": [strings: every dated or numeric claim you made]}.
Rules: ONLY state facts you are sure are true and widely documented; if unsure, leave the date out. Never say a technology existed before it did. No jokes about real people. Simple English."""
VER_SYS = """You are a strict technical fact-checker. Given a script, check every claim. Return ONLY JSON: {"verdict": "pass" or "fail", "issues": [short strings describing any wrong, unverifiable or misleading claim]}. Say pass only if all claims are accurate."""


def validate(d: dict):
    errs = []
    b, s = d.get("beats", []), d.get("stack", [])
    if len(b) != 10: errs.append(f"need 10 beats, got {len(b)}")
    if len(s) != 6: errs.append(f"need 6 stack items, got {len(s)}")
    for i, x in enumerate(b):
        if not 4 <= len(x.get("text", "").split()) <= 16: errs.append(f"beat {i} length")
        if len(x.get("label", "").split()) > 5: errs.append(f"beat {i} label too long")
    for i, x in enumerate(s):
        if len(x.get("text", "").split()) > 12: errs.append(f"stack {i} length")
    for k in ("question", "closing_line", "caption"):
        if not d.get(k): errs.append(f"missing {k}")
    tags = d.get("hashtags", [])
    if not 4 <= len(tags) <= 10 or not all(t.startswith("#") and " " not in t for t in tags): errs.append("hashtags")
    return errs


def build_episode(topic: dict, number: int, d: dict, base: dict, verdict: dict) -> dict:
    sc = {x["id"]: x for x in base["scenes"]}
    def line(i, who, text, gap, **kw): return {"id": i, "who": who, "text": text, "gap_before": gap, "caption": True, **kw}
    s3 = {**sc["s03"], "lines": [line("s03l1", "dev", d["question"], 1.0, style="thought")]}
    s4 = {**sc["s04"], "lines": [line("s04l1", "dev", "Hey! I have one question. " + d["question"], 1.2),
          line("s04l2", "bot", "That's a long story! Do you want to see how it all started?", 0.35), line("s04l3", "dev", "Of course!", 0.25), line("s04l4", "bot", "Then come with me!", 0.25)]}
    s5 = sc["s05"]
    s6 = {**sc["s06"], "facts": "; ".join(d.get("claims", [])),
          "lines": [line(f"s06l{i+1:02d}", "bot", x["text"], 0.3 if i == 0 else 0.25, era=i, label=x["label"], icon="card") for i, x in enumerate(d["beats"])]}
    s7 = {**sc["s07"], "generic": True, "lines": [line(f"s07l{i+1}", "bot", ("Back home. " if i == 0 else "") + x["text"], 0.4 if i == 0 else 0.2, node=i, label=x["label"]) for i, x in enumerate(d["stack"])]}
    s8 = {**sc["s08"], "lines": [line("s08l1", "dev", "Ohh! I get it now!", 0.8), line("s08l2", "bot", "Follow for the next episode!", 2.6)]}
    issues = verdict.get("issues", [])
    ok = verdict.get("verdict") == "pass" and not issues
    return {"id": f"ep{number:02d}-{topic['slug']}", "series": FIXED["series"], "tagline": FIXED["tagline"], "number": number, "title": topic["title"],
            "category": "TYPE B - 3D Animated IT Educational Story", "end_cards": {"closing_line": d["closing_line"], "follow": f"Follow for Episode {number+1:02d}"},
            "caption": d["caption"], "hashtags": d["hashtags"], "voices": base["voices"], "scenes": [s3, s4, s5, s6, s7, s8],
            "approved_for_publish": ok, "review_notes": {"fact_check_verdict": verdict.get("verdict"), "issues": issues, "generated_by": GEN_MODEL, "verified_by": VERIFY_MODEL}}


def next_topic(used: set[str]) -> tuple[dict, int]:
    q = json.loads((ROOT / "config" / "topic_queue.json").read_text())["topics"]
    for t in q:
        if t["slug"] not in used:
            return t, len(used) + 1
    raise RuntimeError("topic queue exhausted - add more topics to config/topic_queue.json")


def used_slugs() -> set[str]:
    return {re.sub(r"^ep\d+-", "", p.name) for p in (ROOT / "episodes").iterdir() if p.is_dir()}


def generate(session=requests) -> str:
    topic, number = next_topic(used_slugs())
    base = json.loads((ROOT / "episodes" / "ep01-full-stack-history" / "episode.json").read_text())
    d = None
    for attempt in range(3):
        d = chat(GEN_MODEL, GEN_SYS, f"Topic: {topic['title']}\nQuestion: {topic['question']}\nStory angle / facts to cover: {topic['angle']}", session)
        errs = validate(d)
        if not errs:
            break
        log("-", "generate", f"attempt {attempt+1} invalid: {errs}", level="error")
    else:
        raise RuntimeError(f"script failed validation 3x: {errs}")
    script_text = "\n".join(x["text"] for x in d["beats"] + d["stack"]) + "\n" + d["closing_line"]
    verdict = chat(VERIFY_MODEL, VER_SYS, f"Topic: {topic['title']}\nScript:\n{script_text}\nClaims listed by author: {d.get('claims')}", session)
    for rev in range(4):  # auto-revise: feed the checker's issues back, then re-verify
        if verdict.get("verdict") == "pass" and not verdict.get("issues"):
            break
        log("-", "generate", f"fact-check failed, revision {rev+1}: {verdict.get('issues')}")
        try:
            instr = [
                "Remove or soften any claim you are not 100% sure of (drop the date or use general words). Prefer fewer, solid facts.",
                "Remove or soften any claim you are not 100% sure of (drop the date or use general words). Prefer fewer, solid facts.",
                "FINAL ATTEMPT: be extremely conservative. Delete every flagged claim completely. Use only broad, undisputed statements; give a year ONLY for events every encyclopedia agrees on, and never 'first' or 'invented' claims.",
                "LAST RESORT: write the story with NO years, NO version numbers and NO 'first' claims at all. Show the order of events with words like 'early on', 'later', 'then', 'today'. Labels must be short era words (e.g. 'Early days', 'Growth', 'Today'), never years. Keep every statement broad and undisputed.",
            ][rev]
            issues_txt = "\n- ".join(verdict.get("issues", []) or ["unspecified"])
            d2 = chat(GEN_MODEL, GEN_SYS, f"Topic: {topic['title']}\nStory angle: {topic['angle']}\n\nYour previous script had these factual problems:\n- {issues_txt}\n\n"
                      f"Rewrite the WHOLE script (same JSON format, include caption and hashtags). Fix each problem. {instr}", session)
            d2 = {**{k: v for k, v in d.items() if k in ("caption", "hashtags", "question", "closing_line")}, **d2}
            if validate(d2):
                log("-", "generate", f"revision {rev+1} rejected: {validate(d2)}", level="error")
                continue
            t2 = "\n".join(x["text"] for x in d2["beats"] + d2["stack"]) + "\n" + d2["closing_line"]
            v2 = chat(VERIFY_MODEL, VER_SYS, f"Topic: {topic['title']}\nScript:\n{t2}\nClaims listed by author: {d2.get('claims')}", session)
            d, verdict = d2, v2
        except Exception as e:
            log("-", "generate", f"revision failed: {e}", level="error")
            break
    ep = build_episode(topic, number, d, base, verdict)
    out = ROOT / "episodes" / ep["id"]
    out.mkdir(parents=True, exist_ok=True)
    (out / "episode.json").write_text(json.dumps(ep, indent=2, ensure_ascii=False))
    log(ep["id"], "generate", f"written; approved={ep['approved_for_publish']} issues={ep['review_notes']['issues']}")
    return ep["id"]


if __name__ == "__main__":
    import sys
    try:
        eid = generate()
    except Exception as e:  # surface the real reason on the GitHub run summary
        msg = f"{type(e).__name__}: {e}".replace("\n", " ")[:400]
        print(f"::error title=Episode generation failed::{msg}")
        sys.exit(1)
    print(eid)
