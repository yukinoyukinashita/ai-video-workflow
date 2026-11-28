"""渲染调度：按镜头编号出 mp4，或出单帧 PNG 供检查。

用法：
  python -m tools.render.run --project "..." --shots SH01 SH02      # 渲染视频
  python -m tools.render.run --project "..." --shots SH01 --preview  # 只出 3 张 PNG
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.render.base import render_shot  # noqa: E402
from tools.render.shots import SHOTS  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", required=True)
    ap.add_argument("--shots", nargs="*", default=None)
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    proj = ROOT / "VideoProjects" / args.project
    data = json.loads((proj / "04_Directing" / "shot_data.json").read_text(encoding="utf-8"))
    shots = {s["id"]: s for s in data["shots"]}
    ids = args.shots or list(shots)

    clips = proj / "06_Production" / "generated_clips"
    prev = proj / "06_Production" / "previews"
    clips.mkdir(parents=True, exist_ok=True)
    prev.mkdir(parents=True, exist_ok=True)

    for sid in ids:
        if sid not in shots:
            print(f"跳过 {sid}：分镜里没有")
            continue
        if sid not in SHOTS:
            print(f"待实现 {sid}")
            continue
        s = shots[sid]
        dur = s["dur"]
        fn = SHOTS[sid](dur)
        if args.preview:
            for i, frac in enumerate((0.15, 0.5, 0.9)):
                t = dur * frac
                img = fn(t)
                p = prev / f"{sid}_{i}.png"
                img.save(p)
            print(f"{sid} 预览 3 帧 → {prev.name}")
            continue
        out = clips / f"{sid}.mp4"
        if out.exists() and not args.force:
            print(f"{sid} 已存在，跳过")
            continue
        t0 = time.time()
        n = render_shot(out, dur, fn)
        print(f"{sid}  {dur:5.1f}s  {n} 帧  {time.time()-t0:5.1f}s")


if __name__ == "__main__":
    main()
