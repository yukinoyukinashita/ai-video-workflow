"""video_engine job interface: unified JSON input, task state, error retention.

This module is original work for the super-ai-vedio-maker-work-flow project
(not derived from Pixelle-Video). It orchestrates the extracted rendering
capabilities; it does not write scripts or make content decisions.

Relative paths inside a job are resolved against the job file's directory
(or --base-dir / base_dir override).
"""

import hashlib
import json
import logging
import os
import re
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from .compose import VideoCompositor
from .frame_html import HTMLFrameGenerator
from .paths import EnginePaths
from .template import DEFAULT_SIZE, get_template_type, parse_template_size, resolve_template_path

logger = logging.getLogger(__name__)

_REPO_ROOT = Path(__file__).resolve().parent.parent


class JobError(Exception):
    """Job validation or rendering failure."""


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _resolve(base: Path, value: str) -> str:
    p = Path(value)
    return str(p if p.is_absolute() else (base / p).resolve())


def _default_ffmpeg(name: str) -> str:
    local = _REPO_ROOT / "tools" / "bin" / f"{name}.exe"
    return str(local) if local.is_file() else name


def validate_job(job: dict) -> None:
    """Validate job structure; raise JobError with a field-specific message."""
    if not isinstance(job, dict):
        raise JobError("job 必须是 JSON 对象")

    def req_str(field, obj=None, where="job"):
        obj = job if obj is None else obj
        v = obj.get(field)
        if not isinstance(v, str) or not v.strip():
            raise JobError(f"{where}.{field} 必须是非空字符串")
        return v

    req_str("title")
    req_str("output")
    if not job["output"].lower().endswith(".mp4"):
        raise JobError("job.output 必须以 .mp4 结尾")

    resolution = job.get("resolution")
    if resolution is not None:
        if not re.fullmatch(r"\d{3,5}x\d{3,5}", str(resolution)):
            raise JobError("job.resolution 格式应为 WIDTHxHEIGHT，如 1920x1080")

    fps = job.get("fps", 25)
    if isinstance(fps, bool) or not isinstance(fps, int) or not (1 <= fps <= 120):
        raise JobError("job.fps 必须是 1–120 的整数")

    if job.get("params") is not None and not isinstance(job["params"], dict):
        raise JobError("job.params 必须是对象")

    bgm = job.get("bgm")
    if bgm is not None:
        if not isinstance(bgm, dict):
            raise JobError("job.bgm 必须是对象")
        req_str("path", bgm, "job.bgm")
        vol = bgm.get("volume", 0.2)
        if not isinstance(vol, (int, float)) or not (0 <= vol <= 2):
            raise JobError("job.bgm.volume 必须在 0–2 之间")
        for f in ("fade_in", "fade_out"):
            v = bgm.get(f, 0)
            if not isinstance(v, (int, float)) or v < 0:
                raise JobError(f"job.bgm.{f} 必须 >= 0")

    shots = job.get("shots")
    if not isinstance(shots, list) or not shots:
        raise JobError("job.shots 必须是非空数组")
    seen_ids = set()
    for i, shot in enumerate(shots):
        where = f"job.shots[{i}]"
        if not isinstance(shot, dict):
            raise JobError(f"{where} 必须是对象")
        sid = shot.get("id", f"S{i + 1:02d}")
        if not isinstance(sid, str) or not re.fullmatch(r"[\w.\-]+", sid):
            raise JobError(f"{where}.id 只能包含字母数字下划线点横线")
        if sid in seen_ids:
            raise JobError(f"{where}.id 重复：{sid}")
        seen_ids.add(sid)
        if not isinstance(shot.get("text", ""), str):
            raise JobError(f"{where}.text 必须是字符串")
        req_str("audio", shot, where)
        if shot.get("image") and shot.get("video"):
            raise JobError(f"{where} 的 image 与 video 只能二选一")
        dur = shot.get("duration")
        if dur is not None and (not isinstance(dur, (int, float)) or dur <= 0):
            raise JobError(f"{where}.duration 必须是正数")
        if shot.get("params") is not None and not isinstance(shot["params"], dict):
            raise JobError(f"{where}.params 必须是对象")
        sm = shot.get("scale_mode", "contain")
        if sm not in ("contain", "cover", "stretch"):
            raise JobError(f"{where}.scale_mode 必须是 contain/cover/stretch")


def _asset_stamp(path: str):
    """mtime_ns + size of an asset file; None if missing.

    Included in the shot hash so that regenerating an audio/image/video file
    at the same path (e.g. after S08 rework) invalidates the resume cache.
    """
    try:
        st = os.stat(path)
        return [st.st_mtime_ns, st.st_size]
    except OSError:
        return None


def _shot_hash(shot: dict, template_path: str, fps: int, job_params: dict, base: Path) -> str:
    assets = {
        key: _asset_stamp(_resolve(base, shot[key]))
        for key in ("audio", "image", "video")
        if shot.get(key)
    }
    payload = json.dumps(
        {"shot": shot, "template": template_path, "fps": fps,
         "job_params": job_params, "assets": assets},
        sort_keys=True, ensure_ascii=False,
    )
    return hashlib.sha1(payload.encode("utf-8")).hexdigest()


def _preflight_assets(job: dict, base: Path) -> None:
    """Check every referenced asset exists before any rendering starts.

    Raises JobError listing all missing files at once (fail fast, no partial
    work). Files deleted mid-run are still caught by the per-shot checks.
    """
    missing = []
    for i, shot in enumerate(job["shots"]):
        sid = shot.get("id", f"S{i + 1:02d}")
        for key in ("audio", "image", "video"):
            if shot.get(key):
                p = _resolve(base, shot[key])
                if not Path(p).is_file():
                    missing.append(f"[{sid}] {key}: {p}")
    if job.get("bgm"):
        p = _resolve(base, job["bgm"]["path"])
        if not Path(p).is_file():
            missing.append(f"bgm: {p}")
    if missing:
        raise JobError("素材文件缺失，渲染未开始：\n" + "\n".join(missing))


def _save_report(workdir: Path, report: dict) -> None:
    tmp = workdir / "render_report.json.tmp"
    tmp.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, workdir / "render_report.json")


def render_job(
    job_path: str,
    resume: bool = False,
    base_dir: Optional[str] = None,
) -> dict:
    """Render a job JSON to MP4. Returns the final render report.

    On failure the report is marked failed, error details are archived under
    workdir/errors/, and all intermediate files are kept.
    """
    job_file = Path(job_path).resolve()
    if not job_file.is_file():
        raise JobError(f"job 文件不存在：{job_file}")
    try:
        job = json.loads(job_file.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise JobError(f"job JSON 解析失败：{e}") from e
    validate_job(job)

    base = Path(base_dir).resolve() if base_dir else job_file.parent
    _preflight_assets(job, base)
    output = Path(_resolve(base, job["output"]))
    workdir = Path(_resolve(base, job["workdir"])) if job.get("workdir") else (
        output.parent / f"{output.stem}_render"
    )
    for sub in ("", "frames", "segments", "errors", "tmp"):
        (workdir / sub).mkdir(parents=True, exist_ok=True)
    (workdir / "job.json").write_text(
        json.dumps(job, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    paths = EnginePaths(custom_dir=job.get("custom_templates_dir"))
    default_size = job.get("resolution") or DEFAULT_SIZE
    template_path = resolve_template_path(paths, job.get("template"), default_size)
    width, height = parse_template_size(template_path)
    if job.get("resolution") and (width, height) != tuple(map(int, job["resolution"].split("x"))):
        raise JobError(
            f"模板尺寸 {width}x{height} 与 job.resolution={job['resolution']} 不一致"
        )
    fps = job.get("fps", 25)
    template_type = get_template_type(template_path)

    report = {
        "status": "rendering",
        "started_at": _now(),
        "finished_at": None,
        "job_file": str(job_file),
        "template": template_path,
        "template_type": template_type,
        "resolution": f"{width}x{height}",
        "fps": fps,
        "output": str(output),
        "workdir": str(workdir),
        "shots": [],
        "warnings": [],
        "error": None,
    }
    old_shots = {}
    if resume:
        old_report_file = workdir / "render_report.json"
        if old_report_file.is_file():
            try:
                old = json.loads(old_report_file.read_text(encoding="utf-8"))
                old_shots = {s["id"]: s for s in old.get("shots", [])}
                report["warnings"] = old.get("warnings", [])
            except (json.JSONDecodeError, KeyError):
                pass

    compositor = VideoCompositor(
        ffmpeg_bin=_resolve(base, job["ffmpeg"]) if job.get("ffmpeg") else _default_ffmpeg("ffmpeg"),
        ffprobe_bin=_resolve(base, job["ffprobe"]) if job.get("ffprobe") else _default_ffmpeg("ffprobe"),
        temp_dir=str(workdir / "tmp"),
    )
    generator = HTMLFrameGenerator(template_path)

    current_shot = None
    try:
        segments = []
        for i, shot in enumerate(job["shots"]):
            sid = shot.get("id", f"S{i + 1:02d}")
            current_shot = sid
            frame_path = workdir / "frames" / f"{sid}.png"
            segment_path = workdir / "segments" / f"{sid}.mp4"
            digest = _shot_hash(shot, template_path, fps, job.get("params") or {}, base)

            if (
                resume
                and old_shots.get(sid, {}).get("hash") == digest
                and old_shots.get(sid, {}).get("status") == "done"
                and segment_path.is_file()
            ):
                logger.info("[%s] 参数未变且产物存在，跳过", sid)
                entry = dict(old_shots[sid], resumed=True)
                report["shots"].append(entry)
                segments.append(str(segment_path))
                _save_report(workdir, report)
                continue

            t0 = time.monotonic()
            audio = _resolve(base, shot["audio"])
            actual = compositor.audio_duration(audio)
            declared = shot.get("duration")
            if declared is not None and abs(declared - actual) > 0.3:
                msg = f"[{sid}] 声明时长 {declared:.2f}s 与音频实际 {actual:.2f}s 偏差 >0.3s，以实际为准"
                logger.warning(msg)
                report["warnings"].append(msg)

            image = _resolve(base, shot["image"]) if shot.get("image") else ""
            if image and not Path(image).is_file():
                raise JobError(f"[{sid}] 图片素材不存在：{image}")
            ext = {"index": i + 1, **(job.get("params") or {}), **(shot.get("params") or {})}
            generator.generate_frame(
                title=shot.get("title") or job["title"],
                text=shot.get("text", ""),
                image=image,
                ext=ext,
                output_path=str(frame_path),
            )

            if shot.get("video"):
                video = _resolve(base, shot["video"])
                if not Path(video).is_file():
                    raise JobError(f"[{sid}] 视频素材不存在：{video}")
                overlaid = str(workdir / "tmp" / f"{sid}_overlay.mp4")
                compositor.overlay_image_on_video(
                    video, str(frame_path), overlaid, shot.get("scale_mode", "contain")
                )
                compositor.merge_audio_video(overlaid, audio, str(segment_path))
            else:
                compositor.create_video_from_image(
                    str(frame_path), audio, str(segment_path), fps=fps
                )

            entry = {
                "id": sid,
                "status": "done",
                "hash": digest,
                "audio": audio,
                "audio_duration": round(actual, 3),
                "frame": str(frame_path),
                "segment": str(segment_path),
                "elapsed_s": round(time.monotonic() - t0, 2),
            }
            report["shots"].append(entry)
            segments.append(str(segment_path))
            _save_report(workdir, report)

        current_shot = None
        concat_path = str(workdir / "picture_concat.mp4")
        compositor.concat_videos(segments, concat_path)

        final_src = concat_path
        bgm = job.get("bgm")
        if bgm:
            bgm_path = _resolve(base, bgm["path"])
            if not Path(bgm_path).is_file():
                raise JobError(f"背景音乐不存在：{bgm_path}")
            with_bgm = str(workdir / "with_bgm.mp4")
            compositor.add_bgm(
                concat_path, bgm_path, with_bgm,
                bgm_volume=bgm.get("volume", 0.2),
                loop=bgm.get("loop", True),
                fade_in=bgm.get("fade_in", 0.0),
                fade_out=bgm.get("fade_out", 0.0),
            )
            final_src = with_bgm

        output.parent.mkdir(parents=True, exist_ok=True)
        if job.get("loudnorm", True):
            compositor.normalize_loudness(final_src, str(output))
        else:
            shutil.copy(final_src, output)

        report["status"] = "done"
        report["finished_at"] = _now()
        _save_report(workdir, report)
        logger.info("渲染完成：%s", output)
        return report

    except Exception as e:
        report["status"] = "failed"
        report["finished_at"] = _now()
        report["error"] = {
            "shot_id": current_shot,
            "type": type(e).__name__,
            "message": str(e),
        }
        err_dir = workdir / "errors"
        (err_dir / "error.txt").write_text(
            f"{type(e).__name__}: {e}", encoding="utf-8"
        )
        # Archive the problem HTML kept by the renderer, if any.
        m = re.search(r"problem HTML kept at: (.+?)\)", str(e))
        if m and Path(m.group(1)).is_file():
            shutil.copy(m.group(1), err_dir / "problem_frame.html")
        _save_report(workdir, report)
        logger.error("渲染失败（中间素材已保留于 %s）：%s", workdir, e)
        raise JobError(str(e)) from e
    finally:
        HTMLFrameGenerator.close_browser()
