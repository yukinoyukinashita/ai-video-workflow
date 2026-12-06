"""Explicit, allow-listed built-in production adapter handlers.

No arbitrary Python entrypoint or shell command from a manifest is imported or
executed. A manifest is metadata; executable handlers are mapped in this file.
"""

import asyncio
import json
import re
import tempfile
import wave
from datetime import datetime, timezone
from pathlib import Path

from .store import Project, VideoflowError, write_text

BUILTIN_HANDLERS = {
    ("builtin.video_engine", "render"): "video_engine",
    ("builtin.code_animation", "render"): "code_animation",
    ("builtin.edge_tts", "synthesize"): "edge_tts",
}


def _inside(root: Path, candidate: Path, label: str) -> Path:
    resolved = candidate.resolve()
    try:
        resolved.relative_to(root.resolve())
    except ValueError:
        raise VideoflowError(f"{label} 必须位于项目目录内：{candidate}") from None
    return resolved


def _resolve_job_path(root: Path, base: Path, value, label: str, required=True):
    if value is None and not required:
        return None
    if not isinstance(value, str) or not value.strip():
        raise VideoflowError(f"{label} 必须是非空路径")
    path = Path(value)
    if not path.is_absolute():
        path = base / path
    return _inside(root, path, label)


def validate_render_job_paths(project_root: Path, job_file: Path, job: dict):
    """Constrain job inputs/outputs to the project; reject traversal and symlink escape."""
    root = project_root.resolve()
    base = job_file.parent.resolve()
    _inside(root, job_file, "job 文件")
    _resolve_job_path(root, base, job.get("output"), "job.output")
    _resolve_job_path(root, base, job.get("workdir"), "job.workdir", required=False)
    _resolve_job_path(root, base, job.get("custom_templates_dir"), "job.custom_templates_dir",
                      required=False)
    for index, shot in enumerate(job.get("shots", [])):
        for field in ("audio", "image", "video"):
            if shot.get(field):
                _resolve_job_path(root, base, shot[field], f"shots[{index}].{field}")
    if job.get("bgm"):
        _resolve_job_path(root, base, job["bgm"].get("path"), "bgm.path")
    # Use the backend's configured FFmpeg resolution; a job must not choose
    # an arbitrary executable path.
    for field, names in (("ffmpeg", {"ffmpeg", "ffmpeg.exe"}),
                         ("ffprobe", {"ffprobe", "ffprobe.exe"})):
        value = job.get(field)
        if value and (not isinstance(value, str) or Path(value).name.lower() not in names
                      or Path(value).is_absolute() or Path(value).parent != Path(".")):
            raise VideoflowError(f"job.{field} 只能留空或使用 PATH 中的 {field} 可执行文件名")

    template = job.get("template")
    if template is not None:
        if not isinstance(template, str) or not template.strip():
            raise VideoflowError("job.template 必须是模板文件名或 WxH/模板文件名")
        parts = Path(template.replace("\\", "/")).parts
        if (Path(template).is_absolute() or len(parts) not in (1, 2)
                or any(part in ("", ".", "..") for part in parts)
                or not parts[-1].endswith(".html")):
            raise VideoflowError("job.template 只能使用模板名或 WxH/模板名，不能使用绝对路径或目录穿越")
        if len(parts) == 2 and not __import__("re").fullmatch(r"\d{3,5}x\d{3,5}", parts[0]):
            raise VideoflowError("job.template 的尺寸目录必须是 WIDTHxHEIGHT")


def _resolve_safe_template(job):
    """Resolve only bundled or project-local custom templates, never cwd paths."""
    engine_templates = Path(__file__).resolve().parent.parent / "video_engine" / "templates"
    custom_dir = Path(job["custom_templates_dir"]).resolve() if job.get("custom_templates_dir") else (
        Path(__file__).resolve().parent.parent / "video_engine" / "custom_templates"
    )
    template = job.get("template")
    if template is None:
        size, name = "1920x1080", "image_full.html"
    else:
        parts = Path(template.replace("\\", "/")).parts
        if len(parts) == 1:
            size, name = job.get("resolution") or "1920x1080", parts[0]
        else:
            size, name = parts
    for base in (custom_dir, engine_templates):
        candidate = (base / size / name).resolve()
        try:
            candidate.relative_to(base.resolve())
        except ValueError:
            continue
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(f"模板不存在：{size}/{name}")




def render_with_video_engine(project_dir, job_path, resume=False, overwrite=False):
    """Run the built-in video_engine renderer for a job inside a videoflow project."""
    project = Project.open(project_dir)
    rel = project.rel(job_path)
    job_file = _inside(project.root, project.abs(rel), "job 文件")
    if not job_file.is_file():
        raise VideoflowError(f"渲染 job 不存在：{rel}")
    try:
        job = json.loads(job_file.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise VideoflowError(f"渲染 job 无法读取：{rel}（{exc}）") from None

    try:
        from video_engine.job import JobError, render_job, validate_job
    except ImportError as exc:
        raise VideoflowError(
            "video_engine 依赖未安装或不可用；该后端是可选项，不影响研究/脚本等核心流程。"
            f"详情：{exc}"
        ) from None

    try:
        validate_job(job)
    except JobError as exc:
        raise VideoflowError(f"渲染 job 校验失败：{exc}") from None
    validate_render_job_paths(project.root, job_file, job)

    base = job_file.parent
    output = _resolve_job_path(project.root, base, job["output"], "job.output")
    if output.exists() and not overwrite:
        raise VideoflowError(
            f"输出文件已存在：{project.rel(output)}。为避免覆盖，请备份后显式使用 --overwrite。"
        )

    # Resolve templates through the engine's allow-listed template directories.
    # The engine itself also accepts arbitrary cwd-relative files, so pass a
    # temporary sibling job with a resolved trusted template path.
    safe_job = dict(job)
    if job.get("custom_templates_dir"):
        safe_job["custom_templates_dir"] = str(
            _resolve_job_path(project.root, base, job["custom_templates_dir"],
                              "job.custom_templates_dir")
        )
    try:
        safe_job["template"] = str(_resolve_safe_template(safe_job))
    except (FileNotFoundError, ValueError) as exc:
        raise VideoflowError(f"找不到受信任的渲染模板：{exc}") from None
    temp_job_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", suffix=".json",
            prefix=".videoflow-render-", dir=base, delete=False
        ) as stream:
            json.dump(safe_job, stream, ensure_ascii=False, indent=2)
            temp_job_path = Path(stream.name)
        report = render_job(str(temp_job_path), resume=resume)
    except JobError as exc:
        raise VideoflowError(f"video_engine 渲染失败：{exc}") from None
    finally:
        if temp_job_path is not None:
            temp_job_path.unlink(missing_ok=True)
    if report.get("status") != "done" or not output.is_file():
        raise VideoflowError("video_engine 未返回成功状态或未生成预期输出文件")
    # The renderer saw a temporary sanitized job file. Restore the real source
    # path in its persistent report before returning to the caller.
    report["job_file"] = str(job_file)
    report_file = Path(report["workdir"]) / "render_report.json"
    write_text(report_file, json.dumps(report, ensure_ascii=False, indent=2))
    return {
        "status": "success",
        "provider": "video_engine",
        "adapter_id": "builtin.video_engine",
        "operation": "render",
        "outputs": [{"path": project.rel(output), "media_type": "video/mp4"}],
        "usage": {"cost": "none", "execution": "local", "duration_seconds": None},
        "warnings": report.get("warnings", []),
        "trace_id": None,
        "render_report": {
            "resolution": report.get("resolution"),
            "fps": report.get("fps"),
            "shot_count": len(report.get("shots", [])),
            "workdir": project.rel(report["workdir"]) if report.get("workdir") else None,
        },
    }


def run_edge_tts(project_dir, job_path, resume=False, overwrite=False):
    """Run the existing edge-tts script synthesizer using a project-local job file."""
    project = Project.open(project_dir)
    job_file = _inside(project.root, project.abs(project.rel(job_path)), "TTS job 文件")
    if not job_file.is_file():
        raise VideoflowError(f"TTS job 不存在：{project.rel(job_file)}")
    try:
        job = json.loads(job_file.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise VideoflowError(f"TTS job 无法读取：{exc}") from None
    if not isinstance(job, dict):
        raise VideoflowError("TTS job 必须是 JSON 对象")
    allowed = {"script", "voice", "rate", "only"}
    unknown = sorted(set(job) - allowed)
    if unknown:
        raise VideoflowError("TTS job 包含不支持的字段：" + ", ".join(unknown))
    script = job.get("script", "03_Script/script_final.md")
    voice = job.get("voice", "zh-CN-YunxiNeural")
    rate = job.get("rate", "+10%")
    only = job.get("only")
    if not isinstance(script, str) or not isinstance(voice, str) or not isinstance(rate, str):
        raise VideoflowError("TTS job 的 script/voice/rate 必须是字符串")
    if only is not None and (
        not isinstance(only, list) or any(not isinstance(x, (str, int)) for x in only)
    ):
        raise VideoflowError("TTS job 的 only 必须是段号数组")
    from tools.tts_voice import generate
    try:
        result = asyncio.run(generate(
            project.root, voice, rate, script,
            only=[str(x) for x in only] if only is not None else None,
            resume=resume, overwrite=overwrite,
        ))
    except (OSError, ValueError, RuntimeError) as exc:
        raise VideoflowError(f"edge-tts 合成失败：{exc}") from None
    outputs = [
        {"path": project.rel(item["file"]), "media_type": "audio/mpeg"}
        for item in result["segments"]
    ]
    return {
        "status": "success",
        "provider": "edge_tts",
        "adapter_id": "builtin.edge_tts",
        "operation": "synthesize",
        "outputs": outputs,
        "usage": {"cost": "no direct API charge; external service terms apply",
                  "execution": "network", "duration_seconds": result["total_seconds"]},
        "warnings": ["edge-tts 使用在线语音服务；发布前请确认音色与服务条款。"],
        "trace_id": None,
        "timing_file": project.rel(project.root / "07_PostProduction" / "narration_timing.json"),
    }


def smoke_test_edge_tts():
    """Verify real network TTS and local media probing in a temporary directory."""
    from tools.tts_voice import duration_of, ffmpeg_executable, synth
    with tempfile.TemporaryDirectory(prefix="videoflow-edge-tts-check-") as tmp:
        output = Path(tmp) / "edge-tts-check.mp3"
        try:
            words = asyncio.run(synth(
                "Video workflow speech synthesis verification.",
                "en-US-AriaNeural", "+0%", output
            ))
            seconds = duration_of(output, ffmpeg_executable())
        except Exception as exc:
            raise VideoflowError(
                f"edge-tts 实际网络合成验证失败：{type(exc).__name__}: {exc}"
            ) from None
        if not output.is_file() or output.stat().st_size == 0 or seconds <= 0:
            raise VideoflowError("edge-tts 未生成有效 MP3")
        return {
            "verified_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
            "method": "temporary real edge-tts MP3 synthesis and FFmpeg duration probe",
            "notes": f"成功生成并读取临时 MP3（{output.stat().st_size} bytes，{seconds:.2f}s）；临时文件已清理",
        }


def verify_edge_tts_adapter(adapter_path, capability_path):
    """Only mark edge-tts Ready after an actual network synthesis succeeds."""
    from .adapters import load_adapter_registry, register_adapter
    from .capabilities import load_registry, set_capability

    registry = load_adapter_registry(adapter_path)
    manifest = next((x for x in registry["adapters"]
                     if x["adapter_id"] == "builtin.edge_tts"), None)
    if manifest is None:
        raise VideoflowError("缺少 builtin.edge_tts manifest；请先登记内置适配器清单")
    if manifest["provider"] != "edge_tts" or manifest["capability"] != "text_to_speech":
        raise VideoflowError("edge-tts manifest 的 provider/capability 不匹配，拒绝验证")
    capability_data = load_registry(capability_path)
    existing = next((x for x in capability_data["capabilities"]
                     if x["id"] == "text_to_speech"), None)
    if existing and existing.get("provider") not in (None, "edge_tts"):
        raise VideoflowError(
            f"text_to_speech 已登记提供方 {existing.get('provider')}；不会覆盖现有能力配置。"
        )
    evidence = smoke_test_edge_tts()
    manifest["status"] = "ready"
    manifest["verification"] = evidence
    register_adapter(manifest, adapter_path)
    set_capability(
        "text_to_speech", "ready", provider="edge_tts", interfaces=["synthesize"],
        verification_method=evidence["method"], verification_note=evidence["notes"],
        path=capability_path,
    )
    return evidence


def smoke_test_video_engine():
    """Perform a real one-shot render; import checks alone do not mark an adapter Ready."""
    try:
        from video_engine.job import render_job
    except ImportError as exc:
        raise VideoflowError(f"video_engine 无法导入：{exc}") from None

    with tempfile.TemporaryDirectory(prefix="videoflow-video-engine-check-") as tmp:
        root = Path(tmp)
        audio = root / "probe.wav"
        rate = 16000
        frames = int(rate * 0.8)
        with wave.open(str(audio), "wb") as stream:
            stream.setnchannels(1)
            stream.setsampwidth(2)
            stream.setframerate(rate)
            stream.writeframes(b"\x00\x00" * frames)
        job = {
            "title": "videoflow adapter smoke test",
            "template": "image_full.html",
            "resolution": "1920x1080",
            "output": "smoke.mp4",
            "workdir": "render_work",
            "loudnorm": False,
            "shots": [{
                "id": "CHECK01",
                "title": "videoflow",
                "text": "adapter verification",
                "audio": "probe.wav",
                "duration": 0.8,
            }],
        }
        job_file = root / "job.json"
        job_file.write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
        try:
            report = render_job(str(job_file))
        except Exception as exc:
            raise VideoflowError(f"video_engine 实际渲染验证失败：{type(exc).__name__}: {exc}") from None
        output = root / "smoke.mp4"
        if report.get("status") != "done" or not output.is_file() or output.stat().st_size == 0:
            raise VideoflowError("video_engine smoke test 未生成有效 MP4")
        return {
            "verified_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
            "method": "temporary one-shot MP4 render",
            "notes": f"成功导出临时 MP4（{output.stat().st_size} bytes）；临时文件已自动清理",
        }


def verify_video_engine_adapter(adapter_path, capability_path):
    """Only mark both records Ready after the real smoke render succeeds."""
    from .adapters import load_adapter_registry, register_adapter
    from .capabilities import load_registry, set_capability

    registry = load_adapter_registry(adapter_path)
    manifest = next((x for x in registry["adapters"]
                     if x["adapter_id"] == "builtin.video_engine"), None)
    if manifest is None:
        raise VideoflowError("缺少 builtin.video_engine manifest；请先安装内置适配器清单")
    if manifest["provider"] != "video_engine" or manifest["capability"] != "video_rendering":
        raise VideoflowError("内置适配器 manifest 的 provider/capability 不匹配，拒绝验证")
    capability_data = load_registry(capability_path)
    existing = next((x for x in capability_data["capabilities"]
                     if x["id"] == "video_rendering"), None)
    if existing and existing.get("provider") not in (None, "video_engine"):
        raise VideoflowError(
            f"video_rendering 已登记提供方 {existing.get('provider')}；不会覆盖现有能力配置。"
        )

    evidence = smoke_test_video_engine()
    manifest["status"] = "ready"
    manifest["verification"] = evidence
    register_adapter(manifest, adapter_path)
    set_capability(
        "video_rendering", "ready", provider="video_engine", interfaces=["render"],
        verification_method=evidence["method"], verification_note=evidence["notes"],
        path=capability_path,
    )
    return evidence


def execute_builtin_adapter(adapter_id, operation, project_dir, job_path,
                            resume=False, overwrite=False):
    handler = BUILTIN_HANDLERS.get((adapter_id, operation))
    if handler == "edge_tts":
        return run_edge_tts(
            project_dir=project_dir, job_path=job_path,
            resume=resume, overwrite=overwrite,
        )
    if handler == "video_engine":
        return render_with_video_engine(
            project_dir=project_dir, job_path=job_path,
            resume=resume, overwrite=overwrite,
        )
    if handler == "code_animation":
        from .code_animation import render_code_animation
        return render_code_animation(
            project_dir=project_dir, job_path=job_path, overwrite=overwrite,
        )
    raise VideoflowError(
        f"没有内置执行处理器：{adapter_id}.{operation}。"
        "自定义 manifest 不会被当作可执行代码加载。"
    )
