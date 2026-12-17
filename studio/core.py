"""Shared helpers: paths, config, idempotent stage state, structured logs, retries."""
from __future__ import annotations
import json, os, subprocess, sys, time, datetime as dt
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))


def config() -> dict:
    return json.loads((ROOT / "config" / "studio.json").read_text())


def now_ist() -> dt.datetime:
    return dt.datetime.now(IST)


def episode_dir(ep_id: str) -> Path:
    return ROOT / "episodes" / ep_id


def work_dir(ep_id: str) -> Path:
    p = Path(os.environ.get("STUDIO_WORK", ROOT / "out")) / ep_id
    p.mkdir(parents=True, exist_ok=True)
    return p


def load_episode(ep_id: str) -> dict:
    return json.loads((episode_dir(ep_id) / "episode.json").read_text())


def log(ep_id: str, stage: str, msg: str, level: str = "info", **extra):
    rec = {"ts": now_ist().isoformat(timespec="seconds"), "episode": ep_id, "stage": stage, "level": level, "msg": msg, **extra}
    line = json.dumps(rec, ensure_ascii=False)
    print(line, file=sys.stderr if level == "error" else sys.stdout, flush=True)
    d = ROOT / "logs"
    d.mkdir(exist_ok=True)
    with open(d / f"{ep_id}.jsonl", "a", encoding="utf-8") as f:
        f.write(line + "\n")


class State:
    """Per-episode stage ledger. Completed stages are skipped on re-run, and the
    publish stage is a one-way latch so a retry can never post twice."""

    def __init__(self, ep_id: str):
        self.path = ROOT / "state" / f"{ep_id}.json"
        self.path.parent.mkdir(exist_ok=True)
        self.data = json.loads(self.path.read_text()) if self.path.exists() else {"episode": ep_id, "stages": {}}

    def save(self):
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, indent=2, ensure_ascii=False))
        tmp.replace(self.path)

    def get(self, stage: str) -> dict:
        return self.data["stages"].get(stage, {})

    def set(self, stage: str, status: str, **extra):
        self.data["stages"][stage] = {"status": status, "updated": now_ist().isoformat(timespec="seconds"), **extra}
        self.save()

    def done(self, stage: str) -> bool:
        return self.get(stage).get("status") == "done"


def retry(fn, attempts=3, backoff=(30, 120, 300), ep_id="-", stage="-"):
    last = None
    for i in range(attempts):
        try:
            return fn()
        except Exception as e:  # noqa: BLE001
            last = e
            log(ep_id, stage, f"attempt {i+1}/{attempts} failed: {e}", level="error")
            if i < attempts - 1:
                time.sleep(backoff[min(i, len(backoff) - 1)] if os.environ.get("STUDIO_REAL_BACKOFF", "1") == "1" else 0)
    raise last


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode:
        raise RuntimeError(f"{cmd[0]} failed ({r.returncode}): {r.stderr[-600:]}")
    return r


def probe(path: Path) -> dict:
    out = run(["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-show_format", str(path)]).stdout
    return json.loads(out)
