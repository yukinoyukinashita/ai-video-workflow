"""镜头实现。每个函数接收总时长，返回 frame(t)。"""
from __future__ import annotations

import math

from PIL import Image, ImageDraw, ImageFilter

from .base import (
    AMBER, CYAN, CYAN_D, GREY, H, INK, INK_L, INK_XL, MACH_BG, MACH_CARD, MACH_DIM,
    MACH_FG, MACH_LINE, PAPER_BG, PAPER_BG_D, RED, SAFE_LR, W,
    add_grain, apply_paper, canvas, clamp, dashed_line, draw_text, ease_in, ease_io,
    ease_out, font, lerp, line_bezier, mix, rrect, seg, text_w, wrap_cn,
)

SHOTS = {}


def shot(sid):
    def deco(fn):
        SHOTS[sid] = fn
        return fn
    return deco


# ============ 公共元素 ============

SENT_HL = "奖杯装不进那个棕色的手提箱，因为它太大了。"


def split_sentence(text, f, max_w, tracking=6):
    return wrap_cn(text, f, max_w, tracking)


def draw_chars(d, lines, y0, f, line_h, color, reveal=10**9, hl=None,
               hl_bg=AMBER, hl_fg=MACH_BG, tracking=6, x_center=W // 2):
    """按字绘制，支持逐字显示与个别字高亮。hl 为全局字索引集合。"""
    hl = hl or set()
    idx = 0
    starts = []
    for li, ln in enumerate(lines):
        total = text_w(ln, f, tracking)
        starts.append(((x_center - total / 2), y0 + li * line_h))
    for li, ln in enumerate(lines):
        x, y = starts[li]
        for ch in ln:
            cw = f.getbbox(ch)[2] - f.getbbox(ch)[0]
            if idx < reveal:
                if idx in hl:
                    d.rounded_rectangle([x - 10, y - 8, x + cw + 10, y + f.size + 12],
                                        radius=10, fill=hl_bg)
                    d.text((x, y), ch, font=f, fill=hl_fg)
                else:
                    d.text((x, y), ch, font=f, fill=color)
            idx += 1
            x += cw + tracking
    return starts


def char_pos(lines, f, target_idx, y0, line_h, tracking=6, x_center=W // 2):
    """返回某个全局字索引的中心坐标。"""
    idx = 0
    for li, ln in enumerate(lines):
        total = text_w(ln, f, tracking)
        x = x_center - total / 2
        y = y0 + li * line_h
        for ch in ln:
            cw = f.getbbox(ch)[2] - f.getbbox(ch)[0]
            if idx == target_idx:
                return (x + cw / 2, y + f.size / 2, cw)
            idx += 1
            x += cw + tracking
    return (x_center, y0, 0)


def caret(d, xy, h, alpha=1.0):
    x, y = xy
    c = mix(PAPER_BG, INK, alpha)
    d.rectangle([x, y, x + 4, y + h], fill=c)


def gear(d, cx, cy, r, teeth=12, color=MACH_DIM, width=4, phase=0.0):
    """齿轮线稿：外圆 + 内孔 + 径向短齿。"""
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=color, width=width)
    d.ellipse([cx - r * 0.34, cy - r * 0.34, cx + r * 0.34, cy + r * 0.34], outline=color, width=width)
    for i in range(teeth):
        a = phase + i * 2 * math.pi / teeth
        x0, y0 = cx + math.cos(a) * r, cy + math.sin(a) * r
        x1, y1 = cx + math.cos(a) * (r + r * 0.15), cy + math.sin(a) * (r + r * 0.15)
        d.line([(x0, y0), (x1, y1)], fill=color, width=int(width * 1.9))


def dashed_bezier(d, p0, p1, p2, fill, width=3, dash=12, gap=10, steps=60, frac=1.0):
    pts = []
    for i in range(steps + 1):
        t = i / steps
        x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0]
        y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]
        pts.append((x, y))
    n = int(len(pts) * clamp(frac))
    acc, on = 0.0, True
    for i in range(1, n):
        x0, y0 = pts[i - 1]
        x1, y1 = pts[i]
        ln = math.hypot(x1 - x0, y1 - y0)
        acc += ln
        if on:
            d.line([(x0, y0), (x1, y1)], fill=fill, width=width)
            if acc > dash:
                on, acc = False, 0.0
        else:
            if acc > gap:
                on, acc = True, 0.0


# ============ 段落 1 ============

@shot("SH01")
def sh01(dur):
    f = font("paper", 88)
    lines = split_sentence(SENT_HL, f, 1450)
    lh = int(f.size * 1.75)
    y0 = H / 2 - lh * len(lines) / 2 - 40

    def frame(t):
        img, d = canvas(PAPER_BG)
        reveal = int(min(len(SENT_HL), t / 0.12))
        draw_chars(d, lines, y0, f, lh, INK, reveal=reveal)
        if reveal >= len(SENT_HL):
            if int(t * 2) % 2 == 0:
                x, y, _ = char_pos(lines, f, len(SENT_HL) - 1, y0, lh)
                caret(d, (x + 24, y), f.size)
        img = apply_paper(img, 0.14)
        return add_grain(img)

    return frame


@shot("SH02")
def sh02(dur):
    f = font("paper", 88)
    lines = split_sentence(SENT_HL, f, 1450)
    lh = int(f.size * 1.75)
    y0 = H / 2 - lh * len(lines) / 2 - 60
    idx_it = SENT_HL.index("它")

    def frame(t):
        img, d = canvas(PAPER_BG)
        # 高亮框从 0 放大到 1（前 0.5 秒）
        k = ease_out(seg(t, 0.15, 0.65))
        draw_chars(d, lines, y0, f, lh, INK,
                   hl={idx_it} if k > 0.05 else set())
        # 光标
        if int(t * 2.2) % 2 == 0:
            x, y, cw = char_pos(lines, f, idx_it, y0, lh)
            caret(d, (x + cw / 2 + 26, y - f.size / 2), f.size)
        # 下方两个候选词
        a = ease_out(seg(t, 1.2, 2.0))
        if a > 0:
            fs = font("sans", 52)
            for i, word in enumerate(["奖杯", "手提箱"]):
                cx = W / 2 + (i * 2 - 1) * 260
                c = mix(PAPER_BG, INK_L, a)
                draw_text(d, (cx, H - 330), word, fs, c, anchor="ma")
                d.line([(cx - 70, H - 262), (cx + 70, H - 262)], fill=mix(PAPER_BG, INK_XL, a), width=2)
        img = apply_paper(img, 0.14)
        return add_grain(img)

    return frame


@shot("SH03")
def sh03(dur):
    f = font("paper", 88)
    lines = split_sentence(SENT_HL, f, 1450)
    lh = int(f.size * 1.75)
    y0 = H / 2 - lh * len(lines) / 2 - 60
    i_cup, i_case = SENT_HL.index("奖杯"), SENT_HL.index("手提箱")

    def frame(t):
        img, d = canvas(PAPER_BG)
        draw_chars(d, lines, y0, f, lh, INK)
        k = ease_out(seg(t, 0.3, 0.9))
        fs = font("sans_b", 40)
        for idx, label in ((i_cup, "奖杯"), (i_case, "手提箱")):
            x, y, cw = char_pos(lines, f, idx, y0, lh)
            # 下划
            w = text_w(label, f, 6)
            x0 = x - cw / 2
            d.line([(x0, y + f.size / 2 + 14), (x0 + w * k, y + f.size / 2 + 14)],
                   fill=AMBER, width=6)
        # 拱形虚线（在文字上方，不压字）
        a = ease_out(seg(t, 1.4, 3.2))
        if a > 0:
            x1, y1, _ = char_pos(lines, f, i_cup, y0, lh)
            x2, y2, _ = char_pos(lines, f, i_case, y0, lh)
            p0 = (x1, y1 - f.size / 2 - 26)
            p2 = (x2, y2 - f.size / 2 - 26)
            p1 = ((x1 + x2) / 2, min(p0[1], p2[1]) - 120)
            dashed_bezier(d, p0, p1, p2, AMBER, width=3, dash=11, gap=9, frac=a)
        img = apply_paper(img, 0.14)
        return add_grain(img)

    return frame


@shot("SH04")
def sh04(dur):
    f = font("paper", 80)
    fs = font("sans", 44)
    rows = ["箱子太小，所以装不进去。", "奖杯太大，所以装不进去。"]

    def frame(t):
        img, d = canvas(PAPER_BG)
        # 句子在顶部（小一号）
        ftop = font("paper", 56)
        lines = split_sentence(SENT_HL, ftop, 1500)
        for i, ln in enumerate(lines):
            draw_text(d, (W / 2, 150 + i * 92), ln, ftop, INK_XL, anchor="ma")
        # 两种解释
        for i, row in enumerate(rows):
            y = 480 + i * 190
            a = ease_out(seg(t, 0.2 + i * 0.35, 0.9 + i * 0.35))
            draw_text(d, (W / 2, y), row, f, mix(PAPER_BG, INK if i == 0 else INK_L, a), anchor="ma")
        # 划掉第二行（手绘感：轻微起伏的两笔）
        k = ease_out(seg(t, 1.6, 2.8))
        if k > 0:
            y = 480 + 190 + 38
            x0, x1 = W / 2 - 340, W / 2 + 340
            xe = x0 + (x1 - x0) * k
            pts = [(x, y + 4 * math.sin(x * 0.017)) for x in range(int(x0), int(xe), 6)]
            if len(pts) > 1:
                d.line(pts, fill=RED, width=9, joint="curve")
                pts2 = [(x, y + 9 + 3 * math.sin(x * 0.021 + 1)) for x in range(int(x0) + 4, int(xe), 6)]
                if len(pts2) > 1:
                    d.line(pts2, fill=RED, width=3, joint="curve")
        img = apply_paper(img, 0.14)
        return add_grain(img)

    return frame


@shot("SH05")
def sh05(dur):
    f = font("paper", 64)
    fq = font("paper", 260)

    def frame(t):
        img, d = canvas(PAPER_BG)
        lines = split_sentence(SENT_HL, f, 1500)
        for i, ln in enumerate(lines):
            draw_text(d, (W / 2, 200 + i * 112), ln, f, INK_XL, anchor="ma")
        a = ease_out(seg(t, 0.3, 1.4))
        fade = 1 - ease_io(seg(t, 3.4, 4.8))
        d.text((W / 2, H / 2 + 60), "？", font=fq,
               fill=mix(PAPER_BG, INK, 0.22 * a * fade), anchor="mm")
        img = apply_paper(img, 0.14)
        return add_grain(img)

    return frame


@shot("SH06")
def sh06(dur):
    f = font("paper", 72)
    fs = font("sans_b", 96)

    def frame(t):
        # 背景从纸色渐变到机器黑（后 1.5 秒）
        k = ease_io(seg(t, dur - 1.6, dur - 0.2))
        bg = mix(PAPER_BG, MACH_BG, k)
        fg_base = mix(INK, MACH_FG, k)
        img, d = canvas(bg)
        # 左侧：标签落下
        a = ease_out(seg(t, 0.2, 1.0))
        label = "指代消解"
        draw_text(d, (560, H / 2 - 40 + (1 - a) * 40), label, fs, mix(bg, fg_base, a), anchor="ma")
        d.line([(560 - 250, H / 2 + 96), (560 + 250, H / 2 + 96)],
               fill=mix(bg, mix(INK_L, MACH_DIM, k), a * 0.8), width=3)
        # 右侧：卡住的齿轮
        gcol = mix(bg, MACH_DIM, 0.9)
        gear(d, 1340, H / 2 + 10, 120, teeth=14, color=gcol, width=5, phase=0.4)
        gear(d, 1500, H / 2 + 120, 72, teeth=10, color=mix(bg, MACH_DIM, 0.7), width=4, phase=0.1)
        # 卡住：抖动
        if t > 1.6:
            j = int(math.sin(t * 40) * 3 * max(0, 1 - (t - 1.6) / 1.2))
            d.arc([1320 + j, H / 2 - 10, 1360 + j, H / 2 + 30], 0, 360, fill=RED, width=6)
        img = apply_paper(img, 0.14 * (1 - k))
        return add_grain(img)

    return frame


# ============ 公共：串珠线 ============

def bead_positions(n=16, x0=180, x1=1740, y=540):
    step = (x1 - x0) / (n - 1)
    return [(x0 + i * step, y) for i in range(n)]


def draw_beads(d, positions, lit_times, t, decay=0.0, radius=22, hue=CYAN):
    """lit_times[i] = 该珠被点亮的时刻；None 表示不亮。"""
    for i, (x, y) in enumerate(positions):
        lt = lit_times[i]
        if lt is None or t < lt:
            d.ellipse([x - radius, y - radius, x + radius, y + radius],
                      fill=(0x22, 0x26, 0x2E), outline=(0x3A, 0x3F, 0x4A), width=2)
            continue
        age = t - lt
        k = 1.0
        if decay:
            k = max(0.12, 1.0 - age * decay)
        c = mix((0x22, 0x26, 0x2E), hue, k)
        d.ellipse([x - radius, y - radius, x + radius, y + radius], fill=c)
        if k > 0.5:
            d.ellipse([x - radius - 8, y - radius - 8, x + radius + 8, y + radius + 8],
                      outline=mix(MACH_BG, hue, (k - 0.5) * 0.8), width=2)


# ============ 段落 2 ============

@shot("SH07")
def sh07(dur):
    px, py, pw, ph = 960, 540, 620, 830

    def frame(t):
        img, d = canvas(PAPER_BG_D)
        k = ease_out(seg(t, 0.1, 1.1))
        dx = (1 - k) * 900
        x0, y0 = px - pw / 2 + dx, py - ph / 2
        # 阴影
        d.rounded_rectangle([x0 + 22, y0 + 26, x0 + pw + 22, y0 + ph + 26],
                            radius=6, fill=(0xC9, 0xC2, 0xB2))
        d.rectangle([x0, y0, x0 + pw, y0 + ph], fill=(0xFB, 0xF8, 0xF1))
        # 页眉
        d.text((x0 + 46, y0 + 40), "arXiv:1706.03762v7  [cs.CL]  12 Jun 2017", font=font("mono", 17),
               fill=(0x8A, 0x85, 0x7A))
        # 标题
        ft = font("paper", 46)
        for i, ln in enumerate(["Attention Is All", "You Need"]):
            draw_text(d, (x0 + pw / 2, y0 + 160 + i * 64), ln, ft, INK, anchor="ma")
        # 作者
        fa = font("paper", 17)
        for i, ln in enumerate(["Ashish Vaswani, Noam Shazeer, Niki Parmar,",
                                "Jakob Uszkoreit, Llion Jones, Aidan N. Gomez,",
                                "Lukasz Kaiser, Illia Polosukhin"]):
            draw_text(d, (x0 + pw / 2, y0 + 350 + i * 25), ln, fa, (0x6B, 0x66, 0x5C), anchor="ma")
        # 摘要示意（灰线）
        for i in range(9):
            wline = pw - 120 - (60 if i % 4 == 3 else 0)
            d.rectangle([x0 + 60, y0 + 450 + i * 30, x0 + 60 + wline, y0 + 454 + i * 30],
                        fill=(0xDD, 0xD6, 0xC6))
        img = apply_paper(img, 0.12)
        return add_grain(img)

    return frame


@shot("SH08")
def sh08(dur):
    def frame(t):
        img, d = canvas(PAPER_BG)
        k = ease_out(seg(t, 0.1, 0.9))
        s = 0.92 + 0.08 * k
        fe = font("paper", int(104 * s))
        for i, ln in enumerate(["Attention", "Is All You Need"]):
            draw_text(d, (W / 2, 250 + i * 150), ln, fe, INK, anchor="ma")
        # 中文副标
        a = ease_out(seg(t, 1.0, 1.9))
        if a > 0:
            draw_text(d, (W / 2, 600), "注意力就是你所需要的一切", font("sans", 56),
                      mix(PAPER_BG, INK_L, a), anchor="ma")
            d.line([(W / 2 - 260, 690), (W / 2 + 260, 690)], fill=mix(PAPER_BG, AMBER, a), width=4)
        img = apply_paper(img, 0.13)
        return add_grain(img)

    return frame


@shot("SH09")
def sh09(dur):
    """纸片的影子投在一排排模糊方块上。"""
    import random
    random.seed(11)
    blocks = [(random.randint(60, W - 260), random.randint(120, H - 200),
               random.randint(120, 240), random.randint(60, 120)) for _ in range(26)]

    def frame(t):
        img, d = canvas(MACH_BG)
        k = ease_io(seg(t, 0.2, 2.2))
        for (x, y, w, h) in blocks:
            c = mix(MACH_BG, (0x1E, 0x24, 0x2C), k * 0.9)
            d.rounded_rectangle([x, y, x + w, y + h], radius=10, fill=c)
        # 纸片（缩小、位于左上）
        pw, ph = 420, 560
        x0, y0 = 300, 200
        d.rectangle([x0 + 18, y0 + 22, x0 + pw + 18, y0 + ph + 22], fill=(0x05, 0x07, 0x0A))
        d.rectangle([x0, y0, x0 + pw, y0 + ph], fill=(0xFB, 0xF8, 0xF1))
        ft = font("paper", 40)
        draw_text(d, (x0 + pw / 2, y0 + 120), "Attention", ft, INK, anchor="ma")
        draw_text(d, (x0 + pw / 2, y0 + 172), "Is All You Need", ft, INK, anchor="ma")
        for i in range(7):
            d.rectangle([x0 + 40, y0 + 280 + i * 24, x0 + pw - 40 - (40 if i % 3 == 2 else 0),
                         y0 + 284 + i * 24], fill=(0xDD, 0xD6, 0xC6))
        # 影子向右下延长
        a = ease_out(seg(t, 1.0, 2.6))
        if a > 0:
            sh = Image.new("RGB", (W, H), MACH_BG)
            ds = ImageDraw.Draw(sh)
            ds.polygon([(x0 + pw, y0), (x0 + pw + 500 * a, y0 + 120 * a),
                        (x0 + pw + 500 * a, y0 + ph + 200 * a), (x0 + pw, y0 + ph)],
                       fill=(0x12, 0x16, 0x1C))
            img = Image.blend(img, sh, 0.85)
            d = ImageDraw.Draw(img)
        return add_grain(img)

    return frame


@shot("SH10")
def sh10(dur):
    def frame(t):
        img, d = canvas(MACH_BG)
        a = ease_out(seg(t, 0.1, 0.7))
        txt = "Transformer 发明了注意力"
        f = font("sans_b", 76)
        draw_text(d, (W / 2, 430), txt, f, mix(MACH_BG, MACH_FG, a), anchor="ma")
        # 红 ✕
        k = ease_out(seg(t, 1.0, 1.5))
        if k > 0:
            cx, cy, r = W / 2, 470, 260 * k
            d.line([(cx - r, cy - r * 0.72), (cx + r, cy + r * 0.72)], fill=RED, width=16)
            d.line([(cx + r, cy - r * 0.72), (cx - r, cy + r * 0.72)], fill=RED, width=16)
        # 下方纠正
        b = ease_out(seg(t, 2.6, 3.6))
        if b > 0:
            draw_text(d, (W / 2, 760), "注意力不是他们发明的", font("sans", 54),
                      mix(MACH_BG, CYAN, b), anchor="ma")
        return add_grain(img)

    return frame


@shot("SH11")
def sh11(dur):
    ax0, ax1, ay = 240, 1680, 620

    def frame(t):
        img, d = canvas(MACH_BG)
        # 轴线从左到右生长
        k = ease_out(seg(t, 0.1, 1.4))
        xe = ax0 + (ax1 - ax0) * k
        d.line([(ax0, ay), (xe, ay)], fill=MACH_LINE, width=4)
        # 左侧节点：注意力（更早）
        a1 = ease_out(seg(t, 1.0, 1.8))
        if a1 > 0:
            x = 620
            d.ellipse([x - 22, ay - 22, x + 22, ay + 22], fill=mix(MACH_BG, CYAN, a1))
            draw_text(d, (x, ay - 110), "注意力已经有了", font("sans", 40),
                      mix(MACH_BG, MACH_FG, a1), anchor="ma")
            draw_text(d, (x, ay + 50), "更早", font("sans", 30), mix(MACH_BG, MACH_DIM, a1), anchor="ma")
        # 右侧节点：2017
        a2 = ease_out(seg(t, 3.0, 3.8))
        if a2 > 0:
            x = 1320
            d.ellipse([x - 22, ay - 22, x + 22, ay + 22], fill=mix(MACH_BG, CYAN, a2))
            draw_text(d, (x, ay - 110), "Transformer", font("sans", 40),
                      mix(MACH_BG, MACH_FG, a2), anchor="ma")
            draw_text(d, (x, ay + 50), "2017", font("mono", 34), mix(MACH_BG, AMBER, a2), anchor="ma")
        # 箭头
        if k > 0.95:
            d.polygon([(ax1, ay), (ax1 - 18, ay - 10), (ax1 - 18, ay + 10)], fill=MACH_LINE)
        return add_grain(img)

    return frame


@shot("SH12")
def sh12(dur):
    def frame(t):
        img, d = canvas(MACH_BG)
        fe = font("mono", 34)
        a = ease_out(seg(t, 0.1, 0.9))
        s1 = "In all but a few cases, however, such attention"
        s2 = "mechanisms are used in conjunction with a recurrent network."
        draw_text(d, (W / 2, 250), s1, fe, mix(MACH_BG, MACH_FG, a), anchor="ma")
        draw_text(d, (W / 2, 300), s2, fe, mix(MACH_BG, MACH_FG, a), anchor="ma")
        b = ease_out(seg(t, 1.0, 1.8))
        draw_text(d, (W / 2, 380), "除少数例外，这些注意力机制，都和循环网络结合使用。",
                  font("sans", 42), mix(MACH_BG, GREY, b), anchor="ma")
        # 绳子：注意力小方块 —— 循环大方块
        c = ease_out(seg(t, 2.2, 3.6))
        if c > 0:
            y = 700
            bx1, bx2 = 620, 1300
            # 小方块
            rrect(d, [bx1 - 90, y - 70, bx1 + 90, y + 70], 8, fill=CYAN_D, outline=CYAN, width=3)
            draw_text(d, (bx1, y - 4), "注意力", font("sans", 40), CYAN, anchor="mm")
            rrect(d, [bx2 - 130, y - 100, bx2 + 130, y + 100], 8,
                  fill=MACH_CARD, outline=MACH_DIM, width=3)
            draw_text(d, (bx2, y - 4), "循环", font("sans", 52), MACH_FG, anchor="mm")
            # 绳子（两股交叉）
            xe = bx1 + 90 + (bx2 - 130 - bx1 - 90) * c
            for off in (-4, 4):
                pts = [(x, y + off * math.sin(x * 0.06)) for x in range(int(bx1 + 90), int(xe), 8)]
                if len(pts) > 1:
                    d.line(pts, fill=(0x9A, 0x8A, 0x6E), width=5)
        return add_grain(img)

    return frame


# ============ 段落 3 ============

@shot("SH13")
def sh13(dur):
    pos = bead_positions()

    def frame(t):
        img, d = canvas(MACH_BG)
        k = ease_out(seg(t, 0.1, 1.6))
        mid = W / 2
        x0 = mid - (mid - 180) * k
        x1 = mid + (1740 - mid) * k
        d.line([(x0, 540), (x1, 540)], fill=(0x3A, 0x3F, 0x4A), width=5)
        a = ease_out(seg(t, 1.6, 2.6))
        draw_text(d, (W / 2, 300), "循环", font("sans_b", 76), mix(MACH_BG, MACH_FG, a), anchor="ma")
        draw_beads(d, pos, [None] * len(pos), t)
        return add_grain(img)

    return frame


@shot("SH14")
def sh14(dur):
    pos = bead_positions()
    n = len(pos)
    t0, gap = 0.5, 0.45
    lit = [t0 + i * gap for i in range(n)]

    def frame(t):
        img, d = canvas(MACH_BG)
        d.line([(180, 540), (1740, 540)], fill=(0x3A, 0x3F, 0x4A), width=5)
        # 指尖：一个小三角指示当前读到哪
        cur = max(0, min(n - 1, int((t - t0) / gap) if t > t0 else -1))
        draw_beads(d, pos, lit, t)
        if t > t0 and cur < n:
            x, y = pos[cur]
            d.polygon([(x, y - 90), (x - 16, y - 120), (x + 16, y - 120)], fill=AMBER)
        a = ease_out(seg(t, 2.2, 3.2))
        if a > 0:
            draw_text(d, (W / 2, 790), "一个字，一个字地读", font("sans", 48),
                      mix(MACH_BG, GREY, a), anchor="ma")
        return add_grain(img)

    return frame


@shot("SH15")
def sh15(dur):
    pos = bead_positions()
    n = len(pos)
    lit = [0.1 + i * 0.12 for i in range(n)]

    def frame(t):
        img, d = canvas(MACH_BG)
        d.line([(180, 540), (1740, 540)], fill=(0x3A, 0x3F, 0x4A), width=5)
        draw_beads(d, pos, lit, t, decay=0.055)
        # 右侧说明：信息在变淡
        a = ease_out(seg(t, 1.0, 2.0))
        draw_text(d, (W / 2, 300), "带过来的信息，越来越淡", font("sans", 44),
                  mix(MACH_BG, GREY, a), anchor="ma")
        return add_grain(img)

    return frame


@shot("SH16")
def sh16(dur):
    text = "今天天气不错，我们下午去公园散步吧。"
    f = font("paper", 72)
    lines = wrap_cn(text, f, 1500, 6)
    lh = int(f.size * 1.7)
    y0 = H / 2 - lh * len(lines) / 2

    def frame(t):
        img, d = canvas(MACH_BG)
        reveal = int(min(len(text), t / 0.16))
        idx = 0
        # 前两字随时间褪色
        fade = ease_io(seg(t, 3.0, 8.0))
        for li, ln in enumerate(lines):
            total = text_w(ln, f, 6)
            x = W / 2 - total / 2
            y = y0 + li * lh
            for ch in ln:
                cw = f.getbbox(ch)[2] - f.getbbox(ch)[0]
                if idx < reveal:
                    c = MACH_FG
                    if idx < 2:
                        c = mix(MACH_FG, (0x3A, 0x40, 0x4A), fade)
                    d.text((x, y), ch, font=f, fill=c)
                idx += 1
                x += cw + 6
        # 顶部标注
        a = ease_out(seg(t, 5.0, 6.2))
        if a > 0:
            draw_text(d, (W / 2, 220), "读到第十个字，第一个字已经淡了", font("sans", 40),
                      mix(MACH_BG, GREY, a), anchor="ma")
        return add_grain(img)

    return frame


@shot("SH17")
def sh17(dur):
    pos = bead_positions()
    n = len(pos)
    stuck = 6

    def frame(t):
        img, d = canvas(MACH_BG)
        d.line([(180, 540), (1740, 540)], fill=(0x3A, 0x3F, 0x4A), width=5)
        # 前 7 颗已亮，第 7 颗卡住
        lit = [0.1 + i * 0.1 if i <= stuck else None for i in range(n)]
        draw_beads(d, pos, lit, t)
        x, y = pos[stuck]
        # 卡住：红圈脉冲
        p = 1 + 0.08 * math.sin(t * 6)
        d.ellipse([x - 34 * p, y - 34 * p, x + 34 * p, y + 34 * p], outline=RED, width=4)
        # 后面的排队抖动
        for i in range(stuck + 1, n):
            xx, yy = pos[i]
            j = 0 if t < 1.2 else math.sin(t * 12 + i) * 2
            d.ellipse([xx - 22, yy - 22 + j, xx + 22, yy + 22 + j],
                      fill=(0x22, 0x26, 0x2E), outline=(0x3A, 0x3F, 0x4A), width=2)
        a = ease_out(seg(t, 2.0, 3.0))
        if a > 0:
            draw_text(d, (W / 2, 780), "后面的，全得等", font("sans", 46),
                      mix(MACH_BG, GREY, a), anchor="ma")
        return add_grain(img)

    return frame


@shot("SH18")
def sh18(dur):
    def frame(t):
        img, d = canvas(MACH_BG)
        # 背景：全灭的串珠线
        pos = bead_positions()
        d.line([(180, 540), (1740, 540)], fill=(0x1A, 0x1F, 0x26), width=4)
        draw_beads(d, pos, [None] * len(pos), t)
        # 半透明压板
        d.rectangle([0, 0, W, H], fill=MACH_BG)
        a = ease_out(seg(t, 0.1, 0.9))
        fe = font("mono", 40)
        parts = [("This inherently sequential nature ", MACH_FG),
                 ("precludes parallelization", CYAN),
                 (" within training", MACH_FG)]
        total = sum(text_w(p[0], fe) for p in parts)
        x = W / 2 - total / 2
        for s, c in parts:
            draw_text(d, (x, 380), s, fe, mix(MACH_BG, c, a))
            x += text_w(s, fe)
        b = ease_out(seg(t, 1.0, 1.8))
        draw_text(d, (W / 2, 480), "这种天生的顺序性，让它在一次训练里根本没法并行。",
                  font("sans", 40), mix(MACH_BG, GREY, b), anchor="ma")
        return add_grain(img)

    return frame


@shot("SH19")
def sh19(dur):
    bw, bh = 900, 520
    bx0, by0 = W / 2 - bw / 2, 300

    def frame(t):
        img, d = canvas(MACH_BG)
        over = seg(t, 3.4, 4.2)
        border = mix(MACH_LINE, RED, over)
        rrect(d, [bx0, by0, bx0 + bw, by0 + bh], 14, fill=(0x0D, 0x11, 0x16), outline=border, width=3)
        draw_text(d, (W / 2, by0 - 54), "显存", font("sans", 34), MACH_DIM, anchor="ma")
        # 卡片依次塞入
        for i in range(5):
            st = 0.3 + i * 0.55
            if t < st:
                continue
            k = ease_out(seg(t, st, st + 0.35))
            x = bx0 + 50
            y = by0 + 46 + i * 88
            wob = 0
            if i == 4 and t > 3.4:
                wob = math.sin(t * 14) * 4
            d.rounded_rectangle([x + wob, y, x + bw - 100 + wob, y + 74], radius=6,
                                fill=mix(MACH_BG, (0x1B, 0x2A, 0x2E), k),
                                outline=mix(MACH_BG, CYAN, k * 0.6), width=2)
            # 句子示意线
            for j in range(3):
                d.rectangle([x + 22 + j * 180, y + 26, x + 22 + j * 180 + 130 * k, y + 34],
                            fill=mix(MACH_BG, MACH_DIM, k))
        # 溢出
        if t > 4.0:
            k = ease_out(seg(t, 4.0, 4.5))
            draw_text(d, (W / 2, by0 + bh + 48), "塞不下了", font("sans_b", 44), RED, anchor="ma")
        return add_grain(img)

    return frame


@shot("SH20")
def sh20(dur):
    pos = bead_positions()

    def frame(t):
        img, d = canvas(MACH_BG)
        y = 540
        # 三条绕行路径
        paths = [
            [(300, 300), (500, 180), (700, 300)],
            [(600, 380), (900, 200), (1200, 380)],
            [(1000, 460), (1300, 300), (1500, 460)],
        ]
        for i, (p0, p1, p2) in enumerate(paths):
            st = 0.3 + i * 0.7
            k = ease_out(seg(t, st, st + 0.5))
            if k > 0:
                col = mix(MACH_BG, MACH_DIM, 0.8 * (1 - ease_io(seg(t, st + 1.2, st + 1.6))))
                dashed_bezier(d, p0, p1, p2, col, width=3, dash=10, gap=8, frac=k)
            # 划掉
            kk = ease_out(seg(t, st + 1.2, st + 1.6))
            if kk > 0:
                d.line([(p0[0] + 40, p0[1] + 10), (p0[0] + 40 + 200 * kk, p0[1] + 60)],
                       fill=RED, width=5)
        # 主串珠线，最后断裂
        brk = seg(t, 6.4, 7.4)
        if brk <= 0:
            d.line([(180, y), (1740, y)], fill=(0x3A, 0x3F, 0x4A), width=5)
            draw_beads(d, pos, [0.1 + i * 0.05 for i in range(len(pos))], t, decay=0.02)
        else:
            gapx = 700 * ease_in(brk)
            d.line([(180, y), (960 - gapx / 2, y)], fill=(0x3A, 0x3F, 0x4A), width=5)
            d.line([(960 + gapx / 2, y), (1740, y)], fill=(0x3A, 0x3F, 0x4A), width=5)
        # 第三句原话
        a = ease_out(seg(t, 2.4, 3.2))
        if a > 0:
            fe = font("mono", 30)
            draw_text(d, (W / 2, 900), "The fundamental constraint of sequential computation, however, remains.",
                      fe, mix(MACH_BG, MACH_FG, a * 0.75), anchor="ma")
        return add_grain(img)

    return frame


# ============ 公共：词卡与连线 ============

WORDS = ["奖杯", "装不进", "那个", "棕色的", "手提箱", "因为它", "太大了"]
WORD_FS = 48
CARD_H = 108


def card_layout(words=WORDS, fs=WORD_FS, pad=30, gap=26, y=540):
    fnt = font("sans", fs)
    widths = [text_w(w, fnt) + pad * 2 for w in words]
    total = sum(widths) + gap * (len(words) - 1)
    x = (W - total) / 2
    out = []
    for w, wd in zip(words, widths):
        out.append({"word": w, "x": x, "w": wd, "y": y, "cx": x + wd / 2})
        x += wd + gap
    return out


def draw_card(d, c, lit=1.0, fs=WORD_FS, h=CARD_H, radius=10):
    fill = mix((0x14, 0x19, 0x22), (0x1B, 0x2A, 0x2E), lit)
    edge = mix((0x2A, 0x30, 0x38), CYAN, lit)
    fg = mix((0x8A, 0x8F, 0x99), MACH_FG, lit)
    x0, y0 = c["x"], c["y"] - h / 2
    rrect(d, [x0, y0, x0 + c["w"], y0 + h], radius, fill=fill, outline=edge, width=2)
    draw_text(d, (c["cx"], y0 + h / 2), c["word"], font("sans", fs), fg, anchor="mm")


def card_links(d, cards, links, progress, y_off=-CARD_H / 2 - 6):
    """links: [(i, j, weight)]，从卡片顶部拱向另一张卡顶部。"""
    for (i, j, w) in links:
        a = clamp(progress)
        if a <= 0:
            continue
        c1, c2 = cards[i], cards[j]
        p0 = (c1["cx"], c1["y"] + y_off)
        p2 = (c2["cx"], c2["y"] + y_off)
        span = abs(p2[0] - p0[0])
        p1 = ((p0[0] + p2[0]) / 2, min(p0[1], p2[1]) - 60 - 0.10 * span - 30 * w)
        line_bezier(d, p0, p1, p2, mix(MACH_BG, CYAN, 0.25 + 0.6 * w), width=int(1 + 7 * w), steps=30)


IT = WORDS.index("因为它")
LINKS_FULL = [(IT, 1, 0.9), (IT, 4, 0.85), (1, 4, 0.45), (IT, 0, 0.22)]


# ============ 段落 4 ============

@shot("SH21")
def sh21(dur):
    def frame(t):
        img, d = canvas(MACH_BG)
        y = 560
        cut = seg(t, 2.4, 2.7)
        # 绳子
        gap = 140 * ease_out(cut)
        d.line([(240, y), (960 - gap, y)], fill=(0x9A, 0x8A, 0x6E), width=10)
        d.line([(960 + gap, y), (1680, y)], fill=(0x9A, 0x8A, 0x6E), width=10)
        # 断口弹开
        if cut > 0:
            dy = 18 * ease_out(cut)
            d.line([(960 - gap, y), (960 - gap - 20, y - dy)], fill=(0xC9, 0xB6, 0x92), width=8)
            d.line([(960 + gap, y), (960 + gap + 20, y - dy)], fill=(0xC9, 0xB6, 0x92), width=8)
        # 剪刀（剪影）
        a = ease_out(seg(t, 0.2, 0.8))
        if a > 0 and cut < 1:
            cx, cy = 960, y - 210 + 170 * ease_in(seg(t, 1.4, 2.4))
            ang = 0.42 * (1 - 0.5 * seg(t, 2.3, 2.6))
            for sgn in (1, -1):
                dx = math.cos(ang * sgn) * 150
                dy = math.sin(ang * sgn) * 150
                d.line([(cx, cy), (cx - dx, cy + dy)], fill=(0x0F, 0x12, 0x16), width=16)
                d.ellipse([cx - dx - 26, cy + dy - 26, cx - dx + 26, cy + dy + 26],
                          outline=(0x0F, 0x12, 0x16), width=10)
        # 文字
        b = ease_out(seg(t, 4.0, 5.0))
        if b > 0:
            draw_text(d, (W / 2, 810), "既然它是瓶颈，那就删掉", font("sans", 48),
                      mix(MACH_BG, MACH_FG, b), anchor="ma")
        return add_grain(img)

    return frame


@shot("SH22")
def sh22(dur):
    pos = bead_positions()
    cards = card_layout()
    src = [pos[2 * i + 1] for i in range(len(cards))]

    def frame(t):
        img, d = canvas(MACH_BG)
        k = ease_io(seg(t, 0.2, 2.2))
        # 原线残留
        d.line([(180, 540), (1740, 540)], fill=mix((0x3A, 0x3F, 0x4A), MACH_BG, k), width=3)
        for i, c in enumerate(cards):
            sx, sy = src[i]
            cx = lerp(sx, c["cx"], k)
            cy = lerp(sy, c["y"], k)
            wcw = lerp(44, c["w"], k)
            hh = lerp(44, CARD_H, k)
            r = lerp(22, 10, k)
            c2 = dict(c)
            c2["x"] = cx - wcw / 2
            c2["w"] = wcw
            c2["y"] = cy
            fill = mix((0x22, 0x26, 0x2E), (0x14, 0x19, 0x22), k)
            edge = mix((0x3A, 0x3F, 0x4A), (0x2A, 0x30, 0x38), k)
            rr = max(0, min(r, wcw / 2 - 1, hh / 2 - 1))
            d.rounded_rectangle([c2["x"], cy - hh / 2, c2["x"] + wcw, cy + hh / 2],
                                radius=rr, fill=fill, outline=edge, width=2)
            if k > 0.75:
                aa = ease_out(seg(k, 0.75, 1.0))
                draw_text(d, (cx, cy), c["word"], font("sans", WORD_FS),
                          mix(MACH_BG, (0x8A, 0x8F, 0x99), aa), anchor="mm")
        return add_grain(img)

    return frame


@shot("SH23")
def sh23(dur):
    cards = card_layout()

    def frame(t):
        img, d = canvas(MACH_BG)
        for i, c in enumerate(cards):
            lit = ease_out(seg(t, 0.2 + i * 0.05, 0.7 + i * 0.05))
            draw_card(d, c, lit)
        # 连线一条条伸出
        lp = ease_out(seg(t, 1.6, 3.6))
        card_links(d, cards, LINKS_FULL, lp)
        return add_grain(img)

    return frame


@shot("SH24")
def sh24(dur):
    def frame(t):
        img, d = canvas(MACH_BG)
        cards = card_layout()
        for c in cards:
            draw_card(d, c, 0.55)
        card_links(d, cards, LINKS_FULL, 1.0)
        a = ease_out(seg(t, 0.3, 1.4))
        s = 0.9 + 0.1 * a
        f = font("hei", int(150 * s))
        draw_text(d, (W / 2, 250), "注意力", f, mix(MACH_BG, CYAN, a), anchor="ma")
        b = ease_out(seg(t, 1.6, 2.4))
        if b > 0:
            draw_text(d, (W / 2, 430), "Attention", font("mono", 46), mix(MACH_BG, MACH_DIM, b), anchor="ma")
        return add_grain(img)

    return frame


@shot("SH25")
def sh25(dur):
    word = "Transformer"
    def frame(t):
        img, d = canvas(MACH_BG)
        cards = card_layout()
        for c in cards:
            draw_card(d, c, 0.35)
        f = font("mono", 110)
        n = int(min(len(word), t / 0.11))
        shown = word[:n]
        total = text_w(word, f)
        draw_text(d, (W / 2 - total / 2, 300), shown, f, MACH_FG)
        a = ease_out(seg(t, 2.6, 3.4))
        if a > 0:
            draw_text(d, (W / 2, 470), "变换器", font("sans", 56), mix(MACH_BG, AMBER, a), anchor="ma")
            draw_text(d, (W / 2, 780), "把一句话，变换成另一句话", font("sans", 38),
                      mix(MACH_BG, GREY, a), anchor="ma")
        return add_grain(img)

    return frame


@shot("SH26")
def sh26(dur):
    cards = card_layout()
    it = cards[IT]

    def frame(t):
        img, d = canvas(MACH_BG)
        for c in cards:
            draw_card(d, c, 0.3)
        # "它" 卡片高亮
        lit = ease_out(seg(t, 0.2, 0.8))
        hl = dict(it)
        rrect(d, [hl["x"] - 6, hl["y"] - CARD_H / 2 - 6, hl["x"] + hl["w"] + 6, hl["y"] + CARD_H / 2 + 6],
              12, outline=mix(MACH_BG, AMBER, lit), width=4)
        # 四条线依次射出（几乎同时）
        for k, (i, j, w) in enumerate([(IT, 0, 0.25), (IT, 1, 0.9), (IT, 4, 0.85), (IT, 6, 0.55)]):
            st = 1.2 + k * 0.18
            p = ease_out(seg(t, st, st + 0.9))
            if p > 0:
                card_links(d, cards, [(i, j, w)], p)
        return add_grain(img)

    return frame


@shot("SH27")
def sh27(dur):
    cards = card_layout()

    def frame(t):
        img, d = canvas(MACH_BG)
        for c in cards:
            draw_card(d, c, 0.35)
        # 粗细逐帧拉开
        k = ease_out(seg(t, 0.3, 3.0))
        links = [(IT, 1, 0.2 + 0.7 * k), (IT, 4, 0.18 + 0.68 * k), (IT, 6, 0.5), (IT, 0, 0.18)]
        card_links(d, cards, links, 1.0)
        a = ease_out(seg(t, 3.2, 4.2))
        if a > 0:
            draw_text(d, (W / 2, 250), "线越粗，说明关系越重", font("sans", 44),
                      mix(MACH_BG, GREY, a), anchor="ma")
        return add_grain(img)

    return frame


@shot("SH28")
def sh28(dur):
    cards = card_layout()

    def frame(t):
        img, d = canvas(MACH_BG)
        keep = ease_out(seg(t, 0.5, 2.0))
        for i, c in enumerate(cards):
            base = 0.35
            if i not in (IT, 1, 4):
                base = lerp(0.35, 0.12, keep)
            draw_card(d, c, base)
        card_links(d, cards, [(IT, 1, 0.9), (IT, 4, 0.85)], 1.0)
        a = ease_out(seg(t, 2.2, 3.2))
        if a > 0:
            xx = cards[4]["cx"]
            draw_text(d, (xx, 760), "它 = 手提箱", font("sans_b", 62), mix(MACH_BG, AMBER, a), anchor="ma")
        return add_grain(img)

    return frame


@shot("SH29")
def sh29(dur):
    cards = card_layout()

    def frame(t):
        img, d = canvas(MACH_BG)
        pulse = 0.5 + 0.5 * math.sin(t * 3.2)
        on = 1.0 if (t % 1.4) < 0.7 else 0.45
        for c in cards:
            draw_card(d, c, on)
        card_links(d, cards, LINKS_FULL, 1.0)
        a = ease_out(seg(t, 2.0, 3.0))
        if a > 0:
            draw_text(d, (W / 2, 250), "一起做，没有先后", font("sans", 48),
                      mix(MACH_BG, CYAN, a), anchor="ma")
        return add_grain(img)

    return frame


@shot("SH30")
def sh30(dur):
    def frame(t):
        img, d = canvas(MACH_BG)
        n = int(1 + 11 * ease_out(seg(t, 0.2, 5.0)))
        base_y = 880
        cx = 960
        for i in range(n):
            y = base_y - i * 60
            k = i / 11
            c = mix((0x12, 0x30, 0x3A), CYAN, 0.25 + 0.6 * k)
            rrect(d, [cx - 210, y - 46, cx + 210, y], 4, fill=c)
        # 右侧标签
        labels = ["语气", "逻辑", "意图"]
        for i, lb in enumerate(labels):
            a = ease_out(seg(t, 5.2 + i * 0.7, 5.9 + i * 0.7))
            if a > 0:
                y = 400 + i * 150
                draw_text(d, (1450, y), lb, font("sans", 46), mix(MACH_BG, AMBER, a), anchor="ma")
                d.line([(1230, y + 28), (1230 + 160 * a, y + 28)], fill=mix(MACH_BG, AMBER, a * 0.6), width=2)
        return add_grain(img)

    return frame


# ============ 段落 5 ============

@shot("SH31")
def sh31(dur):
    def frame(t):
        img, d = canvas(MACH_BG)
        # 8
        a1 = ease_out(seg(t, 0.2, 0.8))
        if a1 > 0:
            s = 0.7 + 0.3 * a1
            f = font("mono", int(300 * s))
            draw_text(d, (620, 430 + (1 - a1) * 30), "8", f, mix(MACH_BG, AMBER, a1), anchor="ma")
            draw_text(d, (620, 790), "块显卡", font("sans", 44), mix(MACH_BG, GREY, a1), anchor="ma")
        # 3.5
        a2 = ease_out(seg(t, 2.6, 3.2))
        if a2 > 0:
            s = 0.7 + 0.3 * a2
            f = font("mono", int(300 * s))
            draw_text(d, (1300, 430 + (1 - a2) * 30), "3.5", f, mix(MACH_BG, AMBER, a2), anchor="ma")
            draw_text(d, (1300, 790), "天", font("sans", 44), mix(MACH_BG, GREY, a2), anchor="ma")
        return add_grain(img)

    return frame


@shot("SH32")
def sh32(dur):
    def frame(t):
        img, d = canvas(MACH_BG)
        y1, y2 = 420, 640
        lw = 420
        rw = 1100
        k = ease_out(seg(t, 0.2, 1.6))
        # 左：8 卡 3.5 天
        d.rectangle([300, y1, 300 + lw * k, y1 + 64], fill=mix(MACH_BG, CYAN, 0.9))
        draw_text(d, (300, y1 - 56), "这个模型：8 块卡 / 3.5 天", font("sans", 40), MACH_FG)
        # 右：多个模型集成
        k2 = ease_out(seg(t, 1.2, 3.0))
        d.rectangle([300, y2, 300 + rw * k2, y2 + 64], fill=mix(MACH_BG, GREY, 0.55))
        draw_text(d, (300, y2 - 56), "当时最好成绩：好几个模型拼起来", font("sans", 40), mix(MACH_BG, GREY, 1))
        # 高出两个点
        a = ease_out(seg(t, 4.0, 5.0))
        if a > 0:
            draw_text(d, (1450, 560), "+2.0", font("mono", 96), mix(MACH_BG, AMBER, a), anchor="ma")
            draw_text(d, (1450, 660), "BLEU", font("mono", 32), mix(MACH_BG, MACH_DIM, a), anchor="ma")
        return add_grain(img)

    return frame


@shot("SH33")
def sh33(dur):
    def person(d, cx, base_y, h, color):
        head = h * 0.20
        d.ellipse([cx - head / 2, base_y - h, cx + head / 2, base_y - h + head], fill=color)
        d.polygon([(cx - h * 0.17, base_y), (cx + h * 0.17, base_y),
                   (cx + h * 0.12, base_y - h + head + h * 0.06),
                   (cx - h * 0.12, base_y - h + head + h * 0.06)], fill=color)

    def frame(t):
        img, d = canvas(PAPER_BG)
        n = 8
        base_y = 720
        for i in range(n):
            a = ease_out(seg(t, 0.2 + i * 0.28, 0.9 + i * 0.28))
            if a <= 0:
                continue
            cx = 330 + i * 180
            h = 300 + (i % 3) * 22
            person(d, cx, base_y, h * a, INK)
        b = ease_out(seg(t, 3.0, 4.0))
        if b > 0:
            draw_text(d, (W / 2, 822), "2017 · 八个人", font("paper", 48), mix(PAPER_BG, INK_L, b), anchor="ma")
        img = apply_paper(img, 0.12)
        return add_grain(img)

    return frame


# ============ 段落 6 ============

@shot("SH34")
def sh34(dur):
    def frame(t):
        img, d = canvas(MACH_BG)
        k = ease_io(seg(t, 0.2, 4.0))
        # "翻译" 从满屏缩到左上
        s = lerp(5.2, 1.0, k)
        f = font("hei", int(84 * s))
        cx = lerp(W / 2, 430, k)
        cy = lerp(H / 2, 300, k)
        draw_text(d, (cx, cy), "翻译", f, mix(MACH_BG, MACH_FG, 1 - 0.3 * k), anchor="mm")
        # 周围渐渐出现更多能力点
        names = ["写代码", "推理", "对话", "画图", "翻译", "检索", "计算", "规划"]
        for i, nm in enumerate(names):
            a = ease_out(seg(t, 1.6 + i * 0.22, 2.4 + i * 0.22))
            if a <= 0:
                continue
            ang = i * math.pi * 2 / len(names) + 0.3
            px = W / 2 + math.cos(ang) * 560
            py = H / 2 + math.sin(ang) * 300
            draw_text(d, (px, py), nm, font("sans", 38), mix(MACH_BG, MACH_DIM, a), anchor="mm")
        return add_grain(img)

    return frame


@shot("SH35")
def sh35(dur):
    ox, oy = 300, 820

    def frame(t):
        img, d = canvas(MACH_BG)
        d.line([(ox, oy), (1700, oy)], fill=MACH_LINE, width=3)
        d.line([(ox, oy), (ox, 240)], fill=MACH_LINE, width=3)
        draw_text(d, (ox - 30, oy + 20), "模型大小", font("sans", 32), MACH_DIM, anchor="ra")
        draw_text(d, (ox + 20, 210), "等待时间", font("sans", 32), MACH_DIM)
        k = ease_out(seg(t, 0.4, 3.2))
        # 旧：指数上升
        pts = []
        for i in range(int(120 * k)):
            x = ox + i * 11
            y = oy - 20 - (2.718 ** ((x - ox) / 340) - 1) * 26
            if y < 240:
                break
            pts.append((x, y))
        if len(pts) > 1:
            d.line(pts, fill=RED, width=6)
            draw_text(d, (pts[-1][0] + 20, pts[-1][1]), "以前", font("sans", 36), RED)
        # 新：水平
        k2 = ease_out(seg(t, 2.4, 4.4))
        if k2 > 0:
            d.line([(ox, oy - 60), (ox + 1300 * k2, oy - 60)], fill=CYAN, width=6)
            if k2 > 0.9:
                draw_text(d, (ox + 1320, oy - 74), "现在", font("sans", 36), CYAN)
        return add_grain(img)

    return frame


@shot("SH36")
def sh36(dur):
    def frame(t):
        img, d = canvas(MACH_BG)
        x0 = 280
        y1, y2 = 430, 620
        # 上：几千万（极短）
        a = ease_out(seg(t, 0.3, 1.2))
        if a > 0:
            d.rectangle([x0, y1, x0 + max(8, 26 * a), y1 + 64], fill=mix(MACH_BG, AMBER, 1))
            draw_text(d, (x0, y1 - 26), "2017 年 · 几千万", font("sans", 38), mix(MACH_BG, GREY, a))
        # 下：上万亿（很长）
        k = ease_out(seg(t, 2.6, 6.2))
        if k > 0:
            d.rectangle([x0, y2, x0 + 1400 * k, y2 + 64], fill=mix(MACH_BG, CYAN, 0.85))
            draw_text(d, (x0, y2 - 26), "今天 · 上万亿", font("sans", 38), mix(MACH_BG, GREY, k))
        # 倍数
        b = ease_out(seg(t, 6.4, 7.3))
        if b > 0:
            draw_text(d, (1240, 760), "× 10000 还多", font("mono", 84), mix(MACH_BG, AMBER, b), anchor="ma")
        return add_grain(img)

    return frame


@shot("SH37")
def sh37(dur):
    def frame(t):
        img, d = canvas(MACH_BG)
        n = 12
        base_y = 900
        for i in range(n):
            y = base_y - i * 60
            k = i / (n - 1)
            rrect(d, [W / 2 - 210, y - 46, W / 2 + 210, y], 4,
                  fill=mix((0x12, 0x30, 0x3A), CYAN, 0.25 + 0.6 * k))
        labels = ["写代码", "推理", "对话"]
        for i, lb in enumerate(labels):
            a = ease_out(seg(t, 0.6 + i * 0.9, 1.3 + i * 0.9))
            if a <= 0:
                continue
            y = 560 - i * 150
            x = 1490
            rrect(d, [x - 170, y - 46, x + 170, y + 46], 8,
                  fill=mix(MACH_BG, MACH_CARD, a), outline=mix(MACH_BG, CYAN, a * 0.7), width=2)
            draw_text(d, (x, y), lb, font("sans", 40), mix(MACH_BG, MACH_FG, a), anchor="mm")
        a2 = ease_out(seg(t, 3.4, 4.4))
        if a2 > 0:
            draw_text(d, (W / 2, 200), "这些，2017 年的论文里一个字都没提", font("sans", 40),
                      mix(MACH_BG, GREY, a2), anchor="ma")
        return add_grain(img)

    return frame


# ============ 段落 7 ============

@shot("SH38")
def sh38(dur):
    def frame(t):
        img, d = canvas(MACH_BG)
        n = 12
        base_y = 900
        top_y = base_y - (n - 1) * 60
        for i in range(n):
            y = base_y - i * 60
            k = i / (n - 1)
            rrect(d, [W / 2 - 210, y - 46, W / 2 + 210, y], 4,
                  fill=mix((0x12, 0x30, 0x3A), CYAN, 0.25 + 0.6 * k))
        # 裂纹：从塔顶中部向下蔓延
        k = ease_out(seg(t, 1.4, 4.6))
        if k > 0:
            import random
            random.seed(5)
            pts = [(W / 2, top_y - 46)]
            y = top_y - 46
            x = W / 2
            while y < base_y - 200:
                y += 46
                x += random.randint(-26, 26)
                pts.append((x, y))
                if len(pts) > 2 and len(pts) * 46 / (base_y - top_y) > k:
                    break
            if len(pts) > 1:
                d.line(pts, fill=RED, width=4, joint="curve")
        a = ease_out(seg(t, 4.8, 5.8))
        if a > 0:
            draw_text(d, (W / 2, 200), "堆到极限，账算不过来了", font("sans", 44),
                      mix(MACH_BG, GREY, a), anchor="ma")
        return add_grain(img)

    return frame


@shot("SH39")
def sh39(dur):
    n = 36
    cell = 38
    gap = 3
    total = n * (cell + gap) - gap
    x0 = (W - total) / 2
    y0 = (H - total) / 2 - 20

    def frame(t):
        img, d = canvas(MACH_BG)
        k = ease_out(seg(t, 0.2, 5.4))
        cx = cy = (n - 1) / 2
        maxd = math.hypot(cx, cy)
        for r in range(n):
            for c in range(n):
                dist = math.hypot(r - cx, c - cy) / maxd
                if dist > k:
                    continue
                # 颜色从青到红
                col = mix(CYAN, RED, clamp((dist - 0.25) / 0.75))
                x = x0 + c * (cell + gap)
                y = y0 + r * (cell + gap)
                d.rectangle([x, y, x + cell, y + cell], fill=col)
        a = ease_out(seg(t, 5.6, 6.6))
        if a > 0:
            draw_text(d, (W / 2, 130), "一百万字 → 一万亿次比较", font("sans", 44),
                      mix(MACH_BG, MACH_FG, a * 0.8), anchor="ma")
        return add_grain(img)

    return frame


@shot("SH40")
def sh40(dur):
    def frame(t):
        img, d = canvas(MACH_BG)
        y = 600
        d.line([(300, y), (1640, y)], fill=MACH_LINE, width=4)
        for i, yr in enumerate(["2025", "2026"]):
            a = ease_out(seg(t, 0.3 + i * 1.2, 1.1 + i * 1.2))
            if a <= 0:
                continue
            x = 720 + i * 400
            d.ellipse([x - 20, y - 20, x + 20, y + 20], fill=mix(MACH_BG, CYAN, a))
            draw_text(d, (x, y + 50), yr, font("mono", 40), mix(MACH_BG, AMBER, a), anchor="ma")
        b = ease_out(seg(t, 2.6, 3.6))
        if b > 0:
            draw_text(d, (W / 2, 420), "都在做同一件事：少算一点", font("sans", 56),
                      mix(MACH_BG, MACH_FG, b), anchor="ma")
        return add_grain(img)

    return frame


@shot("SH41")
def sh41(dur):
    def frame(t):
        img, d = canvas(MACH_BG)
        cell = 46
        gap = 6
        cols, rows = 12, 7
        tw = cols * (cell + gap)
        th = rows * (cell + gap)
        x0 = (W - tw) / 2
        y0 = (H - th) / 2
        left = Image.new("RGB", (W, H), MACH_BG)
        dl = ImageDraw.Draw(left)
        for r in range(rows):
            for c in range(cols):
                x = x0 + c * (cell + gap)
                y = y0 + r * (cell + gap)
                dl.rectangle([x, y, x + cell, y + cell],
                             fill=CYAN if (r + c) % 3 else CYAN_D)
        # 右半模糊
        half = int(W * 0.5)
        lft = left.crop((0, 0, half, H))
        rgt = left.crop((half, 0, W, H)).filter(ImageFilter.GaussianBlur(14))
        img.paste(lft, (0, 0))
        img.paste(rgt, (half, 0))
        d = ImageDraw.Draw(img)
        a = ease_out(seg(t, 1.4, 2.6))
        if a > 0:
            d.line([(half, 100), (half, H - 100)], fill=mix(MACH_BG, MACH_DIM, a), width=2)
            draw_text(d, (half - 320, 150), "开源的", font("sans", 40), mix(MACH_BG, CYAN, a), anchor="ma")
            draw_text(d, (half + 320, 150), "闭源的", font("sans", 40), mix(MACH_BG, MACH_DIM, a), anchor="ma")
        return add_grain(img)

    return frame


KEEP16 = None


@shot("SH42")
def sh42(dur):
    import random
    random.seed(21)
    cols, rows = 32, 28
    cell, gap = 24, 6
    tw = cols * (cell + gap) - gap
    th = rows * (cell + gap) - gap
    x0 = (W - tw) / 2
    y0 = 150
    idx = list(range(cols * rows))
    random.shuffle(idx)
    keep = set(idx[:16])
    order = [i for i in idx if i not in keep]

    def frame(t):
        img, d = canvas(MACH_BG)
        off = ease_out(seg(t, 1.6, 8.4))
        killed = int(len(order) * off)
        off_set = set(order[:killed])
        for i in range(cols * rows):
            r, c = divmod(i, cols)
            x = x0 + c * (cell + gap)
            y = y0 + r * (cell + gap)
            if i in off_set:
                col = (0x11, 0x15, 0x1B)
            elif i in keep:
                col = CYAN
            else:
                col = (0x1E, 0x25, 0x2E)
            d.rectangle([x, y, x + cell, y + cell], fill=col)
        if off > 0.98:
            for i in keep:
                r, c = divmod(i, cols)
                x = x0 + c * (cell + gap)
                y = y0 + r * (cell + gap)
                d.rectangle([x - 5, y - 5, x + cell + 5, y + cell + 5], outline=CYAN, width=2)
        a = ease_out(seg(t, 0.3, 1.0))
        draw_text(d, (W / 2, 90), "896 个专家", font("sans", 42), mix(MACH_BG, MACH_DIM, a), anchor="ma")
        return add_grain(img)

    return frame


@shot("SH43")
def sh43(dur):
    def frame(t):
        img, d = canvas(MACH_BG)
        n = 16
        cw, gap = 60, 22
        tw = n * cw + (n - 1) * gap
        x = (W - tw) / 2
        for i in range(n):
            k = ease_out(seg(t, 0.2 + i * 0.09, 0.6 + i * 0.09))
            if k <= 0:
                continue
            d.rounded_rectangle([x, 420 - 30 * k, x + cw, 420 + 30 * k], radius=6,
                                fill=mix(MACH_BG, CYAN, 0.9))
            x += cw + gap
        a = ease_out(seg(t, 2.2, 3.2))
        if a > 0:
            draw_text(d, (W / 2, 300), "896 里选 16", font("sans", 52), mix(MACH_BG, MACH_FG, a), anchor="ma")
            draw_text(d, (W / 2, 560), "2.8 万亿", font("mono", 120), mix(MACH_BG, AMBER, a), anchor="ma")
            draw_text(d, (W / 2, 700), "总参数", font("sans", 40), mix(MACH_BG, GREY, a), anchor="ma")
        return add_grain(img)

    return frame


@shot("SH44")
def sh44(dur):
    def frame(t):
        img, d = canvas(MACH_BG)
        bw, bh = 980, 110
        gapv = 26
        y0 = 300
        for i in range(4):
            y = y0 + i * (bh + gapv)
            a = ease_out(seg(t, 0.2 + i * 0.25, 0.9 + i * 0.25))
            if a <= 0:
                continue
            note = i < 3
            edge = mix(MACH_BG, CYAN if note else AMBER, a * 0.8)
            rrect(d, [W / 2 - bw / 2, y, W / 2 + bw / 2, y + bh], 10,
                  fill=mix(MACH_BG, MACH_CARD, a), outline=edge, width=2)
            # 图标
            ix, iy = W / 2 - bw / 2 + 60, y + bh / 2
            col = mix(MACH_BG, CYAN if note else AMBER, a)
            if note:
                d.rectangle([ix - 22, iy - 26, ix + 22, iy + 26], outline=col, width=3)
                for j in range(3):
                    d.line([(ix - 14, iy - 12 + j * 12), (ix + 14, iy - 12 + j * 12)], fill=col, width=2)
            else:
                d.line([(ix, iy - 26), (ix, iy + 26)], fill=col, width=3)
                d.line([(ix - 34, iy - 20), (ix, iy - 26)], fill=col, width=3)
                d.line([(ix + 34, iy - 20), (ix, iy - 26)], fill=col, width=3)
                d.line([(ix - 34, iy + 20), (ix, iy + 26)], fill=col, width=3)
                d.line([(ix + 34, iy + 20), (ix, iy + 26)], fill=col, width=3)
            draw_text(d, (ix + 70, iy - 22), "记笔记" if note else "翻原文", font("sans", 34),
                      mix(MACH_BG, MACH_FG, a))
            # 右侧线条长度
            lx = W / 2 + 120
            if note:
                kk = ease_out(seg(t, 1.6 + i * 0.5, 2.3 + i * 0.5))
                for j in range(3):
                    d.line([(lx + 60 + j * 40, iy - 16 + j * 16),
                            (lx + 60 + j * 40 + 200 * kk, iy - 16 + j * 16)],
                           fill=mix(MACH_BG, MACH_DIM, a), width=6)
            else:
                d.line([(lx, iy), (lx + 480, iy)], fill=mix(MACH_BG, AMBER, a * 0.8), width=8)
        b = ease_out(seg(t, 6.2, 7.2))
        if b > 0:
            draw_text(d, (W / 2, 852), "三层压缩记笔记，一层回头核对", font("sans", 44),
                      mix(MACH_BG, GREY, b), anchor="ma")
        return add_grain(img)

    return frame


@shot("SH45")
def sh45(dur):
    def frame(t):
        img, d = canvas(MACH_BG)
        pw, ph = 420, 570
        # 一叠纸
        for i in range(4, 0, -1):
            x = W / 2 - pw / 2 + i * 8
            y = 250 + i * 6
            d.rectangle([x, y, x + pw, y + ph], fill=(0x12, 0x17, 0x1E))
        d.rectangle([W / 2 - pw / 2, 250, W / 2 + pw / 2, 250 + ph], fill=(0xF7, 0xF3, 0xEA))
        # 页面线条
        for i in range(14):
            d.rectangle([W / 2 - pw / 2 + 40, 300 + i * 34, W / 2 + pw / 2 - 60, 304 + i * 34],
                        fill=(0xDD, 0xD6, 0xC6))
        # 页码
        a = ease_out(seg(t, 0.6, 1.6))
        draw_text(d, (W / 2, 880), "第 3 页", font("sans", 46), mix(MACH_BG, AMBER, a), anchor="ma")
        # 付款条件行高亮
        b = ease_out(seg(t, 2.2, 3.2))
        if b > 0:
            yy = 300 + 5 * 34
            d.rectangle([W / 2 - pw / 2 + 40, yy - 6, W / 2 - pw / 2 + 40 + (pw - 100) * b, yy + 26],
                        fill=mix(MACH_BG, AMBER, 0.22))
            d.line([(W / 2 - pw / 2 + 40, yy + 28), (W / 2 - pw / 2 + 40 + (pw - 100) * b, yy + 28)],
                   fill=mix(MACH_BG, AMBER, b), width=4)
        c = ease_out(seg(t, 3.4, 4.4))
        if c > 0:
            draw_text(d, (W / 2, 848), "翻到最后一页，还记得付款条件", font("sans", 38),
                      mix(MACH_BG, GREY, c), anchor="ma")
        return add_grain(img)

    return frame


@shot("SH46")
def sh46(dur):
    def frame(t):
        img, d = canvas(MACH_BG)
        cx, cy = W / 2, 480
        a = ease_out(seg(t, 0.2, 1.0))
        # 文件夹
        d.rounded_rectangle([cx - 150, cy - 100, cx + 150, cy + 110], radius=10,
                            outline=mix(MACH_BG, CYAN, a), width=4)
        d.line([(cx - 150, cy - 46), (cx + 150, cy - 46)], fill=mix(MACH_BG, CYAN, a * 0.6), width=3)
        # 下载箭头
        k = ease_out(seg(t, 1.0, 2.2))
        if k > 0:
            d.line([(cx, cy - 200), (cx, cy - 200 + 120 * k)], fill=mix(MACH_BG, AMBER, k), width=6)
            if k > 0.9:
                d.polygon([(cx, cy - 62), (cx - 20, cy - 92), (cx + 20, cy - 92)],
                          fill=mix(MACH_BG, AMBER, k))
        b = ease_out(seg(t, 2.6, 3.6))
        if b > 0:
            draw_text(d, (cx, 700), "开源：能下载，能看见里面怎么搭的", font("sans", 46),
                      mix(MACH_BG, MACH_FG, b), anchor="ma")
        return add_grain(img)

    return frame


# ============ 段落 8：产品卡 ============

CARD_W, CARD_H2 = 470, 640


def product_card(d, cx, cy, w, h, title, tag, body, alpha=1.0, flip=0.0, back_text=None):
    """flip: 0 正面, 1 背面（中间经过侧面）。"""
    cw = w * abs(math.cos(flip * math.pi))
    if cw < 6:
        return
    x0, y0 = cx - cw / 2, cy - h / 2
    showing_back = flip > 0.5
    edge = mix(MACH_BG, MACH_LINE, alpha)
    rrect(d, [x0, y0, x0 + cw, y0 + h], 16, fill=mix(MACH_BG, (0x0F, 0x13, 0x19), alpha),
          outline=edge, width=2)
    if showing_back:
        draw_text(d, (cx, cy - 20), "内部设计", font("sans", 30), mix(MACH_BG, MACH_DIM, alpha), anchor="mm")
        draw_text(d, (cx, cy + 34), "未公开", font("sans_b", 44), mix(MACH_BG, MACH_DIM, alpha), anchor="mm")
        return
    if cw < w * 0.55:
        return
    k = (cw / w - 0.55) / 0.45
    draw_text(d, (cx, y0 + 54), title, font("sans_b", 40), mix(MACH_BG, MACH_FG, alpha * k), anchor="mm")
    if tag:
        draw_text(d, (cx, y0 + h - 54), tag, font("sans", 28), mix(MACH_BG, CYAN, alpha * k), anchor="mm")
    if body:
        body(d, x0 + 28, y0 + 110, cw - 56, h - 200, alpha * k, cx)


def body_lines(d, x, y, w, h, a, cx):
    for i in range(4):
        d.rectangle([x, y + i * 40, x + w - (60 if i % 3 == 2 else 0), y + 8 + i * 40],
                    fill=mix(MACH_BG, MACH_DIM, a * 0.7))


@shot("SH47")
def sh47(dur):
    titles = ["GPT-6", "Claude Fable", "Gemini 4"]

    def frame(t):
        img, d = canvas(MACH_BG)
        for i in range(3):
            a = ease_out(seg(t, 0.2 + i * 0.35, 1.1 + i * 0.35))
            if a <= 0:
                continue
            cx = W / 2 + (i - 1) * (CARD_W + 60)
            cy = 540 + (1 - a) * 90
            product_card(d, cx, cy, CARD_W, CARD_H2, titles[i], "", body_lines, a)
        b = ease_out(seg(t, 2.4, 3.4))
        if b > 0:
            draw_text(d, (W / 2, 850), "三种绝活，三种不同的「贵」", font("sans", 44),
                      mix(MACH_BG, GREY, b), anchor="ma")
        return add_grain(img)

    return frame


@shot("SH48")
def sh48(dur):
    def frame(t):
        img, d = canvas(MACH_BG)
        w, h = 980, 520
        x0, y0 = W / 2 - w / 2, 260
        rrect(d, [x0, y0, x0 + w, y0 + h], 14, fill=(0x0F, 0x13, 0x19), outline=MACH_LINE, width=2)
        draw_text(d, (W / 2, y0 - 40), "GPT-6", font("sans_b", 40), MACH_FG, anchor="ma")
        # 前半：旧做法，转圈空白
        if t < 4.6:
            a = 1 - ease_io(seg(t, 4.0, 4.6))
            ang = (t * 300) % 360
            d.arc([W / 2 - 26, y0 + h / 2 - 26, W / 2 + 26, y0 + h / 2 + 26], ang, ang + 260,
                  fill=mix(MACH_BG, MACH_DIM, a), width=5)
            draw_text(d, (W / 2, y0 + h / 2 + 90), "等它想完", font("sans", 36),
                      mix(MACH_BG, MACH_DIM, a), anchor="ma")
        # 后半：一行行滚出
        k = ease_out(seg(t, 4.4, 5.0))
        if k > 0:
            n = int((t - 4.4) * 2.2)
            for i in range(min(n, 12)):
                yy = y0 + 60 + i * 34
                if yy > y0 + h - 40:
                    break
                ww = 620 if i % 4 != 3 else 420
                d.rectangle([x0 + 50, yy, x0 + 50 + ww * k, yy + 12],
                            fill=mix(MACH_BG, MACH_FG, 0.75 * k))
            draw_text(d, (W / 2, y0 + h + 40), "一边想，一边往外给", font("sans", 36),
                      mix(MACH_BG, CYAN, k), anchor="ma")
        return add_grain(img)

    return frame


@shot("SH49")
def sh49(dur):
    def frame(t):
        img, d = canvas(MACH_BG)
        # 背景齿轮（虚化）
        gear(d, 400, 700, 260, teeth=16, color=(0x16, 0x1C, 0x24), width=12, phase=t * 0.2)
        gear(d, 1580, 340, 190, teeth=14, color=(0x14, 0x1A, 0x21), width=10, phase=-t * 0.25)
        a = ease_out(seg(t, 0.6, 1.6))
        draw_text(d, (W / 2, 400), "12", font("mono", 300), mix(MACH_BG, AMBER, a), anchor="mm")
        draw_text(d, (W / 2, 590), "亿 / 每周", font("sans", 52), mix(MACH_BG, GREY, a), anchor="mm")
        b = ease_out(seg(t, 4.0, 5.0))
        if b > 0:
            draw_text(d, (W / 2, 800), "它不缺算力，缺的是你愿意等", font("sans", 44),
                      mix(MACH_BG, MACH_FG, b), anchor="ma")
        return add_grain(img)

    return frame


@shot("SH50")
def sh50(dur):
    icons = ["</>", "¥", "⚗"]
    labels = ["写代码", "金融", "科学计算"]

    def frame(t):
        img, d = canvas(MACH_BG)
        w, h = 980, 460
        x0, y0 = W / 2 - w / 2, 300
        a = ease_out(seg(t, 0.1, 0.9))
        rrect(d, [x0, y0, x0 + w, y0 + h], 14, fill=(0x0F, 0x13, 0x19), outline=MACH_LINE, width=2)
        draw_text(d, (W / 2, y0 - 40), "Claude Fable", font("sans_b", 40), mix(MACH_BG, MACH_FG, a), anchor="ma")
        for i in range(3):
            k = ease_out(seg(t, 0.6 + i * 0.5, 1.3 + i * 0.5))
            if k <= 0:
                continue
            cx = W / 2 + (i - 1) * 300
            cy = y0 + h / 2 - 20
            d.ellipse([cx - 70, cy - 70, cx + 70, cy + 70], outline=mix(MACH_BG, CYAN, k * 0.8), width=3)
            draw_text(d, (cx, cy - 22), ["{ }", "¥", "H₂O"][i], font("sans", 48),
                      mix(MACH_BG, MACH_FG, k), anchor="mm")
            draw_text(d, (cx, cy + 110), labels[i], font("sans", 34), mix(MACH_BG, GREY, k), anchor="ma")
        return add_grain(img)

    return frame


@shot("SH51")
def sh51(dur):
    def frame(t):
        img, d = canvas(MACH_BG)
        w, h = 1000, 520
        x0, y0 = W / 2 - w / 2, 260
        err = seg(t, 1.8, 2.3)
        edge = mix(MACH_LINE, RED, err)
        rrect(d, [x0, y0, x0 + w, y0 + h], 12, fill=(0x0C, 0x10, 0x15), outline=edge, width=3 if err > 0 else 2)
        rows = [
            "function charge(user, amount) {",
            "  const total = amount * 1.06",
            "  return pay(user, total)",
            "}",
        ]
        f = font("mono", 36)
        col = mix(MACH_FG, RED, err * 0.5)
        for i, ln in enumerate(rows):
            draw_text(d, (x0 + 60, y0 + 90 + i * 62), ln, f, col if err > 0 else MACH_FG)
            draw_text(d, (x0 + 30, y0 + 90 + i * 62), str(i + 1), font("mono", 24), MACH_DIM)
        # 缺失处红圈
        if err > 0:
            d.ellipse([x0 + 60 + 25 * 13 - 30, y0 + 90 + 62 - 22, x0 + 60 + 25 * 13 + 30, y0 + 90 + 62 + 34],
                      outline=RED, width=3)
            draw_text(d, (W / 2, y0 + h + 60), "少一个分号，整段跑不起来", font("sans", 42),
                      mix(MACH_BG, RED, err), anchor="ma")
        return add_grain(img)

    return frame


@shot("SH52")
def sh52(dur):
    def frame(t):
        img, d = canvas(MACH_BG)
        pw, ph = 420, 620
        # 两页文档
        for side, ox in ((-1, -300), (1, 300)):
            x = W / 2 + ox - pw / 2
            y = 220
            d.rectangle([x, y, x + pw, y + ph], fill=(0xF7, 0xF3, 0xEA))
            for i in range(13):
                d.rectangle([x + 36, y + 60 + i * 38, x + pw - 50, y + 66 + i * 38], fill=(0xDD, 0xD6, 0xC6))
        a = ease_out(seg(t, 1.2, 2.0))
        if a > 0:
            for ox in (-300, 300):
                x = W / 2 + ox
                d.rectangle([x - 90, 430, x + 90, 480], fill=mix(MACH_BG, AMBER, 0.25 * a))
                draw_text(d, (x, 455), "1.2 亿", font("sans", 40), mix(MACH_BG, AMBER, a), anchor="mm")
            # 连线
            k = ease_out(seg(t, 2.2, 3.0))
            if k > 0:
                d.line([(W / 2 - 210, 455), (W / 2 - 210 + 420 * k, 455)], fill=mix(MACH_BG, RED, k), width=4)
        b = ease_out(seg(t, 3.4, 4.4))
        if b > 0:
            draw_text(d, (W / 2, 900), "几十万字的材料，把对不上的地方挑出来", font("sans", 40),
                      mix(MACH_BG, GREY, b), anchor="ma")
        return add_grain(img)

    return frame


@shot("SH53")
def sh53(dur):
    def frame(t):
        img, d = canvas(MACH_BG)
        w, h = 1000, 400
        x0, y0 = W / 2 - w / 2, 330
        rrect(d, [x0, y0, x0 + w, y0 + h], 14, fill=(0x0F, 0x13, 0x19), outline=MACH_LINE, width=2)
        draw_text(d, (W / 2, y0 - 40), "Gemini 4", font("sans_b", 40), MACH_FG, anchor="ma")
        # 进度条跨四天
        k = ease_out(seg(t, 0.5, 5.0))
        d.rounded_rectangle([x0 + 60, y0 + 150, x0 + w - 60, y0 + 190], radius=20, fill=(0x14, 0x1A, 0x21))
        d.rounded_rectangle([x0 + 60, y0 + 150, x0 + 60 + (w - 120) * k, y0 + 190], radius=20, fill=CYAN)
        days = ["周一", "周二", "周三", "周四"]
        for i, dd in enumerate(days):
            xx = x0 + 60 + (w - 120) * i / 3
            draw_text(d, (xx, y0 + 230), dd, font("sans", 30), MACH_DIM, anchor="ma")
        a = ease_out(seg(t, 5.2, 6.0))
        if a > 0:
            draw_text(d, (W / 2, y0 + h + 60), "一个任务，连着跑几天", font("sans", 40),
                      mix(MACH_BG, GREY, a), anchor="ma")
        return add_grain(img)

    return frame


@shot("SH54")
def sh54(dur):
    def frame(t):
        img, d = canvas(MACH_BG)
        a = ease_out(seg(t, 0.3, 1.1))
        if a > 0:
            s = 0.85 + 0.15 * a
            draw_text(d, (760, 470), "$2", font("mono", int(200 * s)), mix(MACH_BG, AMBER, a), anchor="mm")
            draw_text(d, (760, 640), "每百万字 · 输入", font("sans", 40), mix(MACH_BG, GREY, a), anchor="ma")
        b = ease_out(seg(t, 2.2, 3.0))
        if b > 0:
            draw_text(d, (1300, 500), "$10", font("mono", 110), mix(MACH_BG, MACH_DIM, b), anchor="mm")
            draw_text(d, (1300, 640), "输出", font("sans", 36), mix(MACH_BG, MACH_DIM, b), anchor="ma")
        c = ease_out(seg(t, 4.0, 5.0))
        if c > 0:
            # 硬币
            yy = lerp(200, 820, ease_in(seg(t, 4.0, 4.7)))
            if t > 4.7:
                yy = 820 - 40 * abs(math.sin((t - 4.7) * 6)) * max(0, 1 - (t - 4.7))
            d.ellipse([960 - 34, yy - 34, 960 + 34, yy + 34], outline=mix(MACH_BG, AMBER, c), width=4)
            draw_text(d, (W / 2, 850), "把「记得多」做成了白菜价", font("sans", 40),
                      mix(MACH_BG, MACH_FG, c), anchor="ma")
        return add_grain(img)

    return frame


@shot("SH55")
def sh55(dur):
    def frame(t):
        img, d = canvas(MACH_BG)
        items = ["省等待", "省出错", "省钱"]
        for i in range(3):
            a = ease_out(seg(t, 0.2 + i * 0.4, 0.9 + i * 0.4))
            if a <= 0:
                continue
            cx = W / 2 + (i - 1) * 460
            cy = 340
            d.ellipse([cx - 90, cy - 90, cx + 90, cy + 90], outline=mix(MACH_BG, CYAN, a * 0.8), width=3)
            draw_text(d, (cx, cy), items[i], font("sans", 38), mix(MACH_BG, MACH_FG, a), anchor="mm")
            # 向下收束
            k = ease_out(seg(t, 2.2 + i * 0.2, 3.4 + i * 0.2))
            if k > 0:
                line_bezier(d, (cx, cy + 100), (cx, 720), (W / 2, 760),
                            mix(MACH_BG, CYAN, 0.5 * k), width=3)
        b = ease_out(seg(t, 4.2, 5.2))
        if b > 0:
            draw_text(d, (W / 2, 830), "省的是同一笔账：注意力算不完的账", font("sans", 46),
                      mix(MACH_BG, AMBER, b), anchor="ma")
        return add_grain(img)

    return frame


@shot("SH56")
def sh56(dur):
    titles = ["GPT-6", "Claude Fable", "Gemini 4"]

    def frame(t):
        img, d = canvas(MACH_BG)
        for i in range(3):
            cx = W / 2 + (i - 1) * (CARD_W + 60)
            flip = clamp((t - 0.6 - i * 0.25) / 0.9)
            product_card(d, cx, 540, CARD_W, CARD_H2, titles[i], "", body_lines, 1.0, flip)
        return add_grain(img)

    return frame


@shot("SH57")
def sh57(dur):
    def frame(t):
        img, d = canvas(MACH_BG)
        rows = ["能干什么", "跑分多少", "多少钱一百万 token"]
        for i, r in enumerate(rows):
            a = ease_out(seg(t, 0.2 + i * 0.7, 0.9 + i * 0.7))
            if a <= 0:
                continue
            y = 360 + i * 150
            draw_text(d, (420, y), r, font("sans", 44), mix(MACH_BG, MACH_FG, a))
            # 空白虚线框
            dx0, dx1 = 900, 1420
            x = dx0
            while x < dx1:
                d.line([(x, y + 26), (min(x + 14, dx1), y + 26)], fill=mix(MACH_BG, MACH_DIM, a), width=2)
                x += 26
            d.line([(dx0, y + 8), (dx0, y + 44)], fill=mix(MACH_BG, MACH_DIM, a), width=2)
            d.line([(dx1, y + 8), (dx1, y + 44)], fill=mix(MACH_BG, MACH_DIM, a), width=2)
        return add_grain(img)

    return frame


@shot("SH58")
def sh58(dur):
    def frame(t):
        img, d = canvas(MACH_BG)
        lines = ["竞争", "安全", "工程上太复杂，说不清"]
        draw_text(d, (W / 2, 360), "这不是批评", font("sans_b", 52), MACH_FG, anchor="ma")
        for i, ln in enumerate(lines):
            a = ease_out(seg(t, 0.8 + i * 0.7, 1.5 + i * 0.7))
            if a <= 0:
                continue
            draw_text(d, (W / 2, 520 + i * 90), ln, font("sans", 34),
                      mix(MACH_BG, MACH_DIM, a), anchor="ma")
        return add_grain(img)

    return frame


# ============ 段落 9 ============

@shot("SH59")
def sh59(dur):
    import random
    random.seed(9)
    blocks = [(random.randint(80, W - 300), random.randint(80, H - 260),
               random.randint(160, 340), random.randint(90, 200)) for _ in range(18)]

    def frame(t):
        img, d = canvas(MACH_BG)
        k = ease_io(seg(t, 0.4, 4.0))
        for (x, y, w, h) in blocks:
            d.rounded_rectangle([x, y, x + w, y + h], radius=16, fill=mix(MACH_BG, (0x16, 0x1B, 0x22), k * 0.9))
        # 论文页
        pw, ph = 520, 700
        x0, y0 = W / 2 - pw / 2, H / 2 - ph / 2
        alpha = 1 - 0.55 * k
        d.rectangle([x0, y0, x0 + pw, y0 + ph], fill=mix(MACH_BG, (0xF7, 0xF3, 0xEA), alpha))
        draw_text(d, (W / 2, y0 + 130), "Attention Is All", font("paper", 42),
                  mix(MACH_BG, INK, alpha), anchor="ma")
        draw_text(d, (W / 2, y0 + 182), "You Need", font("paper", 42), mix(MACH_BG, INK, alpha), anchor="ma")
        for i in range(8):
            d.rectangle([x0 + 40, y0 + 300 + i * 28, x0 + pw - 50 - (50 if i % 3 == 2 else 0),
                         y0 + 304 + i * 28], fill=mix(MACH_BG, (0xDD, 0xD6, 0xC6), alpha))
        a = ease_out(seg(t, 4.6, 5.6))
        if a > 0:
            draw_text(d, (W / 2, 852), "九年后，这句话一半成了现实，一半被改写", font("sans", 40),
                      mix(MACH_BG, MACH_FG, a), anchor="ma")
        return add_grain(img)

    return frame


@shot("SH60")
def sh60(dur):
    def frame(t):
        img, d = canvas(MACH_BG)
        half = W // 2
        # 左：词网
        cards = card_layout(y=540)
        for c in cards:
            c2 = dict(c)
            c2["x"] = (c["x"] - 300) * 0.62
            c2["w"] = c["w"] * 0.62
            c2["cx"] = c2["x"] + c2["w"] / 2
            draw_card(d, c2, 0.5, fs=30, h=68)
        # 右：过曝格子
        cell, gap = 30, 5
        cols = 14
        tw = cols * (cell + gap)
        x0 = half + 100
        y0 = 300
        for r in range(10):
            for c in range(cols):
                x = x0 + c * (cell + gap)
                y = y0 + r * (cell + gap)
                if x + cell > W - 60:
                    break
                d.rectangle([x, y, x + cell, y + cell], fill=(0x2A, 0x6A, 0x66))
        overlay = Image.new("RGB", (half, H), (0xF5, 0xF2, 0xEC))
        img.paste(Image.blend(img.crop((half, 0, W, H)), overlay, 0.62), (half, 0))
        d = ImageDraw.Draw(img)
        a = ease_out(seg(t, 1.0, 2.0))
        if a > 0:
            draw_text(d, (half // 2, 880), "注意力还在", font("sans", 40), mix(MACH_BG, MACH_FG, a), anchor="ma")
            draw_text(d, (half + half // 2, 880), "但已经不够用", font("sans", 40), (0x6B, 0x6A, 0x64), anchor="ma")
        return add_grain(img)

    return frame


@shot("SH61")
def sh61(dur):
    import random
    random.seed(31)
    text = "Transformer"
    f = font("mono", 120)

    def frame(t):
        img, d = canvas(MACH_BG)
        k = ease_io(seg(t, 0.8, 5.6))
        # 文字
        tmp = Image.new("RGB", (W, H), MACH_BG)
        dt = ImageDraw.Draw(tmp)
        total = text_w(text, f)
        draw_text(dt, (W / 2 - total / 2, 480), text, f, MACH_FG)
        # 粒子溶解：用噪声遮罩挖掉一部分
        if k > 0:
            mask = Image.new("L", (W, H), 255)
            dm = ImageDraw.Draw(mask)
            n = int(2600 * k)
            for _ in range(n):
                px = random.randint(int(W / 2 - total / 2), int(W / 2 + total / 2))
                py = random.randint(455, 625)
                r = random.randint(2, 7)
                dm.ellipse([px - r, py - r + k * 170, px + r, py + r + k * 170], fill=0)
            black = Image.new("RGB", (W, H), MACH_BG)
            tmp = Image.composite(tmp, black, mask)
            img.paste(tmp, (0, 0))
        d = ImageDraw.Draw(img)
        a = ease_out(seg(t, 5.4, 6.4))
        if a > 0:
            draw_text(d, (W / 2, 820), "字还在，但看不清了", font("sans", 42),
                      mix(MACH_BG, MACH_DIM, a), anchor="ma")
        return add_grain(img)

    return frame


@shot("SH62")
def sh62(dur):
    def frame(t):
        img, d = canvas(MACH_BG)
        a = ease_out(seg(t, 0.6, 1.8))
        if a > 0:
            draw_text(d, (W / 2, 500), "被稀释的架构", font("sans_b", 96), mix(MACH_BG, MACH_FG, a), anchor="ma")
            draw_text(d, (W / 2, 640), "Transformer 九年", font("sans", 34), mix(MACH_BG, MACH_DIM, a), anchor="ma")
        return add_grain(img)

    return frame
