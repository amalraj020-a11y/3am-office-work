"""Stage `subtitles`: English ASS captions (dialogue, era labels, closing line, end card).
Timing comes from the synthesized audio durations, so it is exact; faster-whisper (qa.validate)
independently transcribes the final audio in CI to prove the captions match what is spoken."""
from __future__ import annotations
import json
from ..core import work_dir, load_episode, log

HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0

[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Dev,DejaVu Sans,64,&H00FFFFFF,&H000000FF,&H00301808,&H80000000,1,0,0,0,100,100,0,0,1,5,2,2,70,70,330,1
Style: Bot,DejaVu Sans,64,&H00FFE08A,&H000000FF,&H00301808,&H80000000,1,0,0,0,100,100,0,0,1,5,2,2,70,70,330,1
Style: Label,DejaVu Sans,54,&H0000E0FF,&H000000FF,&H00301808,&H80000000,1,0,0,0,100,100,2,0,1,5,2,8,60,60,250,1
Style: Closing,DejaVu Sans,62,&H00FFFFFF,&H000000FF,&H00301808,&H80000000,1,0,0,0,100,100,0,0,1,6,2,8,80,80,420,1
Style: Title,DejaVu Sans,76,&H00FFFFFF,&H000000FF,&H00E08020,&H80000000,1,0,0,0,100,100,3,0,1,8,3,8,40,40,650,1
Style: Tag,DejaVu Sans,50,&H0040D0FF,&H000000FF,&H00301808,&H80000000,1,1,0,0,100,100,1,0,1,4,2,5,60,60,0,1
Style: Follow,DejaVu Sans,46,&H00FFFFFF,&H000000FF,&H00301808,&H80000000,1,0,0,0,100,100,0,0,1,4,2,5,60,60,0,1
Style: Thought,DejaVu Sans,70,&H00F0F0FF,&H000000FF,&H00502010,&H80000000,1,1,0,0,100,100,0,0,1,6,3,5,80,80,0,1

[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""


def ts(t: float) -> str:
    h, m, s = int(t // 3600), int(t % 3600 // 60), t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def build(ep_id: str) -> str:
    wd = work_dir(ep_id)
    tl = json.loads((wd / "timeline.json").read_text())
    ev = []
    for sc in tl["scenes"]:
        for ln in sc["lines"]:
            if not ln.get("caption"):
                continue
            style = "Thought" if ln.get("style") == "thought" else ("Bot" if ln["who"] == "bot" else "Dev")
            s, e = sc["start"] + ln["start"], sc["start"] + ln["end"] + 0.15
            text = ln["text"].replace("\n", "\\N")
            ev.append(f"Dialogue: 0,{ts(s)},{ts(e)},{style},,0,0,0,,{{\\fad(120,120)}}{text}")
    ep = load_episode(ep_id)
    last = tl["scenes"][-1]
    s8 = last["start"]
    for sc in tl["scenes"]:
        for ln in sc["lines"]:
            if ln.get("label") and sc["id"] == "s06":
                a, b = sc["start"] + ln["start"] - 0.2, sc["start"] + ln["end"] + 0.3
                ev.append(f"Dialogue: 0,{ts(a)},{ts(b)},Label,,0,0,0,,{{\\fad(150,150)}}{ln['label']}")
    cl = ep["end_cards"]
    ev.append(f"Dialogue: 0,{ts(s8 + 3.1)},{ts(s8 + 5.1)},Closing,,0,0,0,,{{\\fad(200,200)}}{cl['closing_line']}")
    t0, t1 = s8 + 5.0, s8 + last["duration"]
    ev.append(f"Dialogue: 1,{ts(t0)},{ts(t1)},Title,,0,0,0,,{{\\q2\\fad(100,0)\\t(0,500,\\fscx110\\fscy110)\\t(500,900,\\fscx100\\fscy100)}}{ep['series'].replace(' ', chr(92) + 'N', 1)}")
    ev.append(f"Dialogue: 1,{ts(t0 + 0.4)},{ts(t1)},Tag,,0,0,0,,{{\\q2\\pos(540,980)\\fad(300,0)}}{ep['tagline']}")
    ev.append(f"Dialogue: 1,{ts(t0 + 0.9)},{ts(t1)},Follow,,0,0,0,,{{\\q2\\pos(540,1090)\\fad(300,0)}}{cl['follow'].replace(': ', ':' + chr(92) + 'N', 1)}")
    (wd / "subtitles.ass").write_text(HEADER + "\n".join(ev) + "\n", encoding="utf-8")
    log(ep_id, "subtitles", f"{len(ev)} caption events")
    return str(wd / "subtitles.ass")
