"""生成封面：黑底 + 被稀释的 Transformer + 标题。从无字幕母版取质感，不叠字幕。"""
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PIL import Image, ImageDraw, ImageFilter  # noqa: E402

from tools.render.base import (  # noqa: E402
    CYAN, H, MACH_BG, MACH_DIM, MACH_FG, W, add_grain, canvas, draw_text, font, text_w,
)

PROJ = ROOT / "VideoProjects" / "Project_002_Transformer架构的原理与应用"


def main():
    img, d = canvas(MACH_BG)
    # 背景：一层极淡的青光
    glow = Image.new("RGB", (W, H), (0, 0, 0))
    dg = ImageDraw.Draw(glow)
    dg.ellipse([W / 2 - 700, 300, W / 2 + 700, 900], fill=(10, 60, 58))
    glow = glow.filter(ImageFilter.GaussianBlur(160))
    img = Image.blend(img, glow, 0.55)
    d = ImageDraw.Draw(img)

    # 主视觉：Transformer 大字，带缺口
    f = font("mono", 168)
    word = "Transformer"
    total = text_w(word, f)
    tmp = Image.new("RGB", (W, H), MACH_BG)
    dt = ImageDraw.Draw(tmp)
    draw_text(dt, (W / 2 - total / 2, 380), word, f, MACH_FG)
    random.seed(17)
    mask = Image.new("L", (W, H), 255)
    dm = ImageDraw.Draw(mask)
    for _ in range(420):
        px = random.randint(int(W / 2 - total / 2), int(W / 2 + total / 2))
        py = random.randint(470, 555)
        r = random.randint(2, 5)
        dm.ellipse([px - r, py - r, px + r, py + r], fill=0)
    img.paste(Image.composite(tmp, Image.new("RGB", (W, H), MACH_BG), mask), (0, 0))
    d = ImageDraw.Draw(img)

    # 副标
    draw_text(d, (W / 2, 300), "2017 年那篇论文，到底改对了什么", font("sans", 44), MACH_DIM, anchor="ma")
    # 主标题
    draw_text(d, (W / 2, 630), "被稀释的架构", font("sans_b", 112), MACH_FG, anchor="ma")
    # 底线
    d.line([(W / 2 - 300, 830), (W / 2 + 300, 830)], fill=(30, 70, 70), width=3)
    draw_text(d, (W / 2, 870), "从八块显卡，到看不见内部的巨物", font("sans", 38), MACH_DIM, anchor="ma")

    out = PROJ / "09_Final" / "cover.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    add_grain(img).save(out)
    print(f"封面：{out}")


if __name__ == "__main__":
    main()
