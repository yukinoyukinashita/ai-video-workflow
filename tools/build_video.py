"""按旁白时长装配成片。

注意：本脚本是 Project_001 专用的历史装配脚本（路径与段落硬编码），不是通用引擎。
新项目的模板渲染合成走 S06R 阶段与独立模块 video_engine（python -m video_engine render）。

流程：分段合成旁白 -> 量出每段时长 -> 按权重分配镜头时长 -> 逐镜生成统一规格片段
-> 拼接 -> 混音 -> 压字幕 -> 输出。

只用 ffmpeg / edge-tts，不依赖其他库。所有路径都在项目内。
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROJ = ROOT / "VideoProjects" / "Project_001_城市里的候鸟"
ASSETS = PROJ / "05_Assets"
GEN = ASSETS / "generated_assets"
VID = ASSETS / "videos" / "generated"
CLIPS = PROJ / "06_Production" / "clips"
AUDIO = PROJ / "06_Production" / "audio"
OUT = PROJ / "09_Final"

FFMPEG = ROOT / "tools" / "bin" / "ffmpeg.exe"
FFPROBE = ROOT / "tools" / "bin" / "ffprobe.exe"
PY = ROOT / ".venv" / "Scripts" / "python.exe"

W, H, FPS = 1920, 1080, 25
VOICE = "zh-CN-YunyangNeural"
RATE = "-10%"
GAP = 1.0  # 每段旁白后的留白

# 段落：旁白 + 该段包含的画面（weight 决定该段内部时长分配）
# narration 为 None 表示无旁白的固定时长段落（片头、片尾）
SECTIONS = [
    {
        "id": "opener",
        "narration": None,
        "fixed": 2.6,
        "shots": [("still", None, 1.0, "zoom_in_slow")],
    },
    {
        "id": "sec1",
        "narration": "撞玻璃的鸟，大多不是撞在最高的楼上。是撞在六七层以下、旁边有树的楼上。",
        "shots": [("clip", VID / "S01-01_glass_pan.mp4", 1.0, "real")],
    },
    {
        "id": "sec2",
        "narration": "鸟不是笨。玻璃把天空和树影复印了一遍，它以为那边还有一片林子，就飞过去了；"
                     "透明的玻璃，看着像能穿过去；太阳一照，反光晃眼，它来不及躲。",
        "shots": [
            ("clip", VID / "S01-02_bird_glass.mp4", 1.0, "real"),
            ("still", GEN / "S01-03_transparent.png", 0.85, "zoom_in"),
            ("still", GEN / "S01-04_overexpose.png", 1.3, "zoom_in_fast"),
        ],
    },
    {
        "id": "sec3",
        "narration": "北京望京有一栋写字楼，三面玻璃围着一片小树林。今年秋天，有人在楼下数了十八天："
                     "四十二只鸟撞上来，三十一只没活下来。其中一只，是国家二级保护动物，红喉歌鸲。",
        "shots": [
            ("still", GEN / "S01-05_c_shape.png", 1.2, "zoom_in"),
            ("still", ASSETS / "images/charts/S01-06_floor_plan/S01-06_floor_plan.png", 0.95, "zoom_in_slow"),
            ("still", GEN / "S01-07_rubythroat.png", 1.0, "zoom_in"),
        ],
    },
    {
        "id": "sec4",
        "narration": "不是只有候鸟。那次调查里，一半左右是城里常住的鸟。"
                     "它们不住在远方，就住在附近，每天都在这些玻璃之间飞。",
        "shots": [
            ("still", GEN / "S01-08_courtyard.png", 1.15, "pan_right"),
            ("still", ASSETS / "images/charts/S01-09_bird_ratio/S01-09_bird_ratio.png", 1.0, "zoom_in_slow"),
        ],
    },
    {
        "id": "sec5",
        "narration": "也不是没办法。给玻璃贴上点阵，点与点之间不超过五厘米，鸟就看得见这堵墙。"
                     "这个月，昆明南站贴上了红嘴鸥，武汉一座桥上，学生手绘了鸟。",
        "shots": [
            ("still", GEN / "S01-10_sticker_hands.png", 0.75, "zoom_in"),
            ("still", GEN / "S01-11a_station.png", 0.62, "pan_left"),
            ("still", GEN / "S01-11b_bridge.png", 0.62, "pan_right"),
        ],
    },
    {
        "id": "sec6",
        "narration": "一扇窗改变不了什么。但是一栋楼、一条街都贴上，鸟飞过的时候，就不用赌运气。",
        "shots": [
            ("still", GEN / "S01-12a_dotglass.png", 0.55, "zoom_in_slow"),
            ("still", GEN / "S01-12b_skyline.png", 1.15, "zoom_out"),
        ],
    },
    {
        "id": "closer",
        "narration": None,
        "fixed": 4.0,
        "shots": [("still", None, 1.0, "zoom_in_slow")],
    },
]

# 字幕：按段落给，段内按字数切行
SUBTITLES = [
    ("sec1", "撞玻璃的鸟，大多不是撞在最高的楼上"),
    ("sec1", "是撞在六七层以下、旁边有树的楼上"),
    ("sec2", "鸟不是笨"),
    ("sec2", "玻璃把天空和树影复印了一遍"),
    ("sec2", "它以为那边还有一片林子，就飞过去了"),
    ("sec2", "透明的玻璃，看着像能穿过去"),
    ("sec2", "太阳一照，反光晃眼，它来不及躲"),
    ("sec3", "北京望京有一栋写字楼，三面玻璃围着一片小树林"),
    ("sec3", "今年秋天，有人在楼下数了十八天"),
    ("sec3", "42 只鸟撞上来，31 只没活下来"),
    ("sec3", "其中一只，是国家二级保护动物，红喉歌鸲"),
    ("sec4", "不是只有候鸟"),
    ("sec4", "那次调查里，一半左右是城里常住的鸟"),
    ("sec4", "它们就住在附近，每天都在这些玻璃之间飞"),
    ("sec5", "也不是没办法"),
    ("sec5", "给玻璃贴上点阵，点与点之间不超过 5 厘米"),
    ("sec5", "这个月，昆明南站贴上了红嘴鸥"),
    ("sec5", "武汉一座桥上，学生手绘了鸟"),
    ("sec6", "一扇窗改变不了什么"),
    ("sec6", "但是一栋楼、一条街都贴上"),
    ("sec6", "鸟飞过的时候，就不用赌运气"),
]


def run(cmd, **kw):
    p = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, **kw)
    if p.returncode != 0:
        raise RuntimeError(f"命令失败: {cmd}\n{p.stderr[-1500:]}")
    return p


def duration(path: Path) -> float:
    p = run([FFPROBE, "-v", "error", "-show_entries", "format=duration",
             "-of", "csv=p=0", path])
    return float(p.stdout.strip())


# ---------------- 1. 旁白 ----------------
def synth_narration():
    AUDIO.mkdir(parents=True, exist_ok=True)
    out = {}
    for sec in SECTIONS:
        if not sec["narration"]:
            continue
        mp3 = AUDIO / f"{sec['id']}_narration.mp3"
        wav = AUDIO / f"{sec['id']}_narration.wav"
        if not mp3.exists():
            run([PY, "-m", "edge_tts", "--voice", VOICE, f"--rate={RATE}",
                 "--text", sec["narration"], "--write-media", mp3])
        if not wav.exists():
            run([FFMPEG, "-v", "error", "-y", "-i", mp3, "-ar", "48000", "-ac", "1", wav])
        out[sec["id"]] = duration(wav)
    return out


# ---------------- 1b. 片头与片尾卡 ----------------
CARDS = GEN / "cards"


def build_cards():
    from PIL import Image, ImageDraw, ImageFont
    CARDS.mkdir(parents=True, exist_ok=True)
    bg, fg, dim, red = "#10161c", "#e8eef3", "#9aa8b4", "#b4553f"

    def card(name, draw_fn):
        p = CARDS / f"{name}.png"
        im = Image.new("RGB", (W, H), bg)
        d = ImageDraw.Draw(im)
        draw_fn(d, im)
        im.save(p)
        return p

    def title(d, im):
        f1 = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 104)
        f2 = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 34)
        t = "一面玻璃的代价"
        w = d.textlength(t, font=f1)
        d.text(((W - w) / 2, H / 2 - 96), t, font=f1, fill=fg)
        s = "城市里的候鸟 · 一条 90 秒的短片"
        w2 = d.textlength(s, font=f2)
        d.text(((W - w2) / 2, H / 2 + 40), s, font=f2, fill=dim)
        d.line([(W / 2 - 90, H / 2 + 106), (W / 2 + 90, H / 2 + 106)], fill=red, width=3)

    def credits(d, im):
        f1 = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 42)
        f2 = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 27)
        lines = [
            "工人日报 2026-11-25",
            "北京交通广播 2026-10-23",
            "全国防鸟撞行动网络调查",
            "画面由 AI 生成与代码绘制，无第三方素材",
        ]
        d.text((200, 250), "资料来源", font=f2, fill=dim)
        y = 316
        for ln in lines:
            d.text((200, y), ln, font=f2, fill=dim)
            y += 48
        tip = "迁徙季的夜里，少开不必要的灯"
        d.text((200, 780), tip, font=f1, fill=fg)
        d.line([(200, 762), (200 + 420, 762)], fill=red, width=3)

    return {"opener": card("opener", title), "closer": card("closer", credits)}


# ---------------- 2. 逐镜生成 ----------------
def motion_filter(kind: str, dur: float, frames: int):
    """返回 (vf 滤镜链)；still 用 zoompan 做推拉，clip 用缩放裁切。"""
    base = (f"scale={W*2}:-2:force_original_aspect_ratio=increase,"
            f"crop={W*2}:{H*2}")
    if kind == "zoom_in":
        z = "1+0.055*on/{n}".format(n=frames)
        return (f"{base},zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
                f":d=1:s={W}x{H}:fps={FPS},format=yuv420p")
    if kind == "zoom_in_slow":
        z = "1+0.03*on/{n}".format(n=frames)
        return (f"{base},zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
                f":d=1:s={W}x{H}:fps={FPS},format=yuv420p")
    if kind == "zoom_in_fast":
        z = "1+0.10*on/{n}".format(n=frames)
        return (f"{base},zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
                f":d=1:s={W}x{H}:fps={FPS},format=yuv420p")
    if kind == "zoom_out":
        z = "1.09-0.055*on/{n}".format(n=frames)
        return (f"{base},zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
                f":d=1:s={W}x{H}:fps={FPS},format=yuv420p")
    if kind == "pan_right":
        return (f"{base},zoompan=z='1.10':x='(iw-iw/zoom)*on/{frames}':y='ih/2-(ih/zoom/2)'"
                f":d=1:s={W}x{H}:fps={FPS},format=yuv420p")
    if kind == "pan_left":
        return (f"{base},zoompan=z='1.10':x='(iw-iw/zoom)*(1-on/{frames})':y='ih/2-(ih/zoom/2)'"
                f":d=1:s={W}x{H}:fps={FPS},format=yuv420p")
    raise ValueError(kind)


def build_shot(idx: int, kind: str, src: Path, motion: str, dur: float) -> Path:
    CLIPS.mkdir(parents=True, exist_ok=True)
    dst = CLIPS / f"{idx:02d}.mp4"
    if dst.exists():
        dst.unlink()
    frames = max(2, int(round(dur * FPS)))
    # 统一编码参数，便于无损拼接
    common = ["-c:v", "libx264", "-preset", "medium", "-crf", "17",
              "-pix_fmt", "yuv420p", "-r", str(FPS), "-an",
              "-g", str(FPS * 2), "-keyint_min", str(FPS * 2), "-sc_threshold", "0"]
    if kind == "still":
        vf = motion_filter(motion, dur, frames)
        run([FFMPEG, "-v", "error", "-y", "-loop", "1", "-framerate", str(FPS),
             "-i", src, "-frames:v", str(frames), "-vf", vf, *common, dst])
    else:
        real = duration(src)
        speed = dur / real
        # 需要拉长就用慢放（最多 1.9 倍），否则裁到目标时长
        if speed > 1.0:
            speed = min(speed, 1.9)
            pts = f"setpts={speed:.4f}*PTS"
        else:
            pts = "setpts=PTS"
        vf = (f"{pts},{base_scale()},trim=duration={dur:.3f},"
              f"fps={FPS},tpad=stop_mode=clone:stop_duration=2,trim=duration={dur:.3f},"
              f"format=yuv420p")
        run([FFMPEG, "-v", "error", "-y", "-i", src, "-vf", vf, *common, dst])
    got = duration(dst)
    print(f"  {dst.name}  {kind:5s} {motion:12s} 目标 {dur:5.2f}s  实际 {got:5.2f}s")
    return dst


def base_scale():
    return (f"scale={W}:{H}:force_original_aspect_ratio=increase,"
            f"crop={W}:{H},setsar=1")


# ---------------- 3. 字幕 ----------------
def ass_time(t: float) -> str:
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = t % 60
    return f"{h:d}:{m:02d}:{s:05.2f}"


def build_ass(starts: dict, sec_durs: dict) -> Path:
    lines = []
    for sec_id, dur in sec_durs.items():
        items = [t for sid, t in SUBTITLES if sid == sec_id]
        if not items:
            continue
        total = sum(len(re.sub(r"\s", "", t)) for t in items)
        t0 = starts[sec_id]
        for text in items:
            share = len(re.sub(r"\s", "", text)) / total
            d = max(1.0, dur * share)
            lines.append((t0, t0 + d, text))
            t0 += d
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, BackColour, Bold, Italic, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Main,Microsoft YaHei,54,&H00F3EEE8,&H00F3EEE8,&H00101010,0,0,1,3.2,0,2,120,120,86,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    halo = r"{\bord16\blur9\1c&H000000&\3c&H000000&\alpha&H55&\shad0}"
    body = "\n".join(
        f"Dialogue: 0,{ass_time(a)},{ass_time(b)},Main,,0,0,0,,{halo}{txt}\n"
        f"Dialogue: 1,{ass_time(a)},{ass_time(b)},Main,,0,0,0,,{txt}"
        for a, b, txt in lines
    )
    p = PROJ / "07_PostProduction" / "subtitles.ass"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(header + body + "\n", encoding="utf-8-sig")
    return p


def build_bed(total: float) -> Path:
    """合成一条很轻的环境底色：两个低频正弦 + 低通噪声。

    不涉及任何第三方音乐版权，音量压在旁白之下，只用来填掉死寂。
    """
    out = PROJ / "07_PostProduction" / "bed.wav"
    out.parent.mkdir(parents=True, exist_ok=True)
    fade_out_st = max(0.0, total - 6.0)
    filt = (
        f"[0:a]volume=0.10,lowpass=f=180[a0];"
        f"[1:a]volume=0.07,lowpass=f=240[a1];"
        f"[2:a]volume=0.035,lowpass=f=900[a2];"
        f"[a0][a1][a2]amix=inputs=3:normalize=0,"
        f"tremolo=f=0.1:d=0.35,"
        f"afade=t=in:st=0:d=5,afade=t=out:st={fade_out_st:.2f}:d=6,"
        f"volume=0.55[abed]"
    )
    run([FFMPEG, "-v", "error", "-y",
         "-f", "lavfi", "-i", f"sine=frequency=110:sample_rate=48000:duration={total:.2f}",
         "-f", "lavfi", "-i", f"sine=frequency=164.81:sample_rate=48000:duration={total:.2f}",
         "-f", "lavfi", "-i", f"anoisesrc=color=pink:sample_rate=48000:duration={total:.2f}",
         "-filter_complex", filt, "-map", "[abed]", "-ar", "48000", "-ac", "2",
         out])
    return out


# ---------------- 4. 拼接与混音 ----------------
def main():
    print("1) 合成旁白 …")
    nar = synth_narration()
    for k, v in nar.items():
        print(f"   {k}: {v:.2f}s")

    sec_durs = {}
    for sec in SECTIONS:
        if sec["narration"]:
            sec_durs[sec["id"]] = nar[sec["id"]] + GAP
        else:
            sec_durs[sec["id"]] = sec["fixed"]
    starts = {}
    acc = 0.0
    for sec in SECTIONS:
        starts[sec["id"]] = acc
        acc += sec_durs[sec["id"]]
    total = acc
    print(f"\n成片预计 {total:.1f}s")

    if os.environ.get("VF_SKIP_PICTURE"):
        print("\n2-3) 复用已有的画面（picture_lock.mp4），只重做声音与字幕 …")
        silent = PROJ / "07_PostProduction" / "picture_lock.mp4"
        print(f"   画面总长 {duration(silent):.2f}s")
    else:
        print("\n2) 生成片头片尾与镜头 …")
        cards = build_cards()
        idx = 0
        files = []
        for sec in SECTIONS:
            d = sec_durs[sec["id"]]
            weights = [s[2] for s in sec["shots"]]
            wsum = sum(weights)
            # 保持整段时长精确：最后一个镜头吃掉误差
            used = 0.0
            for i, (kind, src, w, motion) in enumerate(sec["shots"]):
                idx += 1
                if src is None:
                    src = cards[sec["id"]]
                if i == len(sec["shots"]) - 1:
                    sd = d - used
                else:
                    sd = round(d * w / wsum, 3)
                    used += sd
                files.append(build_shot(idx, kind, Path(src), motion, sd))

        print("\n3) 拼接 …")
        lst = CLIPS / "concat.txt"
        lst.write_text("\n".join(f"file '{f.as_posix()}'" for f in files), encoding="utf-8")
        silent = PROJ / "07_PostProduction" / "picture_lock.mp4"
        silent.parent.mkdir(parents=True, exist_ok=True)
        run([FFMPEG, "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst,
             "-c", "copy", silent])
        print(f"   画面总长 {duration(silent):.2f}s  ->  {silent.name}")

    mix_audio = PROJ / "07_PostProduction" / "mix_final.wav"
    if os.environ.get("VF_SKIP_AUDIO") and mix_audio.exists():
        print("\n4-4b) 复用已有终混（mix_final.wav），只重压字幕 …")
    else:
        print("\n4) 混音 …")
        inputs = []
        filters = []
        narr_sections = [s for s in SECTIONS if s["narration"]]
        for i, sec in enumerate(narr_sections):
            wav = AUDIO / f"{sec['id']}_narration.wav"
            inputs += ["-i", wav]
            ms = int(starts[sec["id"]] * 1000)
            filters.append(f"[{i}:a]adelay={ms}|{ms},volume=1.0[a{i}]")
        mix = "".join(f"[a{i}]" for i in range(len(narr_sections)))
        filters.append(f"{mix}amix=inputs={len(narr_sections)}:normalize=0,"
                       f"loudnorm=I=-16:TP=-1.5:LRA=11[aout]")
        narration_wav = PROJ / "07_PostProduction" / "narration_mix.wav"
        run([FFMPEG, "-v", "error", "-y", *inputs, "-filter_complex", ";".join(filters),
             "-map", "[aout]", "-ar", "48000", "-ac", "2", narration_wav])
        print(f"   旁白轨 {duration(narration_wav):.2f}s  ->  {narration_wav.name}")

        print("\n4b) 环境底色与配乐 …")
        bed = build_bed(total)
        music_bed = ASSETS / "audio" / "music" / "music_bed.wav"
        if music_bed.exists():
            music = music_bed
            print(f"   配乐：{music.name}（外部曲库，已裁剪到全片长并压到 -29 LUFS）")
        else:
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            from make_music import build as build_music

            music = build_music(total)
            print("   配乐：程序合成（没找到 music_bed.wav）")
        # 旁白先补静音到全长，否则侧链会把配乐一起截短，片尾就没声了
        run([FFMPEG, "-v", "error", "-y", "-i", narration_wav, "-i", bed, "-i", music,
             "-filter_complex",
             f"[0:a]apad=whole_dur={total:.3f}[nar];"
             "[1:a]volume=0.30[bed];"
             "[2:a]volume=1.0[mus];"
             "[bed][mus]amix=inputs=2:normalize=0[m];"
             "[m][nar]sidechaincompress=threshold=0.02:ratio=6:attack=25:release=650[duck];"
             "[nar][duck]amix=inputs=2:normalize=0,alimiter=limit=0.95[aout2]",
             "-map", "[aout2]", "-ar", "48000", "-ac", "2", mix_audio])
        print(f"   终混 {duration(mix_audio):.2f}s  ->  {mix_audio.name}")

    print("\n5) 压字幕并导出 …")
    ass = build_ass(starts, {k: v - 0.25 for k, v in sec_durs.items()})
    OUT.mkdir(parents=True, exist_ok=True)
    final = OUT / f"一面玻璃的代价_{os.environ.get('VF_VERSION', 'v02')}.mp4"
    vf = (f"ass={ass.name},fade=t=in:st=0:d=0.7,"
          f"fade=t=out:st={max(0.0, total - 1.0):.2f}:d=1.0")
    run([FFMPEG, "-v", "error", "-y", "-i", silent, "-i", mix_audio,
         "-vf", vf, "-map", "0:v", "-map", "1:a",
         "-c:v", "libx264", "-preset", "slow", "-crf", "19", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "192k", "-af", "apad", "-t", f"{total:.2f}",
         "-movflags", "+faststart", final], cwd=ass.parent)
    print(f"\n完成：{final}  {duration(final):.2f}s  {final.stat().st_size/1048576:.1f}MB")


if __name__ == "__main__":
    main()
