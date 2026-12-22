"""Tamil (or any of 600+ languages) dialogue voices with OmniVoice (k2-fsa/OmniVoice), CPU-friendly.

Each speaker gets ONE designed voice (instruct, e.g. "female, young adult"), rendered once as a reference clip and
then reused through voice cloning for every line, so Priya and Arun sound the same in every Reel.

LICENCE NOTE: OmniVoice's code is Apache-2.0 but the pre-trained model is CC-BY-NC (non-commercial). Using it to
promote a business needs the owner's decision; see docs/QUICKBYTES.md.

    python -m studio.voice.omnivoice_tts shorts/<id>/conversation.json OUTDIR
"""
from __future__ import annotations
import json, sys, time
from pathlib import Path

SR = 24000
REF_TEXT = {"ta": "வணக்கம்! இன்னைக்கு ஒரு சின்ன டெக் டிரிக் பார்க்கலாம்.", "en": "Hello! Let's look at one small tech trick today."}


def synth(conv_path: str, out: str, num_step: int = 32) -> dict:
    import soundfile as sf, torch
    from omnivoice import OmniVoice
    conv = json.loads(Path(conv_path).read_text())
    lang = conv.get("language", "ta")
    outd = Path(out); outd.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    model = OmniVoice.from_pretrained("k2-fsa/OmniVoice", device_map="cpu", dtype=torch.float32)
    load_s = time.time() - t0
    prompts, rep = {}, {"model": "k2-fsa/OmniVoice", "device": "cpu", "load_seconds": round(load_s, 1), "lines": []}
    torch.manual_seed(7)
    for key, spk in conv["speakers"].items():
        ref = model.generate(text=REF_TEXT.get(lang, REF_TEXT["en"]), language=lang, instruct=spk["instruct"], num_step=num_step)[0]
        sf.write(outd / f"ref_{key}.wav", ref, SR)
        prompts[key] = model.create_voice_clone_prompt(ref_audio=str(outd / f"ref_{key}.wav"), ref_text=REF_TEXT.get(lang, REF_TEXT["en"]))
    for i, ln in enumerate(conv["lines"]):
        t = time.time()
        a = model.generate(text=ln["say"], language=lang, voice_clone_prompt=prompts[ln["who"]], num_step=num_step)[0]
        sf.write(outd / f"line_{i:02d}.wav", a, SR)
        rep["lines"].append({"i": i, "who": ln["who"], "seconds": round(len(a) / SR, 2), "synth_seconds": round(time.time() - t, 1)})
        print(json.dumps(rep["lines"][-1]), flush=True)
    rep["total_seconds"] = round(time.time() - t0, 1)
    (outd / "voices.json").write_text(json.dumps(rep, indent=2))
    return rep


if __name__ == "__main__":
    print(json.dumps(synth(sys.argv[1], sys.argv[2]), indent=2))
