"""Stage tracker. Mirrors the existing automated-YT-operations pattern (durable queue + key upsert) but writes
to a NEW TAB ("Cinematic Video Log") of the EXISTING Amala Google Sheet - no duplicate spreadsheet is created.
Every stage change is appended to a local queue first, so nothing is lost if Google is unreachable."""
from __future__ import annotations
import csv, json, os
from urllib.parse import quote
from ..core import ROOT, config, now_ist, log

QUEUE = ROOT / "state" / "sheet-queue.jsonl"
CSV = ROOT / "state" / "cinematic-video-log.csv"
HEADERS = ["Key", "Date", "Scheduled publish (IST)", "Video category", "Topic", "GitHub project", "Song / audio source", "Audio licensing status",
           "Video generation status", "Rendering status", "Publishing status", "Instagram URL", "YouTube status", "YouTube URL", "Error details", "Last updated (IST)"]


def record(ep_id: str, **fields):
    """Merge fields into this episode's row (latest value wins) and append to the durable queue."""
    rows = _load_rows()
    row = rows.get(ep_id, {h: "" for h in HEADERS})
    row["Key"] = ep_id
    row.update({k: v for k, v in fields.items() if k in HEADERS})
    row["Last updated (IST)"] = now_ist().isoformat(timespec="seconds")
    rows[ep_id] = row
    _save_rows(rows)
    QUEUE.parent.mkdir(exist_ok=True)
    with open(QUEUE, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def _load_rows():
    if not CSV.exists():
        return {}
    with open(CSV, encoding="utf-8", newline="") as f:
        return {r["Key"]: r for r in csv.DictReader(f)}


def _save_rows(rows):
    CSV.parent.mkdir(exist_ok=True)
    with open(CSV, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=HEADERS)
        w.writeheader()
        w.writerows(rows.values())


def _session():
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import AuthorizedSession, Request
    cred = Credentials(None, refresh_token=os.environ["GOOGLE_SHEETS_REFRESH_TOKEN"], token_uri="https://oauth2.googleapis.com/token",
                       client_id=os.environ["GOOGLE_SHEETS_CLIENT_ID"], client_secret=os.environ["GOOGLE_SHEETS_CLIENT_SECRET"],
                       scopes=["https://www.googleapis.com/auth/spreadsheets"])
    cred.refresh(Request())
    return AuthorizedSession(cred)


def sync(session=None) -> dict:
    """Upsert every row into the Google Sheet. Returns {'status': 'synced'|'skipped', ...}."""
    need = ["GOOGLE_SHEET_ID", "GOOGLE_SHEETS_CLIENT_ID", "GOOGLE_SHEETS_CLIENT_SECRET", "GOOGLE_SHEETS_REFRESH_TOKEN"]
    missing = [n for n in need if not os.environ.get(n)]
    if session is None and missing:
        return {"status": "skipped", "reason": f"missing secrets: {', '.join(missing)}; rows are kept in state/cinematic-video-log.csv"}
    session = session or _session()
    sid, tab = os.environ["GOOGLE_SHEET_ID"], config()["tracking"]["tab"]
    base = f"https://sheets.googleapis.com/v4/spreadsheets/{quote(sid, safe='')}"

    def req(method, url, **kw):
        r = session.request(method, url, timeout=30, **kw)
        r.raise_for_status()
        return r.json()

    meta = req("GET", f"{base}?fields=sheets.properties.title")
    if tab not in [s["properties"]["title"] for s in meta["sheets"]]:
        req("POST", f"{base}:batchUpdate", json={"requests": [{"addSheet": {"properties": {"title": tab}}}]})
        req("PUT", f"{base}/values/{quote(f'{tab}!A1', safe='')}?valueInputOption=RAW", json={"values": [HEADERS]})
    existing = req("GET", f"{base}/values/{quote(f'{tab}!A:A', safe='')}").get("values", [])
    index = {r[0]: i + 1 for i, r in enumerate(existing) if r}
    n = 0
    for key, row in _load_rows().items():
        vals = [row.get(h, "") for h in HEADERS]
        if key in index:
            req("PUT", f"{base}/values/{quote(f'{tab}!A{index[key]}', safe='')}?valueInputOption=RAW", json={"values": [vals]})
        else:
            req("POST", f"{base}/values/{quote(f'{tab}!A1', safe='')}:append?valueInputOption=RAW&insertDataOption=INSERT_ROWS", json={"values": [vals]})
        n += 1
    return {"status": "synced", "rows": n}
