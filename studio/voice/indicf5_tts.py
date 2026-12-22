"""Priya and Arun by voice copying with AI4Bharat IndicF5 (ai4bharat/IndicF5, MIT licence, gated on Hugging Face).

Each presenter's voice is copied from a 5-10 second Tamil recording of a real person WHO AGREED to it, plus the exact
words said in that recording. Recordings are never committed to this public repo: they come from repo secrets
(VOICE_REF_PRIYA_B64 / VOICE_REF_ARUN_B64, base64 of a small .ogg/.m4a/.wav) or from a local folder when testing.

    python -m studio.voice.indicf5_tts shorts/<id>/conversation.json OUTDIR [REF_DIR]
REF_DIR holds priya.<ext>, arun.<ext> and refs.json {"priya": "exact Tamil words", "arun": "..."}.
"""
from __future__ import annotations
import base64, json, os, subprocess, sys, tempfile, time
from pathlib import Path

MODEL = "ai4bharat/IndicF5"
SR = 24000
# The sentences the two people are asked to read (so the transcript is known exactly).
READ_ALOUD = {
    "priya": "வணக்கம்! இன்னைக்கு ஒரு சின்ன டெக் டிரிக் பார்க்கலாம். ரொம்ப ஈஸி தான், வாங்க!",
    "arun": "டேய், இது எனக்கு தெரியவே இல்லையே! சரி, இன்னொரு டிப்ஸ் சொல்லு.",
}


def prepare_refs(ref_dir: str | None, work: Path) -> dict:
    """Returns {speaker: (wav_path, text)}; converts any phone recording to clean 24 kHz mono, max 10 s."""
    work.mkdir(parents=True, exist_ok=True)
    texts = dict(READ_ALOUD)
    src = {}
    if ref_dir and (Path(ref_dir) / "refs.json").exists():
        texts.update(json.loads((Path(ref_dir) / "refs.json").read_text()))
    for spk in ("priya", "arun"):
        b64 = os.environ.get(f"VOICE_REF_{spk.upper()}_B64")
        if b64:
            p = work / f"{spk}.in"; p.write_bytes(base64.b64decode(b64)); src[spk] = p
        elif ref_dir:
            hits = sorted(Path(ref_dir).glob(f"{spk}.*"))
            hits = [h for h in hits if h.suffix != ".json"]
            if hits:
                src[spk] = hits[0]
        if spk not in src:
            raise SystemExit(f"No recording for {spk}: add secret VOICE_REF_{spk.upper()}_B64")
    out = {}
    for spk, p in src.items():
        w = work / f"{spk}.wav"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(p), "-t", "10", "-ac", "1", "-ar", str(SR),
                        "-af", "highpass=f=70,afftdn=nf=-25,silenceremove=start_periods=1:start_threshold=-45dB,loudnorm=I=-18:TP=-2",
                        str(w)], check=True)
        out[spk] = (w, texts[spk])
    return out


def synth(conv_path: str, out: str, ref_dir: str | None = None) -> dict:
    import numpy as np, soundfile as sf
    from transformers import AutoModel
    conv = json.loads(Path(conv_path).read_text())
    outd = Path(out); outd.mkdir(parents=True, exist_ok=True)
    refs = prepare_refs(ref_dir, Path(tempfile.mkdtemp()))
    t0 = time.time()
    model = AutoModel.from_pretrained(MODEL, trust_remote_code=True, token=os.environ.get("HF_TOKEN"))
    rep = {"model": MODEL, "licence": "MIT", "device": "cpu", "load_seconds": round(time.time() - t0, 1),
           "voices": "copied from consenting speakers' recordings", "lines": []}
    for i, ln in enumerate(conv["lines"]):
        wav, text = refs[ln["who"]]
        t = time.time()
        a = model(ln["say"], ref_audio_path=str(wav), ref_text=text)
        a = np.asarray(a)
        if a.dtype == np.int16:
            a = a.astype(np.float32) / 32768.0
        sf.write(outd / f"line_{i:02d}.wav", a.astype(np.float32), SR, subtype="PCM_16")
        rep["lines"].append({"i": i, "who": ln["who"], "seconds": round(len(a) / SR, 2), "synth_seconds": round(time.time() - t, 1)})
        print(json.dumps(rep["lines"][-1]), flush=True)
    rep["total_seconds"] = round(time.time() - t0, 1)
    (outd / "voices.json").write_text(json.dumps(rep, indent=2))
    return rep


if __name__ == "__main__":
    print(json.dumps(synth(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None), indent=2))
