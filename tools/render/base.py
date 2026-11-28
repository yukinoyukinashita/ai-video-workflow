"""渲染底座：画布、字体、色彩、公共元素与视频编码。

设计原则：所有镜头共用同一套元素函数，保证 62 个镜头之间同一个东西长得一样。
"""
from __future__ import annotations

import math
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1920, 1080
FPS = 30
SAFE_TOP, SAFE_BOTTOM = 160, 160
SAFE_LR = 120

# ---------------- 色彩 ----------------
PAPER_BG = (0xF2, 0xED, 0xE3)
PAPER_BG_D = (0xE7, 0xE0, 0xD2)
INK = (0x1A, 0x1A, 0x1A)
INK_L = (0x6B, 0x66, 0x5C)
INK_XL = (0xB8, 0xB2, 0xA6)

MACH_BG = (0x0A, 0x0D, 0x12)
MACH_FG = (0xE8, 0xE4, 0xDA)
MACH_DIM = (0x5A, 0x64, 0x72)
MACH_LINE = (0x23, 0x2A, 0x33)
MACH_CARD = (0x14, 0x19, 0x22)

CYAN = (0x4F, 0xD1, 0xC5)
CYAN_D = (0x1B, 0x3A, 0x3C)
AMBER = (0xF0, 0xA0, 0x2A)
RED = (0xD9, 0x55, 0x3F)
GREY = (0x8A, 0x8F, 0x99)

# ---------------- 字体 ----------------
FONTS = {
    "paper": "C:/Windows/Fonts/simsun.ttc",      # 宋体：纸面世界
    "paper_b": "C:/Windows/Fonts/simsun.ttc",
    "sans": "C:/Windows/Fonts/msyh.ttc",
    "sans_b": "C:/Windows/Fonts/msyhbd.ttc",
    "hei": "C:/Windows/Fonts/simhei.ttf",
    "mono": "C:/Windows/Fonts/consola.ttf",
}
_cache: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}


def font(name: str, size: int):
    key = (name, size)
    if key not in _cache:
        idx = 0
        if name == "paper_b":
            # 宋体没有独立粗体，用描边模拟
            idx = 0
        _cache[key] = ImageFont.truetype(FONTS[name], size, index=idx)
    return _cache[key]


# ---------------- 缓动 ----------------
def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def seg(t, t0, t1):
    """把时间映射到 0-1（在 [t0,t1] 区间内），区间外夹紧。"""
    if t1 <= t0:
        return 1.0 if t >= t1 else 0.0
    return clamp((t - t0) / (t1 - t0))


def ease_out(x):
    return 1 - (1 - clamp(x)) ** 3


def ease_in(x):
    return clamp(x) ** 3


def ease_io(x):
    x = clamp(x)
    return 3 * x * x - 2 * x * x * x


def lerp(a, b, t):
    return a + (b - a) * t


def mix(c1, c2, t):
    t = clamp(t)
    return tuple(int(round(lerp(c1[i], c2[i], t))) for i in range(3))


# ---------------- 画布 ----------------
def canvas(bg=MACH_BG):
    img = Image.new("RGB", (W, H), bg)
    return img, ImageDraw.Draw(img)


_paper_tex = None


def paper_texture():
    """一张固定的纸纹，缓存复用。"""
    global _paper_tex
    if _paper_tex is None:
        import random
        random.seed(7)
        tex = Image.new("L", (W, H))
        px = tex.load()
        for y in range(0, H, 2):
            for x in range(0, W, 2):
                v = 128 + random.randint(-7, 7)
                px[x, y] = v
                if x + 1 < W:
                    px[x + 1, y] = v
                if y + 1 < H:
                    px[x, y + 1] = v
        _paper_tex = tex.filter(ImageFilter.GaussianBlur(0.6))
    return _paper_tex


def apply_paper(img, strength=0.10):
    tex = paper_texture()
    overlay = Image.merge("RGB", (tex, tex, tex))
    return Image.blend(img, Image.blend(img, overlay, 0.5), strength)


_grain_cache = None


def add_grain(img, amount=6):
    """极淡噪点，防色带。噪点图缓存复用。"""
    global _grain_cache
    if _grain_cache is None:
        import random
        random.seed(3)
        noise = Image.new("L", (W // 3, H // 3))
        noise.putdata([128 + random.randint(-amount, amount) for _ in range(W // 3 * H // 3)])
        noise = noise.resize((W, H), Image.BILINEAR)
        _grain_cache = Image.merge("RGB", (noise, noise, noise))
    return Image.blend(img, Image.blend(img, _grain_cache, 0.5), 0.035)


def glow(img, box, color, radius=18, alpha=90):
    """在 box 区域加一层柔光。"""
    layer = Image.new("RGB", (W, H), (0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.ellipse(box, fill=color)
    layer = layer.filter(ImageFilter.GaussianBlur(radius))
    return Image.blend(img, Image.blend(img, layer, alpha / 255), 0.8)


# ---------------- 文本 ----------------
def text_w(text, f, tracking=0):
    if not text:
        return 0
    w = 0
    for ch in text:
        w += f.getbbox(ch)[2] - f.getbbox(ch)[0]
    return w + tracking * (len(text) - 1)


def draw_text(d, xy, text, f, fill, anchor="la", tracking=0, stroke=0, stroke_fill=None):
    """支持字距的文本绘制。anchor: 首字符 l/m/r + 基线 a/m/s 的简化版（只用横向）。"""
    if not text:
        return
    x, y = xy
    total = text_w(text, f, tracking)
    if anchor[:1] == "m":
        x -= total / 2
    elif anchor[:1] == "r":
        x -= total
    for ch in text:
        d.text((x, y), ch, font=f, fill=fill,
               stroke_width=stroke, stroke_fill=stroke_fill or fill, anchor="l" + anchor[1:])
        b = f.getbbox(ch)
        x += (b[2] - b[0]) + tracking


def wrap_cn(text, f, max_w, tracking=0):
    """中文折行：优先在标点后断（且该行已用掉一半以上宽度），否则按宽度硬断。"""
    lines, cur = [], ""
    for ch in text:
        trial = cur + ch
        if cur and text_w(trial, f, tracking) > max_w:
            lines.append(cur)
            cur = ch
            continue
        cur = trial
        if ch in "，。；：？！" and text_w(cur, f, tracking) > max_w * 0.50:
            lines.append(cur)
            cur = ""
    if cur:
        lines.append(cur)
    return lines


# ---------------- 形状 ----------------
def line_bezier(d, p0, p1, p2, fill, width=3, steps=40):
    pts = []
    for i in range(steps + 1):
        t = i / steps
        x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0]
        y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]
        pts.append((x, y))
    d.line(pts, fill=fill, width=width, joint="curve")


def rrect(d, box, r, fill=None, outline=None, width=2):
    d.rounded_rectangle(box, radius=r, fill=fill, outline=outline, width=width)


def dashed_line(d, p0, p1, fill, width=3, dash=14, gap=10):
    x0, y0 = p0
    x1, y1 = p1
    dist = math.hypot(x1 - x0, y1 - y0)
    if dist == 0:
        return
    ux, uy = (x1 - x0) / dist, (y1 - y0) / dist
    s = 0
    while s < dist:
        e = min(s + dash, dist)
        d.line([(x0 + ux * s, y0 + uy * s), (x0 + ux * e, y0 + uy * e)], fill=fill, width=width)
        s = e + gap


# ---------------- 视频输出 ----------------
FFMPEG = Path(__file__).resolve().parents[2] / "tools" / "bin" / "ffmpeg.exe"


class VideoWriter:
    """逐帧写 ffmpeg，不落中间文件。"""

    def __init__(self, out_path: Path, fps=FPS, crf=18):
        out_path.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            str(FFMPEG), "-y", "-loglevel", "error",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps),
            "-i", "-", "-an",
            "-c:v", "libx264", "-preset", "medium", "-crf", str(crf),
            "-pix_fmt", "yuv420p", str(out_path),
        ]
        self.p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        self.out = out_path

    def write(self, img: Image.Image):
        self.p.stdin.write(img.convert("RGB").tobytes())

    def close(self):
        self.p.stdin.close()
        self.p.wait()


def render_shot(out_path: Path, dur: float, frame_fn, fps=FPS):
    """frame_fn(t) -> Image，t 从 0 到 dur。"""
    n = max(1, int(round(dur * fps)))
    vw = VideoWriter(out_path, fps=fps)
    for i in range(n):
        t = i / fps
        vw.write(frame_fn(t))
    vw.close()
    return n
