"""Explicit, allow-listed built-in production adapter handlers.

No arbitrary Python entrypoint or shell command from a manifest is imported or
executed. A manifest is metadata; executable handlers are mapped in this file.
"""

import json
import re
import tempfile
import wave
from datetime import datetime, timezone
from pathlib import Path

from .store import Project, VideoflowError, write_text

BUILTIN_HANDLERS = {
    ("builtin.video_engine", "render"): "video_engine",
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
    if handler != "video_engine":
        raise VideoflowError(
            f"没有内置执行处理器：{adapter_id}.{operation}。"
            "自定义 manifest 不会被当作可执行代码加载。"
        )
    return render_with_video_engine(
        project_dir=project_dir, job_path=job_path,
        resume=resume, overwrite=overwrite,
    )
