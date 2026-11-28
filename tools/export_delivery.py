"""按 G03 规程导出交付包。

产出（都在 09_Final/ 下）：
  - 成片（build_video.py 已出）
  - 无字幕母版
  - SRT 字幕
  - 封面候选 3 张
  - 素材清单.md（从 asset_registry.json 导出）
  - 交付说明.md（时长/画幅/响度/版本差异）
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROJ = ROOT / "VideoProjects" / "Project_001_城市里的候鸟"
OUT = PROJ / "09_Final"
POST = PROJ / "07_PostProduction"
FFMPEG = ROOT / "tools" / "bin" / "ffmpeg.exe"
FFPROBE = ROOT / "tools" / "bin" / "ffprobe.exe"

VERSION = sys.argv[1] if len(sys.argv) > 1 else "v02"
FINAL = OUT / f"一面玻璃的代价_{VERSION}.mp4"


def run(cmd, **kw):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", **kw)
    if r.returncode != 0:
        raise SystemExit(f"命令失败：{cmd}\n{r.stderr[-1500:]}")
    return r.stdout


# ---------- 1. ASS -> SRT ----------
def ass_to_srt(ass: Path, srt: Path) -> int:
    lines = ass.read_text(encoding="utf-8-sig").splitlines()
    events = []
    for ln in lines:
        if not ln.startswith("Dialogue:"):
            continue
        parts = ln.split(",", 9)
        if len(parts) < 10:
            continue
        start, end, text = parts[1].strip(), parts[2].strip(), parts[9]
        if text.lstrip().startswith("{"):   # 光晕层，不是正文
            continue
        text = re.sub(r"\{[^}]*\}", "", text).strip()
        events.append((start, end, text))

    def to_srt_time(t: str) -> str:
        h, m, s = t.split(":")
        ms = round(float(s) * 1000)
        return f"{int(h):02d}:{int(m):02d}:{ms // 1000:02d},{ms % 1000:03d}"

    out = []
    for i, (a, b, txt) in enumerate(events, 1):
        out.append(f"{i}\n{to_srt_time(a)} --> {to_srt_time(b)}\n{txt}\n")
    srt.write_text("\n".join(out), encoding="utf-8-sig")
    return len(events)


# ---------- 2. 无字幕母版 ----------
def build_master() -> Path:
    picture = POST / "picture_lock.mp4"
    audio = POST / "mix_final.wav"
    master = OUT / f"一面玻璃的代价_{VERSION}_无字幕.mp4"
    run([FFMPEG, "-v", "error", "-y", "-i", picture, "-i", audio,
         "-map", "0:v", "-map", "1:a",
         "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", master])
    return master


# ---------- 3. 封面候选 ----------
COVER_AT = [3.4, 42.5, 75.5]


def covers(src: Path) -> list[Path]:
    d = OUT / "covers"
    d.mkdir(parents=True, exist_ok=True)
    made = []
    for i, t in enumerate(COVER_AT, 1):
        p = d / f"cover_{i:02d}.png"
        run([FFMPEG, "-v", "error", "-y", "-ss", f"{t}", "-i", src,
             "-frames:v", "1", "-q:v", "2", p])
        made.append(p)
    return made


# ---------- 4. 素材清单 ----------
LIC = {
    "cc0": "CC0 / 公共领域，可商用",
    "cc_by": "CC BY，需署名",
    "internal_only": "仅内部学习参考，不二次分发",
    "own": "自制，版权归本项目",
    "unknown": "未知，未核实",
    "permitted": "符合许可条件（须署名/限用途，见备注）",
    "cleared": "已核实，可用",
}


def asset_list() -> Path:
    reg = json.loads((PROJ / "05_Assets" / "asset_registry.json").read_text(encoding="utf-8"))
    rows = ["# 素材清单", "",
            f"项目：{reg.get('project', '')}　台账更新时间：{reg.get('updated_at', '')}", "",
            "| 编号 | 类型 | 文件 | 来源/作者 | 授权状态 | 用在哪 | 备注 |",
            "| --- | --- | --- | --- | --- | --- | --- |"]
    for a in reg["assets"]:
        src = a.get("source") or {}
        lic = (a.get("license") or {}).get("status", "unknown")
        rows.append("| {id} | {t} | `{f}` | {s} | {lic} | {u} | {n} |".format(
            id=a.get("id", ""), t=a.get("type", ""), f=a.get("file", ""),
            s=(src.get("author") or src.get("name") or "项目自制"),
            lic=LIC.get(lic, lic),
            u="、".join(a.get("used_in_shots") or []) or "-",
            n=(a.get("note") or "").replace("|", "/")[:60],
        ))
    rows += ["", "## 授权说明", "", reg.get("usage_note", "").strip() or "（无）", ""]
    p = OUT / "素材清单.md"
    p.write_text("\n".join(rows), encoding="utf-8")
    return p


# ---------- 5. 交付说明 ----------
def probe(p: Path) -> dict:
    js = run([FFPROBE, "-v", "error", "-print_format", "json",
              "-show_format", "-show_streams", p])
    d = json.loads(js)
    v = next(s for s in d["streams"] if s["codec_type"] == "video")
    a = next(s for s in d["streams"] if s["codec_type"] == "audio")
    return {
        "dur": float(d["format"]["duration"]),
        "size": int(d["format"]["size"]),
        "w": v["width"], "h": v["height"], "fps": v["r_frame_rate"].replace("/1", ""),
        "vcodec": v["codec_name"], "acodec": a["codec_name"],
        "sr": a["sample_rate"],
    }


def loudness(p: Path) -> str:
    r = subprocess.run([str(FFMPEG), "-hide_banner", "-i", str(p), "-af", "ebur128",
                        "-f", "null", "-"], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    m = re.search(r"Integrated loudness:\s*\n\s+I:\s+(-?[\d.]+) LUFS", r.stderr)
    return f"{m.group(1)} LUFS" if m else "未测出"


def doc(master: Path, n_sub: int) -> Path:
    i = probe(FINAL)
    short = FINAL.name
    lines = [
        "# 交付说明", "",
        f"版本：{VERSION}（v01 保留在 `09_Final/一面玻璃的代价_v01.mp4`；"
        "v02 是完全干净授权的备用版）", "",
        "## 文件", "",
        f"| 文件 | 说明 |", "| --- | --- |",
        f"| `{short}` | 主交付：带字幕，配乐 Kai Engel《December》（CC BY-NC） |",
        f"| `{master.name}` | 无字幕母版，便于换语言或平台二次压字幕 |",
        "| `一面玻璃的代价_v02.mp4` | 备用版：配乐为程序合成，授权完全干净，可商用 |",
        f"| `subtitles.srt` | 字幕文件，{n_sub} 条 |",
        "| `covers/cover_01..03.png` | 封面候选 3 张（无字幕母版原帧，可再压标题） |",
        "| `素材清单.md` | 用了什么、从哪来、授权状态 |", "",
        "## 规格", "",
        f"- 时长：{i['dur']:.2f} 秒",
        f"- 画幅：{i['w']}×{i['h']}（16:9）",
        f"- 帧率：{i['fps']}　编码：{i['vcodec']} / {i['acodec']} {i['sr']}Hz",
        f"- 响度：{loudness(FINAL)}（旁白为准，配乐自动压低）",
        f"- 体积：{i['size'] / 1048576:.1f} MB", "",
        "## 这一版改了什么", "",
        "- 修掉 S01-07 左上角那团白色雾状生成瑕疵（背景扩散回填，看不出补丁）。",
        "- S01-12a 点阵贴纸改为近景裁切并提对比，能看出是玻璃上的白点。",
        "- 新增配乐，旁白出现时自动压低。", "",
        "## 配乐授权（重要）", "",
        "- 主交付用的是 Kai Engel《December》，许可 CC BY-NC 3.0：可以免费用、必须署名、不能商用。"
        "适合学习、交流、非营利发布。",
        "- 署名写法：Music: \"December\" by Kai Engel, CC BY-NC 3.0, via Jamendo / archive.org。"
        "发到平台时把这句话放进简介或片尾说明。",
        "- 如果要商用、开分成或接商单，换 `一面玻璃的代价_v02.mp4`，它的配乐是程序合成的，"
        "没有任何第三方权利。", "",
        "## 还没做", "",
        "- 竖屏版（1080×1920）：需要你确认要不要。",
        "- 平台发布：按规程由你自己操作，我不代发。", "",
    ]
    p = OUT / "交付说明.md"
    p.write_text("\n".join(lines), encoding="utf-8")
    return p


if __name__ == "__main__":
    if not FINAL.exists():
        raise SystemExit(f"成片不存在：{FINAL}")
    print("1) 字幕 ASS -> SRT")
    n = ass_to_srt(POST / "subtitles.ass", OUT / "subtitles.srt")
    print(f"   {n} 条")
    print("2) 无字幕母版")
    master = build_master()
    print(f"   {master.name}")
    print("3) 封面候选")
    for c in covers(master):
        print(f"   {c.name}")
    print("4) 素材清单")
    print(f"   {asset_list().name}")
    print("5) 交付说明")
    print(f"   {doc(master, n).name}")
    print("完成")
