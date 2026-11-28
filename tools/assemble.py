"""装配成片：拼接镜头 -> 合旁白 -> 配乐 -> 压字幕 -> 导出。

用法：
  .venv/Scripts/python.exe tools/assemble.py --project "..." --version v01
  .venv/Scripts/python.exe tools/assemble.py --project "..." --version v02 --skip-picture
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from tools.tts_voice import duration_of, ffmpeg_executable, resolve_project

FFMPEG = ffmpeg_executable()

ASS_HEAD = """[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Main,Microsoft YaHei,46,&H00FFFFFF,&H00FFFFFF,&H00000000,&H78000000,0,0,0,0,100,100,0.5,0,1,4,3,2,120,120,68,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def run(cmd, cwd=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stdout[-3000:])
        print(r.stderr[-3000:])
        raise SystemExit(f"命令失败：{cmd[0]}")


def dur_of(p: Path):
    return duration_of(p, FFMPEG)


def ass_time(sec: float):
    h = int(sec // 3600)
    m = int(sec % 3600 // 60)
    s = sec % 60
    return f"{h}:{m:02d}:{s:05.2f}"


PUNCT_END = "。？！"
PUNCT_MID = "，、；："
SKIP = set("，。、；：？！「」『』（）《》〈〉…—\"'\u201c\u201d\n\t ")


def build_ass(timing, out_path: Path):
    """按脚本文本断句：用词级时间戳给每个字定位，标点保留在字幕里。"""
    lines = []
    for seg in timing["segments"]:
        off = seg["start"]
        raw = seg["text"].replace("**", "").replace("\n", "")
        # 把词级时间戳摊成逐字时间
        chars = []
        for w in seg["words"]:
            t = w["text"]
            n = max(1, len(t))
            step = (w["end"] - w["start"]) / n
            for i, ch in enumerate(t):
                chars.append((ch, off + w["start"] + i * step, off + w["start"] + (i + 1) * step))
        times, j = [], 0
        for ch in raw:
            if ch in SKIP:
                times.append(None)
                continue
            if j < len(chars) and chars[j][0] == ch:
                times.append((chars[j][1], chars[j][2]))
                j += 1
                continue
            # 往前找最多 8 个，找不到就留空但不推进指针（避免一处错位毁掉整段）
            k = j
            hit = -1
            while k < min(j + 8, len(chars)):
                if chars[k][0] == ch:
                    hit = k
                    break
                k += 1
            if hit >= 0:
                times.append((chars[hit][1], chars[hit][2]))
                j = hit + 1
            else:
                times.append(None)

        cur = []
        groups = []
        for idx, ch in enumerate(raw):
            cur.append(idx)
            n = sum(1 for i in cur if raw[i] not in SKIP)
            nxt = raw[idx + 1] if idx + 1 < len(raw) else ""
            in_word = nxt.isascii() and nxt.isalpha()
            if ch in PUNCT_END or (ch in PUNCT_MID and n >= 8) or (n >= 14 and not in_word):
                groups.append(cur)
                cur = []
        if cur:
            groups.append(cur)

        for g in groups:
            ts = [times[i] for i in g if times[i]]
            if not ts:
                continue
            txt = "".join(raw[i] for i in g).strip("，、；： ")
            if not txt:
                continue
            lines.append((ts[0][0], ts[-1][1], txt))

    body = []
    for i, (st, en, txt) in enumerate(lines):
        if i + 1 < len(lines):
            en = min(en + 0.30, lines[i + 1][0] - 0.03)
        en = max(en, st + 0.55)
        txt = txt.replace("{", "(").replace("}", ")")
        body.append(f"Dialogue: 0,{ass_time(st)},{ass_time(en)},Main,,0,0,0,,{txt}")
    out_path.write_text(ASS_HEAD + "\n".join(body) + "\n", encoding="utf-8")
    return len(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", required=True)
    ap.add_argument("--version", default="v01")
    ap.add_argument("--music", type=float, default=0.20)
    ap.add_argument("--skip-picture", action="store_true")
    ap.add_argument("--overwrite", action="store_true", help="显式覆盖已存在的中间文件和成片")
    args = ap.parse_args()

    proj = resolve_project(args.project)
    data = json.loads((proj / "04_Directing" / "shot_data.json").read_text(encoding="utf-8"))
    timing = json.loads((proj / "07_PostProduction" / "narration_timing.json").read_text(encoding="utf-8"))
    clips_dir = proj / "06_Production" / "generated_clips"
    post = proj / "07_PostProduction"
    final = proj / "09_Final"
    post.mkdir(parents=True, exist_ok=True)
    final.mkdir(parents=True, exist_ok=True)

    planned_outputs = [post / "narration_mix.wav", post / "subtitles.ass",
                       final / f"{args.version}_nosub.mp4", final / f"{args.version}.mp4"]
    if not args.skip_picture:
        planned_outputs.extend([post / "picture_lock.mp4", post / "concat_video.txt"])
    if not args.overwrite:
        existing = [str(path) for path in planned_outputs if path.exists()]
        if existing:
            raise SystemExit(
                "为避免覆盖已有文件，已停止。请更换 --version，或备份后显式使用 --overwrite："
                + ", ".join(existing)
            )

    # 1) 按分镜顺序拼接画面
    pic = post / "picture_lock.mp4"
    if not args.skip_picture:
        missing = [s["id"] for s in data["shots"] if not (clips_dir / f"{s['id']}.mp4").exists()]
        if missing:
            raise SystemExit(f"缺镜头片段：{', '.join(missing)}")
        lst = post / "concat_video.txt"
        lst.write_text("\n".join(f"file '{(clips_dir / (s['id'] + '.mp4')).as_posix()}'"
                                 for s in data["shots"]), encoding="utf-8")
        run([str(FFMPEG), ("-y" if args.overwrite else "-n"), "-f", "concat", "-safe", "0", "-i", str(lst),
             "-c", "copy", str(pic)])
        print(f"画面拼接完成 {dur_of(pic):.2f}s")

    # 2) 拼旁白
    narr = post / "narration_mix.wav"
    segs = [ROOT / s["file"] for s in timing["segments"]]
    inputs = []
    for f in segs:
        inputs += ["-i", str(f)]
    fc = "".join(f"[{i}:a]" for i in range(len(segs))) + f"concat=n={len(segs)}:v=0:a=1[o]"
    run([str(FFMPEG), ("-y" if args.overwrite else "-n"), *inputs, "-filter_complex", fc, "-map", "[o]",
         "-ar", "48000", "-ac", "2", str(narr)])
    print(f"旁白拼接完成 {dur_of(narr):.2f}s")

    # 3) 配乐
    music = proj / "05_Assets" / "audio" / "music" / "ambient_bed.wav"
    total = dur_of(pic)
    if not music.exists():
        sys.path.insert(0, str(ROOT))
        from tools.make_music import build
        build(total + 2, music)
        print("配乐已合成")

    # 4) 字幕
    ass_path = post / "subtitles.ass"
    n = build_ass(timing, ass_path)
    print(f"字幕 {n} 行")

    # 5) 合成（带字幕 + 无字幕母版）
    m = args.music
    base = ["-i", str(pic), "-i", str(narr), "-i", str(music)]
    fc = f"[2:a]volume={m}[m];[1:a][m]amix=inputs=2:duration=first:dropout_transition=0[a]"
    common = ["-map", "0:v", "-map", "[a]", "-c:v", "libx264", "-preset", "medium",
              "-crf", "19", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest"]

    nosub = final / f"{args.version}_nosub.mp4"
    run([str(FFMPEG), ("-y" if args.overwrite else "-n"), *base, "-filter_complex", fc, *common, str(nosub)], cwd=str(post))
    print(f"无字幕母版：{nosub.name}  {dur_of(nosub):.2f}s")

    out = final / f"{args.version}.mp4"
    run([str(FFMPEG), ("-y" if args.overwrite else "-n"), *base, "-filter_complex", fc, *common,
         "-vf", "ass=subtitles.ass", str(out)], cwd=str(post))
    print(f"字幕版：{out.name}  {dur_of(out):.2f}s")


if __name__ == "__main__":
    main()
