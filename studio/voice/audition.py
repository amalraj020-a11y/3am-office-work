"""Voice audition: render the same lines with several Indic Parler-TTS speaker descriptions.
    python -m studio.voice.audition voice-tests/arun.json voice-tests/arun"""
from __future__ import annotations
import json, os, sys, time
from pathlib import Path


def main(cfg_path, out):
    import numpy as np, soundfile as sf, torch
    from parler_tts import ParlerTTSForConditionalGeneration
    from transformers import AutoTokenizer
    from .indicparler_tts import MODEL
    tok = os.environ.get("HF_TOKEN")
    cfg = json.loads(Path(cfg_path).read_text()); outd = Path(out); outd.mkdir(parents=True, exist_ok=True)
    model = ParlerTTSForConditionalGeneration.from_pretrained(MODEL, token=tok)
    tz = AutoTokenizer.from_pretrained(MODEL, token=tok); dz = AutoTokenizer.from_pretrained(model.config.text_encoder._name_or_path, token=tok)
    sr = model.config.sampling_rate; rep = {}
    for key, desc in cfg["variants"].items():
        for i, text in enumerate(cfg["lines"]):
            torch.manual_seed(23000 + i)
            t = time.time()
            with torch.inference_mode():
                g = model.generate(input_ids=dz(desc, return_tensors="pt").input_ids, prompt_input_ids=tz(text, return_tensors="pt").input_ids)
            a = g.cpu().numpy().squeeze().astype(np.float32)
            sf.write(outd / f"{key}_{i}.wav", a, sr, subtype="PCM_16")
            rep[f"{key}_{i}"] = {"seconds": round(len(a) / sr, 2), "synth": round(time.time() - t, 1)}
            print(key, i, rep[f"{key}_{i}"], flush=True)
    (outd / "audition.json").write_text(json.dumps({"variants": cfg["variants"], "results": rep}, indent=2))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
