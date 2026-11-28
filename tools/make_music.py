"""合成一条背景配乐（无第三方版权）。

做法：八小节慢和弦（Am–F–C–G 循环两遍），正弦叠加成柔和铺底，
加一层低八度根音，几个稀疏的高音铃，最后过一遍合成混响。
输出 48kHz 立体声 wav，峰值压得很低，只作旁白底下的氛围。
"""

from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "VideoProjects" / "Project_001_城市里的候鸟" / "05_Assets" / "audio" / "music"
SR = 48000

# 每小节和弦（Hz）
CHORDS = [
    [220.00, 261.63, 329.63],   # Am
    [174.61, 220.00, 261.63],   # F
    [261.63, 329.63, 392.00],   # C
    [196.00, 246.94, 293.66],   # G
    [220.00, 261.63, 329.63],   # Am
    [174.61, 220.00, 261.63],   # F
    [196.00, 246.94, 293.66],   # G
    [220.00, 261.63, 329.63],   # Am
]

BELLS = [  # (起拍秒, 频率, 音量)
    (9.0, 659.25, 0.10),
    (26.0, 523.25, 0.09),
    (44.0, 587.33, 0.10),
    (61.0, 659.25, 0.08),
    (76.0, 440.00, 0.09),
]


def env(n: int, attack: float, release: float, sr: int = SR) -> np.ndarray:
    """慢起慢落的山形包络。"""
    a = int(attack * sr)
    r = int(release * sr)
    e = np.ones(n, dtype=np.float32)
    a = min(a, n)
    r = min(r, n)
    if a > 0:
        e[:a] = np.linspace(0, 1, a) ** 1.6
    if r > 0:
        e[-r:] *= np.linspace(1, 0, r) ** 1.4
    return e


def pad_note(freq: float, dur: float, amp: float) -> np.ndarray:
    """一个柔和的铺底音：基频 + 二次谐波 + 轻微失谐。"""
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float32) / SR
    sig = np.zeros(n, dtype=np.float32)
    for det in (-0.12, 0.12):  # 两个轻微失谐的声部，避免电子味
        f = freq * (1 + det / 100)
        sig += 0.5 * np.sin(2 * np.pi * f * t)
    sig += 0.18 * np.sin(2 * np.pi * freq * 2 * t)
    sig += 0.10 * np.sin(2 * np.pi * freq * 3 * t)
    # 极慢的呼吸感
    sig *= 1 + 0.12 * np.sin(2 * np.pi * 0.08 * t)
    return sig * env(n, 1.6, 4.0) * amp


def bell(freq: float, amp: float) -> np.ndarray:
    dur = 3.2
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float32) / SR
    sig = (
        np.sin(2 * np.pi * freq * t)
        + 0.35 * np.sin(2 * np.pi * freq * 2.01 * t)
        + 0.15 * np.sin(2 * np.pi * freq * 3.02 * t)
    )
    return sig * np.exp(-t / 0.9) * amp * (1 - np.exp(-t / 0.004))


def reverb(x: np.ndarray, seconds: float = 2.6, mix: float = 0.42) -> np.ndarray:
    """用指数衰减噪声当冲激响应，做一次 FFT 卷积混响（左右去相关）。"""
    rng = np.random.default_rng(3)
    n_ir = int(seconds * SR)
    t = np.arange(n_ir, dtype=np.float32) / SR
    chans = []
    for _ in range(2):
        ir = rng.normal(0, 1, n_ir).astype(np.float32) * np.exp(-t / 0.85)
        ir[: int(0.012 * SR)] *= np.linspace(0, 1, int(0.012 * SR))  # 去掉直冲
        ir /= np.sqrt(np.sum(ir ** 2))
        n = 1 << int(np.ceil(np.log2(len(x) + n_ir)))
        wet = np.fft.irfft(np.fft.rfft(x, n) * np.fft.rfft(ir, n), n)[: len(x)]
        chans.append(wet.astype(np.float32))
    wet = np.stack(chans, axis=1)
    dry = np.stack([x, x], axis=1)
    return dry * (1 - mix) + wet * mix * 2.2


def build(total: float, out: Path | None = None) -> Path:
    n = int(total * SR)
    music = np.zeros(n, dtype=np.float32)
    bar = total / len(CHORDS)
    for i, chord in enumerate(CHORDS):
        start = int(i * bar * SR)
        dur = bar * 1.35  # 相邻小节相互叠一点，接缝听不出来
        seg_n = min(int(dur * SR), n - start)
        seg = np.zeros(seg_n, dtype=np.float32)
        for j, f in enumerate(chord):
            seg += pad_note(f, dur, 0.20 if j == 0 else 0.15)[:seg_n]
        # 低八度根音
        seg += pad_note(chord[0] / 2, dur, 0.22)[:seg_n]
        music[start:start + seg_n] += seg
    for at, f, a in BELLS:
        start = int(at * SR)
        b = bell(f, a)
        end = min(start + len(b), n)
        music[start:end] += b[: end - start]

    st = reverb(music)
    # 整体音量：压到很低，只做垫底
    st /= max(1e-6, np.max(np.abs(st)))
    st *= 10 ** (-15 / 20)
    # 首尾淡入淡出
    fade = int(1.2 * SR)
    st[:fade] *= np.linspace(0, 1, fade)[:, None]
    st[-int(6 * SR):] *= np.linspace(1, 0, int(6 * SR))[:, None]

    target = Path(out) if out else OUT / "ambient_bed.wav"
    target.parent.mkdir(parents=True, exist_ok=True)
    p = target
    pcm = np.clip(st * 32767, -32768, 32767).astype("<i2")
    with wave.open(str(p), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    return p


if __name__ == "__main__":
    import sys

    total = float(sys.argv[1]) if len(sys.argv) > 1 else 88.0
    p = build(total)
    print(f"配乐已生成：{p}  {total:.1f}s")
