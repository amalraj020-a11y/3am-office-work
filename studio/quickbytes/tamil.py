"""Daily Tamil Priya-and-Arun script writer: topic queue -> Groq LLM -> independent fact-check -> conversation.json.

The writer returns, for every line, the Tamil to SPEAK (English tech words spelled in Tamil script so the voice
reads them naturally), the CAPTION (Tamil with English key names kept in English), an English gloss (only for the
fact-checker) and what to show on screen. Auto-approved only when the checker returns "pass" with zero issues.

    python -m studio.quickbytes.tamil            # writes shorts/qbNNN-<slug>-tamil/conversation.json, prints the id
"""
from __future__ import annotations
import json, re
import requests
from ..core import ROOT, log
from ..script.generate import chat, GEN_MODEL, VERIFY_MODEL

QUEUE = ROOT / "config" / "quickbytes_topics.json"
SPEAKERS = {
    "priya": {"name": "Priya", "color": [255, 112, 166],
              "parler": "Jaya speaks in a friendly, expressive and slightly fast tone with a moderate pitch. Very clear audio, the voice sounds close up."},
    "arun": {"name": "Arun", "color": [88, 196, 255],
             "parler": "Harish speaks in a friendly, expressive and animated tone at a moderate speed with a moderate pitch. Very clear audio, the voice sounds close up."},
}

GEN_SYS = """You write 40-55 second Instagram Reels in spoken Tamil (Chennai college-student style, friendly, natural, a little playful)
for MultiMax's Instagram series \"3bharth video\". Two presenters talk to each other: Priya (girl, the one who knows the trick) and Arun (boy, curious).
Format: Priya opens with a scroll-stopping hook (who it is for + what they gain, e.g. "nobody tells you this before your first internship"),
Arun reacts with the problem, Priya shows exactly 3 tips, Arun asks short natural follow-ups, Arun closes with a follow call.
Return ONLY JSON:
{"title": str (English, <=10 words),
 "lines": [8-12 objects {"who": "priya" or "arun",
   "say": str (Tamil script ONLY - write English tech words in Tamil letters, e.g. "கண்ட்ரோல் பி", "கிட் கமிட்"; 3-28 words),
   "caption": str (same sentence for on-screen captions: Tamil, but keep key names, commands and code in English letters),
   "english": str (plain English meaning, for fact-checking),
   "screen": one of {"kind":"code","file":str,"lines":[1-10 short code lines],"highlight":[line indexes]} |
             {"kind":"terminal","lines":["$ command", "output line", ...]} |
             {"kind":"card","text":str (<=8 words, Tamil or English)} | {"kind":"follow"},
   optional "keys": [1-3 key labels like "Ctrl","D"] inside screen}],
 "caption": str (Instagram caption in Tamil with English key words, <=300 chars, ends with a question, 1-2 emoji),
 "hashtags": [5-8, include "#multimax" and "#tamilcoding"],
 "claims": [every technical claim, in English]}
Rules: lines alternate naturally (no speaker talks 3 times in a row); first line is priya, last line is arun with "follow" screen;
only state things exactly true for current default versions, say the OS when it matters; no prices, no claims about people or companies;
never copy any creator's wording."""
VER_SYS = """You are a strict technical fact-checker. You get a short Tamil script with an English gloss per line and a list of claims.
Check every command, shortcut and statement. Return ONLY JSON: {"verdict": "pass" or "fail", "issues": [short strings]}. Pass only if all are accurate."""

SCREEN_KINDS = {"code", "terminal", "card", "follow"}


def has_tamil(s: str) -> bool:
    return any("\u0b80" <= c <= "\u0bff" for c in s)


def validate(d: dict) -> list[str]:
    e, L = [], d.get("lines", [])
    if not 8 <= len(L) <= 12: e.append(f"need 8-12 lines, got {len(L)}")
    for i, ln in enumerate(L):
        if ln.get("who") not in SPEAKERS: e.append(f"line {i} speaker")
        if not has_tamil(ln.get("say", "")): e.append(f"line {i} say must be Tamil")
        if re.search(r"[A-Za-z]{3,}", ln.get("say", "")): e.append(f"line {i} say has English letters (write them in Tamil script)")
        if not ln.get("caption") or not ln.get("english"): e.append(f"line {i} caption/english missing")
        if (ln.get("screen") or {}).get("kind") not in SCREEN_KINDS: e.append(f"line {i} screen kind")
        if i >= 2 and L[i - 1].get("who") == L[i - 2].get("who") == ln.get("who"): e.append(f"line {i}: same speaker 3 times")
    if L and L[0].get("who") != "priya": e.append("first line must be priya")
    if L and (L[-1].get("who") != "arun" or (L[-1].get("screen") or {}).get("kind") != "follow"): e.append("last line must be arun + follow")
    tags = d.get("hashtags", [])
    if not 4 <= len(tags) <= 10 or not all(t.startswith("#") and " " not in t for t in tags): e.append("hashtags")
    if not d.get("caption"): e.append("caption missing")
    return e


# Fallback spelling for English words the writer left in Latin letters (the voice reads Tamil script best).
TA_WORDS = {
    "vs": "வி எஸ்", "code": "கோட்", "vscode": "வி எஸ் கோட்", "ctrl": "கண்ட்ரோல்", "control": "கண்ட்ரோல்", "shift": "ஷிஃப்ட்",
    "alt": "ஆல்ட்", "enter": "என்டர்", "tab": "டேப்", "key": "கீ", "keys": "கீஸ்", "shortcut": "ஷார்ட்கட்", "shortcuts": "ஷார்ட்கட்ஸ்",
    "file": "ஃபைல்", "files": "ஃபைல்ஸ்", "folder": "ஃபோல்டர்", "git": "கிட்", "github": "கிட்ஹப்", "commit": "கமிட்", "push": "புஷ்",
    "pull": "புல்", "branch": "பிராஞ்ச்", "merge": "மெர்ஜ்", "terminal": "டெர்மினல்", "command": "கமாண்ட்", "python": "பைதான்",
    "java": "ஜாவா", "javascript": "ஜாவாஸ்கிரிப்ட்", "html": "ஹெச் டி எம் எல்", "css": "சி எஸ் எஸ்", "chrome": "க்ரோம்",
    "browser": "பிரவுசர்", "extension": "எக்ஸ்டென்ஷன்", "extensions": "எக்ஸ்டென்ஷன்ஸ்", "search": "சர்ச்", "copy": "காப்பி",
    "paste": "பேஸ்ட்", "save": "சேவ்", "delete": "டிலீட்", "line": "லைன்", "lines": "லைன்ஸ்", "run": "ரன்", "debug": "டீபக்",
    "error": "எரர்", "bug": "பக்", "api": "ஏ பி ஐ", "app": "ஆப்", "web": "வெப்", "linux": "லினக்ஸ்", "windows": "விண்டோஸ்",
    "mac": "மேக்", "cmd": "கமாண்ட்", "npm": "என் பி எம்", "node": "நோட்", "react": "ரியாக்ட்", "sql": "எஸ் கியூ எல்",
    "excel": "எக்செல்", "google": "கூகுள்", "youtube": "யூடியூப்", "instagram": "இன்ஸ்டாகிராம்", "linkedin": "லிங்க்ட்இன்",
    "resume": "ரெஸ்யூம்", "internship": "இன்டர்ன்ஷிப்", "project": "ப்ராஜெக்ட்", "laptop": "லேப்டாப்", "mouse": "மவுஸ்",
    "keyboard": "கீபோர்ட்", "editor": "எடிட்டர்", "cursor": "கர்சர்", "palette": "பேலட்", "settings": "செட்டிங்ஸ்",
    "multimax": "மல்டிமேக்ஸ்", "follow": "ஃபாலோ", "ok": "ஓகே", "okay": "ஓகே", "super": "சூப்பர்", "bro": "ப்ரோ",
}
TA_LETTERS = {"a": "ஏ", "b": "பி", "c": "சி", "d": "டி", "e": "ஈ", "f": "எஃப்", "g": "ஜி", "h": "ஹெச்", "i": "ஐ", "j": "ஜே",
              "k": "கே", "l": "எல்", "m": "எம்", "n": "என்", "o": "ஓ", "p": "பி", "q": "கியூ", "r": "ஆர்", "s": "எஸ்", "t": "டி",
              "u": "யூ", "v": "வி", "w": "டபிள்யூ", "x": "எக்ஸ்", "y": "ஒய்", "z": "இசட்"}


def tamilise(say: str) -> str:
    """Spell leftover Latin words in Tamil: known words from TA_WORDS, short acronyms letter by letter. Others stay (and fail validation)."""
    def one(m):
        w = m.group(0); k = w.lower()
        if k in TA_WORDS: return TA_WORDS[k]
        if len(w) <= 4 and (w.isupper() or len(w) <= 2): return " ".join(TA_LETTERS[c] for c in k)
        return w
    return re.sub(r"[A-Za-z]+", one, say)


REPAIR_SYS = """You fix spoken Tamil lines for a Tamil text-to-speech voice. Rewrite each line so it has NO English (Latin) letters at all:
spell English tech words as they sound in Tamil script (e.g. "VS Code" -> "வி எஸ் கோட்", "Ctrl P" -> "கண்ட்ரோல் பி", "git commit" -> "கிட் கமிட்").
Keep the meaning and the rest of the Tamil exactly. Return ONLY JSON: {"say": [the rewritten lines, same count and order]}."""


def repair_say(d: dict, session=requests) -> dict:
    """Second pass for the most common failure: the writer leaves English words in Latin letters in "say"."""
    L = d.get("lines", [])
    bad = [i for i, ln in enumerate(L) if re.search(r"[A-Za-z]", ln.get("say", ""))]
    if not bad:
        return d
    try:
        r = chat(GEN_MODEL, REPAIR_SYS, json.dumps({"lines": [L[i]["say"] for i in bad]}, ensure_ascii=False), session)
        fixed = r.get("say", [])
        if len(fixed) == len(bad):
            for i, t in zip(bad, fixed):
                if isinstance(t, str) and has_tamil(t): L[i]["say"] = t
    except Exception as e:  # the deterministic fallback below still runs
        log("quickbytes", "tamil", f"repair pass failed: {e}")
    for ln in L:
        ln["say"] = tamilise(ln.get("say", ""))
    return d


def used() -> set[str]:
    d = ROOT / "shorts"
    return {re.sub(r"^qb\d+-|-tamil$", "", p.name) for p in d.iterdir() if p.is_dir()} if d.exists() else set()


def _write_once(topic: dict, session, issues=None):
    d, errs = None, []
    for _ in range(3):
        ask = dict(topic)
        if issues:
            ask["a_fact_checker_rejected_your_last_script_for"] = issues[:8]
        if errs:
            ask["fix_these_problems_from_your_last_try"] = errs[:12]
        d = chat(GEN_MODEL, GEN_SYS, json.dumps(ask, ensure_ascii=False), session)
        errs = validate(d)
        if errs and all("English letters" in e for e in errs):
            d = repair_say(d, session)
            errs = validate(d)
        if not errs:
            break
    if errs:
        raise RuntimeError(f"Tamil script failed validation: {errs}")
    for ln in d["lines"]:  # code marks the voice would read out (`git restore <file>`, --amend)
        ln["say"] = re.sub(r"\s+", " ", re.sub(r"[`<>*_#]|--", " ", ln["say"])).strip()
    v = chat(VERIFY_MODEL, VER_SYS, json.dumps({"lines": [{"who": l["who"], "english": l["english"], "screen": l["screen"]} for l in d["lines"]],
                                                 "claims": d.get("claims", [])}, ensure_ascii=False), session)
    return d, v


TOPIC_SYS = """You plan short Tamil tech-tip Reels for students and junior developers in India (series "3bharth video").
Suggest NEW topics, each one practical trick with exactly 3 tips that are true for current default versions of free tools
(editors, Git, terminal, browsers, Python, JavaScript, SQL, Linux, Windows, Excel/Sheets, interview and resume skills for developers).
Never repeat or closely overlap the topics you are given. Return ONLY JSON: {"topics": [{"slug": "kebab-case, 2-4 words", "brief": "English, <= 14 words"}]}"""


def refill_topics(session=requests, want: int = 12) -> int:
    """Adds new topics when fewer than 4 unused ones are left, so the daily videos never stop."""
    q = json.loads(QUEUE.read_text())
    have = used() | {t["slug"] for t in q["topics"]}
    left = [t for t in q["topics"] if t["slug"] not in used()]
    if len(left) >= 4:
        return 0
    r = chat(GEN_MODEL, TOPIC_SYS, json.dumps({"existing": [t["brief"] for t in q["topics"]], "count": want}, ensure_ascii=False), session)
    new = [t for t in r.get("topics", []) if isinstance(t, dict) and re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+){1,4}", t.get("slug", ""))
           and t.get("brief") and t["slug"] not in have]
    q["topics"] += new[:want]
    QUEUE.write_text(json.dumps(q, indent=2, ensure_ascii=False) + "\n")
    log("quickbytes", "tamil", f"added {len(new[:want])} topics")
    return len(new[:want])


def generate(session=requests) -> str:
    try:
        refill_topics(session)
    except Exception as e:  # an empty queue below still fails loudly
        log("quickbytes", "tamil", f"topic refill failed: {e}")
    topics = json.loads(QUEUE.read_text())["topics"]
    have = used()
    topic = next((t for t in topics if t["slug"] not in have), None)
    if not topic:
        raise RuntimeError("topic queue exhausted - add topics to config/quickbytes_topics.json")
    number = len(list((ROOT / "shorts").iterdir())) + 1 if (ROOT / "shorts").exists() else 1
    d, v = None, {}
    for _ in range(3):  # a script the fact-checker rejects is rewritten with its issues, up to 3 times
        d, v = _write_once(topic, session, v.get("issues"))
        if v.get("verdict") == "pass" and not v.get("issues"):
            break
    ok = v.get("verdict") == "pass" and not v.get("issues")
    sid = f"qb{number:03d}-{topic['slug']}-tamil"
    conv = {"id": sid, "series": "3bharth video", "format": "conversation", "language": "ta", "title": d.get("title", topic["brief"]),
            "speakers": SPEAKERS, "lines": [{**l, "demo": "screen"} for l in d["lines"]],
            "caption": d["caption"], "hashtags": d["hashtags"], "claims": d.get("claims", []), "approved_for_publish": ok,
            "review_notes": {"fact_check_verdict": v.get("verdict"), "issues": v.get("issues", []), "generated_by": GEN_MODEL, "verified_by": VERIFY_MODEL,
                             "note": "Facts are checked by a second model from the English gloss; Tamil wording itself is not human-checked."}}
    out = ROOT / "shorts" / sid
    out.mkdir(parents=True, exist_ok=True)
    (out / "conversation.json").write_text(json.dumps(conv, indent=2, ensure_ascii=False))
    log(sid, "quickbytes", f"Tamil script written, approved={ok}", issues=v.get("issues", []))
    return sid


if __name__ == "__main__":
    print(generate())
