"""Tamil dialogue voices with AI4Bharat Indic Parler-TTS (ai4bharat/indic-parler-tts, Apache-2.0: commercial use OK).

Priya uses the named Tamil speaker "Jaya" (AI4Bharat's recommended Tamil voice). Tamil has no named male speaker;
Arun uses AI4Bharat's "Harish" voice (picked by the owner on Dec 22 from 4 auditions) with a fixed seed.
The model is gated on Hugging Face: the owner accepts its terms once and stores a read token as the HF_TOKEN secret.

    python -m studio.voice.indicparler_tts shorts/<id>/conversation.json OUTDIR
"""
from __future__ import annotations
import json, os, sys, time
from pathlib import Path

MODEL = "ai4bharat/indic-parler-tts"
DEFAULT_DESC = {
    "priya": "Jaya speaks in a friendly, expressive and slightly fast tone with a moderate pitch. Very clear audio, the voice sounds close up.",
    "arun": "Harish speaks in a friendly, expressive and animated tone at a moderate speed with a moderate pitch. Very clear audio, the voice sounds close up.",
}
SEEDS = {"priya": 11, "arun": 23}


def synth(conv_path: str, out: str) -> dict:
    import numpy as np, soundfile as sf, torch
    from parler_tts import ParlerTTSForConditionalGeneration
    from transformers import AutoTokenizer
    tok = os.environ.get("HF_TOKEN")
    conv = json.loads(Path(conv_path).read_text())
    outd = Path(out); outd.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    model = ParlerTTSForConditionalGeneration.from_pretrained(MODEL, token=tok).to("cpu")
    tokenizer = AutoTokenizer.from_pretrained(MODEL, token=tok)
    dtok = AutoTokenizer.from_pretrained(model.config.text_encoder._name_or_path, token=tok)
    sr = model.config.sampling_rate
    rep = {"model": MODEL, "licence": "Apache-2.0", "device": "cpu", "load_seconds": round(time.time() - t0, 1), "lines": []}
    for i, ln in enumerate(conv["lines"]):
        who = ln["who"]
        desc = conv["speakers"][who].get("parler") or DEFAULT_DESC[who]
        torch.manual_seed(SEEDS.get(who, 5) * 1000 + i)
        t = time.time()
        with torch.inference_mode():
            g = model.generate(input_ids=dtok(desc, return_tensors="pt").input_ids,
                               prompt_input_ids=tokenizer(ln["say"], return_tensors="pt").input_ids)
        a = g.cpu().numpy().squeeze().astype(np.float32)
        sf.write(outd / f"line_{i:02d}.wav", a, sr, subtype="PCM_16")
        rep["lines"].append({"i": i, "who": who, "seconds": round(len(a) / sr, 2), "synth_seconds": round(time.time() - t, 1)})
        print(json.dumps(rep["lines"][-1]), flush=True)
    rep["total_seconds"] = round(time.time() - t0, 1)
    (outd / "voices.json").write_text(json.dumps(rep, indent=2))
    return rep


if __name__ == "__main__":
    print(json.dumps(synth(sys.argv[1], sys.argv[2]), indent=2))
