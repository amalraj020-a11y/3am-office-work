"""Usage: next_episode.py [render|youtube|instagram]
render   : oldest approved episode with NO release yet (needs rendering)
youtube  : oldest approved episode WITH a release that is not yet on YouTube
instagram: oldest approved episode WITH a release that is not yet on Instagram
Prints one episode id or nothing. Release existence is checked with the gh CLI (GH_TOKEN) when available."""
import json, shutil, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
MODE = sys.argv[1] if len(sys.argv) > 1 else "instagram"
KEY, ID = {"youtube": ("youtube", "video_id"), "instagram": ("publish", "media_id")}.get(MODE, (None, None))


def has_release(ep):
    if not shutil.which("gh"):
        return True
    return subprocess.run(["gh", "release", "view", ep], capture_output=True).returncode == 0


for d in sorted((ROOT / "episodes").iterdir()):
    f = d / "episode.json"
    if not f.exists():
        continue
    ep = json.loads(f.read_text())
    if not ep.get("approved_for_publish"):
        continue
    sf = ROOT / "state" / f"{ep['id']}.json"
    st = json.loads(sf.read_text())["stages"] if sf.exists() else {}
    rel = has_release(ep["id"])
    if MODE == "render":
        if not rel:
            print(ep["id"]); break
    elif rel and not st.get(KEY, {}).get(ID):
        print(ep["id"]); break
