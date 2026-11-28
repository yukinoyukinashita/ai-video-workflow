"""修补两张有瑕疵的静帧。

1) S01-07_rubythroat.png：右上有一团白色雾状生成瑕疵，用背景拟合 + 噪点回填修掉。
2) S01-12a_dotglass.png：点阵太小看不清，裁近并微提对比。

原图先备份到 05_Assets/generated_assets/_raw/，可反复重跑。
"""

from __future__ import annotations

import shutil
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
GEN = ROOT / "VideoProjects" / "Project_001_城市里的候鸟" / "05_Assets" / "generated_assets"
RAW = GEN / "_raw"


def backup(p: Path) -> Path:
    RAW.mkdir(parents=True, exist_ok=True)
    dst = RAW / p.name
    if not dst.exists():
        shutil.copy2(p, dst)
    return dst


# ---------------- 1. 去白雾 ----------------
def haze_mask(arr: np.ndarray) -> np.ndarray:
    """白雾是一团半透明的雾，边界很虚，靠阈值只能抓到芯。

    直接按位置圈两个椭圆把整团雾（含右侧拖尾）盖住，宁可多盖一点。
    """
    h, w = arr.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    # 坐标按 1280x720 标定，再按实际尺寸缩放
    sx, sy = w / 1280.0, h / 720.0
    x, y = xx / sx, yy / sy
    main = ((x - 415) / 300.0) ** 2 + ((y - 248) / 250.0) ** 2 <= 1
    tail = ((x - 590) / 150.0) ** 2 + ((y - 252) / 95.0) ** 2 <= 1
    return main | tail


def _jacobi(img: np.ndarray, mask: np.ndarray, iters: int) -> np.ndarray:
    """把遮罩区当成一块洞，用周围像素往里扩散（拉普拉斯填充）。"""
    out = img.copy()
    m = mask[..., None]
    for _ in range(iters):
        up = np.roll(out, 1, axis=0)
        dn = np.roll(out, -1, axis=0)
        lf = np.roll(out, 1, axis=1)
        rt = np.roll(out, -1, axis=1)
        avg = (up + dn + lf + rt) * 0.25
        out = np.where(m, avg, out)
    return out


def laplace_fill(arr: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """多尺度扩散：粗分辨率先收敛，再逐级放大细化，避免大洞中间发灰。"""
    h, w, _ = arr.shape
    src = Image.fromarray(arr.astype(np.uint8))
    msk = Image.fromarray((mask * 255).astype(np.uint8))
    levels = [8, 4, 2]
    prev = None
    for lv in levels:
        sw, sh = max(4, w // lv), max(4, h // lv)
        small = np.asarray(src.resize((sw, sh), Image.BILINEAR), dtype=np.float32)
        msmall = np.asarray(msk.resize((sw, sh), Image.NEAREST)) > 127
        if prev is None:
            # 初值：用未遮罩区域的平均色铺满
            small[msmall] = small[~msmall].mean(axis=0)
        else:
            up = np.asarray(
                Image.fromarray(np.clip(prev, 0, 255).astype(np.uint8)).resize((sw, sh), Image.BILINEAR),
                dtype=np.float32,
            )
            small[msmall] = up[msmall]
        prev = _jacobi(small, msmall, 260)
    filled = np.asarray(
        Image.fromarray(np.clip(prev, 0, 255).astype(np.uint8)).resize((w, h), Image.BILINEAR),
        dtype=np.float32,
    )
    return filled


def grain_std(arr: np.ndarray, mask: np.ndarray) -> float:
    """量一下干净区域的颗粒强度，回填时补同样的颗粒。"""
    box = np.asarray(
        Image.fromarray(arr.astype(np.uint8)).filter(ImageFilter.BoxBlur(2)), dtype=np.float32
    )
    diff = (arr.astype(np.float32) - box).mean(axis=2)
    clean = ~mask
    return float(np.std(diff[clean]))


def fix_haze(p: Path) -> None:
    backup(p)
    im = Image.open(RAW / p.name).convert("RGB")
    arr = np.asarray(im)
    m = haze_mask(arr)
    print(f"   遮罩覆盖 {m.mean() * 100:.1f}% 画面")
    filled = laplace_fill(arr, m)
    g = grain_std(arr, m)
    print(f"   干净区颗粒强度 {g:.2f}")
    rng = np.random.default_rng(7)
    filled += rng.normal(0, g * 0.9, filled.shape)
    # 羽化混合，避免硬边
    alpha = np.asarray(
        Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(14))
    ).astype(np.float32)[..., None] / 255.0
    out = arr.astype(np.float32) * (1 - alpha) + filled * alpha
    Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)).save(p)
    print(f"   已修补：{p.name}")


# ---------------- 2. 点阵裁近 ----------------
def fix_dots(p: Path, box=(150, 40, 1150, 660)) -> None:
    backup(p)
    im = Image.open(RAW / p.name).convert("RGB")
    crop = im.crop(box).resize((1280, 720), Image.LANCZOS)
    # 轻微提对比 + 锐化，让白点跳出来
    crop = crop.filter(ImageFilter.UnsharpMask(radius=2.2, percent=140, threshold=2))
    a = np.asarray(crop).astype(np.float32)
    mean = a.mean()
    a = (a - mean) * 1.12 + mean
    Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).save(p)
    print(f"   已裁近：{p.name}")


if __name__ == "__main__":
    print("1) S01-07 去白雾")
    fix_haze(GEN / "S01-07_rubythroat.png")
    print("2) S01-12a 点阵裁近")
    fix_dots(GEN / "S01-12a_dotglass.png")
