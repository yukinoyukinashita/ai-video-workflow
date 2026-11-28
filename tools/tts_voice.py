"""按段落合成旁白，并记录词级时间戳（供字幕与镜头对齐）。

只读 03_Script/script_final.md 里的正文台词；`【画面：...】`、标题、引用块、表格一律跳过。

用法：
  .venv/Scripts/python.exe tools/tts_voice.py --project "Project_002_Transformer架构的原理与应用"
  .venv/Scripts/python.exe tools/tts_voice.py --project "..." --voice zh-CN-YunxiNeural --rate +10%

输出：
  <项目>/05_Assets/audio/narration/seg_01.mp3 ...
  <项目>/07_PostProduction/narration_timing.json
     { voice, rate, segments: [{seg, title, text, file, start, seconds, words:[{text,start,end}]}], total_seconds }
"""
import argparse
import asyncio
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FFPROBE = ROOT / "tools" / "bin" / "ffprobe.exe"

SKIP_PREFIX = ("#", ">", "|", "---", "**【", "【", "```")
TICKS = 10_000_000  # edge-tts 的时间单位是 100 纳秒


def load_segments(script_path):
    """把 script_final.md 拆成 [{title, text}]，按 `## 段落` 分块。"""
    raw = script_path.read_text(encoding="utf-8")
    blocks = re.split(r"^##\s+", raw, flags=re.M)
    out = []
    for b in blocks:
        lines = b.split("\n")
        title = lines[0].strip()
        if not title.startswith("段落"):
            continue
        body = []
        for ln in lines[1:]:
            s = ln.strip()
            if not s or s.startswith(SKIP_PREFIX):
                continue
            body.append(s)
        if body:
            out.append({"title": title, "text": "\n".join(body)})
    return out


def clean_for_tts(text):
    """合成用文本：去换行连成段，去掉 markdown 加粗符号。"""
    t = text.replace("**", "").replace("\n", "")
    t = re.sub(r"\s{2,}", " ", t)
    return t.strip()


async def synth(text, voice, rate, path):
    import edge_tts

    words = []
    comm = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary")
    with open(path, "wb") as f:
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                st = chunk["offset"] / TICKS
                words.append({
                    "text": chunk["text"],
                    "start": round(st, 3),
                    "end": round(st + chunk["duration"] / TICKS, 3),
                })
    return words


def duration_of(path):
    out = subprocess.run(
        [str(FFPROBE), "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=True,
    )
    return round(float(out.stdout.strip()), 2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", required=True)
    ap.add_argument("--voice", default="zh-CN-YunxiNeural")
    ap.add_argument("--rate", default="+10%")
    ap.add_argument("--script", default="03_Script/script_final.md")
    ap.add_argument("--only", nargs="*", help="只合成这些段号，如 3 4")
    args = ap.parse_args()

    proj = ROOT / "VideoProjects" / args.project
    segs = load_segments(proj / args.script)
    audio_dir = proj / "05_Assets" / "audio" / "narration"
    audio_dir.mkdir(parents=True, exist_ok=True)
    timing_path = proj / "07_PostProduction" / "narration_timing.json"
    timing_path.parent.mkdir(parents=True, exist_ok=True)

    result = {"voice": args.voice, "rate": args.rate, "segments": []}
    total = 0.0
    for i, seg in enumerate(segs, 1):
        if args.only and str(i) not in args.only:
            continue
        text = clean_for_tts(seg["text"])
        mp3 = audio_dir / f"seg_{i:02d}.mp3"
        words = asyncio.run(synth(text, args.voice, args.rate, mp3))
        secs = duration_of(mp3)
        result["segments"].append({
            "seg": i,
            "title": seg["title"],
            "text": seg["text"],
            "chars": len(re.sub(r"\s", "", text)),
            "file": str(mp3.relative_to(ROOT)).replace("\\", "/"),
            "start": round(total, 2),
            "seconds": secs,
            "words": words,
        })
        total += secs
        print(f"seg_{i:02d}  {secs:6.2f}s  {len(text):4d} 字符  {seg['title'][:24]}")

    result["total_seconds"] = round(total, 2)
    timing_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    m, s = divmod(int(round(total)), 60)
    print(f"\n合计 {total:.1f} 秒 = {m}:{s:02d}")
    print(f"语速：{args.voice} {args.rate}")
    print(f"→ {timing_path}")


if __name__ == "__main__":
    main()
