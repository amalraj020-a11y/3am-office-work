"""Music intelligence. Produces the daily audio-licensing report. It NEVER downloads or mixes a trending song.

* Trending candidates come from `config/trending_watchlist.json` (curated by a person, or refreshed from an
  official chart API such as Spotify/YouTube if credentials are added). Each candidate is logged with licence status.
* Only items marked cleared (our own procedural cues, or licences you have actually obtained) may be mixed.
* The Instagram Graph API cannot attach Instagram's library/trending audio. A trending track must be added by hand
  in the Instagram app (manual audio step), and the log marks that explicitly."""
from __future__ import annotations
import json
from ..core import ROOT, work_dir, now_ist, log

WATCHLIST = ROOT / "config" / "trending_watchlist.json"


def report(ep_id: str) -> dict:
    items = json.loads(WATCHLIST.read_text())["candidates"] if WATCHLIST.exists() else []
    rows = []
    for c in items:
        rows.append({**c, "licence_status": c.get("licence_status", "NOT CLEARED"), "usable_in_automated_mix": False,
                     "action": "Optional manual step: add this audio inside the Instagram app after review, if Instagram offers it for the account/region"})
    rep = {"episode": ep_id, "generated": now_ist().isoformat(timespec="seconds"), "trending_candidates": rows,
           "automated_mix_uses": "original procedural cues only (see audio-licence-log.json)"}
    (work_dir(ep_id) / "music-research.json").write_text(json.dumps(rep, indent=2))
    log(ep_id, "music_research", f"{len(rows)} trending candidates logged, 0 used in automated mix")
    return rep
