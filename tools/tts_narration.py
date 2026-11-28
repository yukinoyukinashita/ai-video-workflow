"""[LEGACY / PROJECT_001 ONLY] 按固定镜头台词合成旁白。

这是 Project_001 的历史手工分段脚本，保留用于复现旧项目；不要用于新项目。
新项目统一使用通用的 tools/tts_voice.py（支持脚本解析、词级时间戳、断点续跑）。

免 Key、免费（Edge 浏览器朗读接口）。只做草稿配音；成片若发布，音色授权另行确认。

用法：
  .venv/Scripts/python.exe tools/tts_narration.py            # 读默认分段表
  .venv/Scripts/python.exe tools/tts_narration.py --voice zh-CN-YunxiNeural --rate -8%
输出：
  <项目>/05_Assets/audio/narration/S01-xx_narration.mp3
  <项目>/07_PostProduction/narration_timing.json   （每段秒数，供剪辑对齐）
"""

import argparse
import asyncio
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FFPROBE = ROOT / "tools" / "bin" / "ffprobe.exe"
PROJECT = ROOT / "VideoProjects" / "Project_001_城市里的候鸟"
OUT_AUDIO = PROJECT / "05_Assets" / "audio" / "narration"
OUT_TIMING = PROJECT / "07_PostProduction" / "narration_timing.json"

# 旁白分段：键是镜头编号，值是要读的文字（与 03_Script/script_final.md 一致）
SEGMENTS = [
    ("S01-01", "撞玻璃的鸟，大多不是撞在最高的楼上。是撞在六七层以下、旁边有树的楼上。"),
    ("S01-02", "鸟不是笨。玻璃把天空和树影复印了一遍，它以为那边还有一片林子，就飞过去了；"),
    ("S01-03", "透明的玻璃，看着像能穿过去；"),
    ("S01-04", "太阳一照，反光晃眼，它来不及躲。"),
    ("S01-05", "北京望京有一栋写字楼，三面玻璃围着一片小树林。"),
    ("S01-06", "今年秋天，有人在楼下数了十八天：四十二只鸟撞上来，三十一只没活下来。"),
    ("S01-07", "其中一只，是国家二级保护动物，红喉歌鸲。"),
    ("S01-08", "不是只有候鸟。那次调查里，一半左右是城里常住的鸟。它们不住在远方，就住在附近，每天都在这些玻璃之间飞。"),
    ("S01-10", "也不是没办法。给玻璃贴上点阵，点与点之间不超过五厘米，鸟就看得见这堵墙。"),
    ("S01-11", "这个月，昆明南站贴上了红嘴鸥，武汉一座桥上，学生手绘了鸟。"),
    ("S01-12", "一扇窗改变不了什么。但是一栋楼、一条街都贴上，鸟飞过的时候，就不用赌运气。"),
]


def duration_of(path):
    out = subprocess.run(
        [str(FFPROBE), "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=True,
    )
    return round(float(out.stdout.strip()), 2)


async def synth(text, voice, rate, path):
    import edge_tts
    communicate = edge_tts.Communicate(text, voice, rate=rate)
    await communicate.save(str(path))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--voice", default="zh-CN-YunyangNeural")
    p.add_argument("--rate", default="-6%", help="语速，如 -6% 或 +0%")
    p.add_argument("--only", nargs="*", help="只合成这些镜头编号")
    args = p.parse_args()

    OUT_AUDIO.mkdir(parents=True, exist_ok=True)
    OUT_TIMING.parent.mkdir(parents=True, exist_ok=True)
    timing = {"voice": args.voice, "rate": args.rate, "segments": []}
    total = 0.0
    for seg_id, text in SEGMENTS:
        if args.only and seg_id not in args.only:
            continue
        path = OUT_AUDIO / f"{seg_id}_narration.mp3"
        asyncio.run(synth(text, args.voice, args.rate, path))
        secs = duration_of(path)
        total += secs
        timing["segments"].append({"shot": seg_id, "text": text, "file": str(path.relative_to(ROOT)).replace("\\", "/"),
                                  "seconds": secs, "chars": len(text)})
        print(f"{seg_id}  {secs:5.2f}s  {len(text)} 字  {path.name}")
    timing["total_seconds"] = round(total, 2)
    OUT_TIMING.write_text(json.dumps(timing, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"合计 {total:.1f} 秒 → {OUT_TIMING}")


if __name__ == "__main__":
    sys.exit(main())
