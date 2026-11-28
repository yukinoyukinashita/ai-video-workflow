"""Reusable edge-tts narration with word-level timestamps.

Accepts a project name under VideoProjects or an absolute project path.
Uses existing edge-tts and imageio-ffmpeg dependencies; no new media framework.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TICKS = 10_000_000
SKIP_PREFIX = ("#", ">", "|", "---", "**【", "【", "```")


def resolve_project(value: str) -> Path:
    candidate = Path(value).expanduser()
    if not candidate.is_absolute():
        candidate = ROOT / "VideoProjects" / candidate
    candidate = candidate.resolve()
    if not candidate.is_dir():
        raise FileNotFoundError(f"Project directory does not exist: {candidate}")
    return candidate


def project_file(project: Path, relative: str, label: str) -> Path:
    candidate = (project / relative).resolve()
    try:
        candidate.relative_to(project.resolve())
    except ValueError:
        raise ValueError(f"{label} must stay inside the project: {relative}") from None
    return candidate


def load_segments(script_path: Path):
    raw = script_path.read_text(encoding="utf-8")
    blocks = re.split(r"^##\s+", raw, flags=re.M)
    out = []
    for block in blocks:
        lines = block.split("\n")
        title = lines[0].strip()
        if not title.startswith("段落"):
            continue
        body = []
        for line in lines[1:]:
            value = line.strip()
            if not value or value.startswith(SKIP_PREFIX):
                continue
            body.append(value)
        if body:
            out.append({"title": title, "text": "\n".join(body)})
    if not out:
        raise ValueError(f"No script paragraphs found: {script_path}")
    return out


def clean_for_tts(text: str) -> str:
    value = text.replace("**", "").replace("\n", "")
    value = re.sub(r"\s{2,}", " ", value)
    return value.strip()


def ffmpeg_executable() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except (ImportError, RuntimeError) as exc:
        raise RuntimeError("FFmpeg not found. Install requirements.txt or add ffmpeg to PATH.") from exc


def duration_of(path: Path, ffmpeg: str | None = None) -> float:
    executable = ffmpeg or ffmpeg_executable()
    result = subprocess.run(
        [executable, "-hide_banner", "-i", str(path)],
        capture_output=True, text=True, check=False,
    )
    metadata = (result.stderr or "") + "\n" + (result.stdout or "")
    match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", metadata)
    if not match:
        raise RuntimeError(f"FFmpeg could not read audio duration: {path}\n{metadata[-1200:]}")
    hours, minutes, seconds = match.groups()
    return round(int(hours) * 3600 + int(minutes) * 60 + float(seconds), 2)


async def synth(text: str, voice: str, rate: str, path: Path):
    import edge_tts

    words = []
    communicate = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary")
    with path.open("wb") as stream:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                stream.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start = chunk["offset"] / TICKS
                words.append({
                    "text": chunk["text"],
                    "start": round(start, 3),
                    "end": round(start + chunk["duration"] / TICKS, 3),
                })
    if not path.is_file() or path.stat().st_size == 0:
        raise RuntimeError("edge-tts returned no audio data")
    return words


def metadata_path(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return str(path.resolve())


def load_previous_timing(path: Path, voice: str, rate: str, overwrite: bool):
    if not path.exists():
        return {}
    try:
        previous = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"Cannot read existing timing file {path}: {exc}") from None
    if previous.get("voice") != voice or previous.get("rate") != rate:
        if not overwrite:
            raise ValueError("Existing timing uses a different voice/rate. Use --overwrite to regenerate.")
        return {}
    return {
        int(item["seg"]): item
        for item in previous.get("segments", [])
        if isinstance(item, dict) and str(item.get("seg", "")).isdigit()
    }


async def generate(project: Path, voice: str, rate: str, script: str,
                   only: list[str] | None = None, resume: bool = False,
                   overwrite: bool = False):
    script_path = project_file(project, script, "script")
    audio_dir = project_file(project, "05_Assets/audio/narration", "audio directory")
    timing_path = project_file(project, "07_PostProduction/narration_timing.json", "timing file")
    audio_dir.mkdir(parents=True, exist_ok=True)
    timing_path.parent.mkdir(parents=True, exist_ok=True)

    segments = load_segments(script_path)
    selected = {int(value) for value in only} if only else set(range(1, len(segments) + 1))
    invalid = sorted(selected - set(range(1, len(segments) + 1)))
    if invalid:
        raise ValueError("Invalid segment numbers: " + ", ".join(map(str, invalid)))

    results = load_previous_timing(timing_path, voice, rate, overwrite)
    results = {index: item for index, item in results.items()
               if 1 <= index <= len(segments)}
    stale_unselected = [
        index for index, item in results.items()
        if item.get("text") != segments[index - 1]["text"] and index not in selected
    ]
    if stale_unselected:
        raise ValueError(
            "脚本已变化，但以下旧音频段未包含在本次任务中："
            + ", ".join(map(str, stale_unselected))
            + "。请将这些段号加入 --only，或完整重新生成。"
        )
    ffmpeg = ffmpeg_executable()

    for index, segment in enumerate(segments, 1):
        if index not in selected:
            continue
        output = audio_dir / f"seg_{index:02d}.mp3"
        existing = results.get(index)
        if output.exists() and not overwrite:
            if (resume and existing
                    and existing.get("file") == metadata_path(output)
                    and existing.get("text") == segment["text"]
                    and output.stat().st_size > 0):
                print(f"seg_{index:02d}: skipped (already complete)")
                continue
            raise FileExistsError(f"Audio already exists: {output}. Use --resume or --overwrite.")

        text = clean_for_tts(segment["text"])
        temporary_path = None
        try:
            with tempfile.NamedTemporaryFile(
                prefix=f".seg_{index:02d}-", suffix=".mp3", dir=audio_dir, delete=False
            ) as temporary:
                temporary_path = Path(temporary.name)
            words = await synth(text, voice, rate, temporary_path)
            seconds = duration_of(temporary_path, ffmpeg)
            os.replace(temporary_path, output)
            temporary_path = None
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)

        results[index] = {
            "seg": index,
            "title": segment["title"],
            "text": segment["text"],
            "chars": len(re.sub(r"\s", "", text)),
            "file": metadata_path(output),
            "start": 0.0,
            "seconds": seconds,
            "words": words,
        }
        print(f"seg_{index:02d} {seconds:6.2f}s")

    ordered = [results[index] for index in sorted(results)]
    total = 0.0
    for item in ordered:
        item["start"] = round(total, 2)
        total += float(item["seconds"])
    payload = {"voice": voice, "rate": rate, "segments": ordered, "total_seconds": round(total, 2)}
    timing_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Total duration: {total:.1f}s -> {timing_path}")
    return payload


def main(argv=None):
    parser = argparse.ArgumentParser(description="Synthesize narration and word-level timing from a project script")
    parser.add_argument("--project", required=True, help="Project name or absolute project directory")
    parser.add_argument("--voice", default="zh-CN-YunxiNeural")
    parser.add_argument("--rate", default="+10%")
    parser.add_argument("--script", default="03_Script/script_final.md", help="Project-relative script path")
    parser.add_argument("--only", nargs="*", help="Only synthesize selected segment numbers")
    parser.add_argument("--resume", action="store_true", help="Skip existing audio with matching timing records")
    parser.add_argument("--overwrite", action="store_true", help="Explicitly replace existing audio")
    args = parser.parse_args(argv)
    try:
        project = resolve_project(args.project)
        asyncio.run(generate(
            project, args.voice, args.rate, args.script,
            only=args.only, resume=args.resume, overwrite=args.overwrite,
        ))
    except (OSError, ValueError, RuntimeError) as exc:
        parser.exit(2, f"Error: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
