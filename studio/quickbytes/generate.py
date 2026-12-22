"""QUICK BYTES writer: topic queue -> LLM script -> independent fact-check -> shorts/<id>/short.json.

Reuses the Groq client from studio.script.generate (same GROQ_API_KEY, same model fallback list, free tier).
A short is auto-approved only when the second model returns verdict "pass" with zero issues; otherwise it is
written with approved_for_publish=false and nothing renders for publishing until the owner flips it to true.
"""
from __future__ import annotations
import json, re, sys
import requests
from ..core import ROOT, log
from ..script.generate import chat, GEN_MODEL, VERIFY_MODEL

QUEUE = ROOT / "config" / "quickbytes_topics.json"

GEN_SYS = """You write 25-40 second faceless Instagram Reels for the tech page MULTIMAX QUICK BYTES (audience: Indian students and junior developers).
Format: a scroll-stopping hook, exactly 3 numbered tips, then a follow call. One narrator, spoken English, short punchy sentences.
Return ONLY JSON:
{"title": str (<=8 words), "hook": {"say": str (8-14 words, starts with a pattern interrupt like "Stop scrolling." or a bold claim), "screen": str (<=7 words, may put ONE word in CAPS)},
 "beats": [3 objects {"title": str (<=5 words), "say": str (14-26 words, starts "Number one." / "Number two." / "Number three."),
                      "visual": {"kind": "keys", "keys": [1-3 short key labels], "note": str (<=4 words)} OR {"kind": "code", "lines": [1-4 strings, each <=28 chars]} OR {"kind": "text", "text": str (<=12 words)}}],
 "cta": {"say": str (8-20 words, ends with "Follow for one tech trick every day."), "screen": str (<=5 words), "note": str (<=40 chars, optional platform note, else "")},
 "caption": str (<=300 chars, friendly, ends with a question inviting comments, may use 1-2 emoji), "hashtags": [5-8 strings starting with #, include "#multimax"],
 "claims": [every factual or technical claim you made, as plain sentences]}
Rules: only state things that are exactly true for current default versions; name the OS when a shortcut differs; no prices, no "free forever", no claims about companies or people; never copy another creator's wording."""
VER_SYS = """You are a strict technical fact-checker for short coding tips. Check every claim and every shortcut/command in the script against current default behaviour.
Return ONLY JSON: {"verdict": "pass" or "fail", "issues": [short strings for anything wrong, outdated, OS-specific without saying so, or unverifiable]}. Say pass only if everything is accurate."""


def validate(d: dict) -> list[str]:
    e = []
    if len(d.get("beats", [])) != 3: e.append("need exactly 3 beats")
    for i, b in enumerate(d.get("beats", [])):
        if not 8 <= len(b.get("say", "").split()) <= 32: e.append(f"beat {i} length")
        v = b.get("visual", {})
        if v.get("kind") not in ("keys", "code", "text"): e.append(f"beat {i} visual kind")
        if v.get("kind") == "keys" and not 1 <= len(v.get("keys", [])) <= 3: e.append(f"beat {i} keys")
        if v.get("kind") == "code" and not 1 <= len(v.get("lines", [])) <= 4: e.append(f"beat {i} code lines")
    for k in ("hook", "cta"):
        if not d.get(k, {}).get("say") or not d.get(k, {}).get("screen"): e.append(f"missing {k}")
    if not d.get("caption"): e.append("missing caption")
    tags = d.get("hashtags", [])
    if not 4 <= len(tags) <= 10 or not all(t.startswith("#") and " " not in t for t in tags): e.append("hashtags")
    return e


def used() -> set[str]:
    d = ROOT / "shorts"
    return {re.sub(r"^qb\d+-", "", p.name) for p in d.iterdir() if p.is_dir()} if d.exists() else set()


def generate(session=requests) -> str:
    topics = json.loads(QUEUE.read_text())["topics"]
    have = used()
    topic = next((t for t in topics if t["slug"] not in have), None)
    if not topic:
        raise RuntimeError("QUICK BYTES topic queue exhausted - add topics to config/quickbytes_topics.json")
    number = len(have) + 1
    d, errs = None, []
    for _ in range(3):
        d = chat(GEN_MODEL, GEN_SYS, json.dumps(topic), session)
        errs = validate(d)
        if not errs:
            break
    if errs:
        raise RuntimeError(f"script failed validation: {errs}")
    v = chat(VERIFY_MODEL, VER_SYS, json.dumps(d), session)
    ok = v.get("verdict") == "pass" and not v.get("issues")
    sid = f"qb{number:03d}-{topic['slug']}"
    short = {"id": sid, "series": "QUICK BYTES", "number": number, **{k: d[k] for k in ("title", "hook", "beats", "cta", "caption", "hashtags")},
             "claims": d.get("claims", []), "approved_for_publish": ok,
             "review_notes": {"fact_check_verdict": v.get("verdict"), "issues": v.get("issues", []), "generated_by": GEN_MODEL, "verified_by": VERIFY_MODEL}}
    out = ROOT / "shorts" / sid
    out.mkdir(parents=True, exist_ok=True)
    (out / "short.json").write_text(json.dumps(short, indent=2, ensure_ascii=False))
    log(sid, "quickbytes", f"written, approved={ok}", issues=v.get("issues", []))
    return sid


if __name__ == "__main__":
    print(generate())
