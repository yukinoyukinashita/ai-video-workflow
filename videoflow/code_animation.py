"""Conservative, opt-in HTML/Canvas code-animation renderer.

Generated scenes are untrusted. This backend accepts self-contained HTML only,
keeps Chromium's sandbox enabled, denies all browser requests, and applies
strict job limits. It is intentionally Pending until a real smoke render and
security review have run on the target installation.
"""
from __future__ import annotations

import asyncio
import json
import re
import shutil
import subprocess
import tempfile
import time
from html.parser import HTMLParser
from pathlib import Path

from .store import Project, VideoflowError, write_text

MAX_HTML_BYTES = 512_000
MAX_SCENES = 12
MAX_DURATION = 15.0
MAX_FPS = 30
MAX_FRAMES = 450
MAX_OUTPUT_BYTES = 256 * 1024 * 1024
MAX_WIDTH = 1920
MAX_HEIGHT = 1080
SCRIPT_TIMEOUT_MS = 1500
READY_TIMEOUT_SECONDS = 5.0

# This is deliberately conservative. Add APIs only after reviewing their
# network, filesystem, process, and nondeterminism implications.
_FORBIDDEN_JS = re.compile(
    r"\b(fetch|XMLHttpRequest|WebSocket|EventSource|WebTransport|"
    r"RTCPeerConnection|webkitRTCPeerConnection|Worker|SharedWorker|"
    r"ServiceWorker|importScripts|sendBeacon|openDatabase|"
    r"localStorage|sessionStorage|indexedDB|document\.cookie|Math\.random|crypto\.getRandomValues|"
    r"eval|Function|import\s*\(|setTimeout|setInterval|requestAnimationFrame|"
    r"requestIdleCallback|performance\.now|Date\.now|new\s+Date|window\.open|window\.opener|window\.parent|window\.top|location)\b",
    re.IGNORECASE,
)
_EXTERNAL_URL = re.compile(r"""(?:https?:)?//|url\s*\(""", re.IGNORECASE)


class _SceneHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.errors = []
        self.scripts = []
        self._script = False
        self._script_type = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        tag = tag.lower()
        if tag in {"iframe", "frame", "object", "embed", "base", "portal"}:
            self.errors.append(f"禁止的 HTML 元素：<{tag}>")
        if tag == "meta" and attrs.get("http-equiv", "").lower() == "refresh":
            self.errors.append("禁止 meta refresh 页面跳转")
        if tag == "script":
            if attrs.get("src"):
                self.errors.append("禁止外部 script src；场景必须自包含")
            if attrs.get("type", "text/javascript").lower() not in ("text/javascript", "application/javascript"):
                self.errors.append("仅允许经典内联 JavaScript，不允许 module/import")
            self._script = True
            self._script_type = attrs.get("type")
        for name, value in attrs.items():
            if name.lower().startswith("on"):
                self.errors.append(f"禁止 HTML 内联事件处理器：{name}")
            if name.lower() in {"src", "href", "poster", "srcset", "action", "formaction"}:
                if value and not value.strip().startswith("data:") and not value.strip().startswith("#"):
                    self.errors.append(f"禁止外部/文件资源引用：{name}={value[:80]}")

    def handle_endtag(self, tag):
        if tag.lower() == "script":
            self._script = False

    def handle_data(self, data):
        if self._script:
            self.scripts.append(data)


def audit_scene_html(path: Path) -> dict:
    path = Path(path)
    if not path.is_file():
        raise VideoflowError(f"场景 HTML 不存在：{path}")
    raw = path.read_bytes()
    if len(raw) > MAX_HTML_BYTES:
        raise VideoflowError(f"场景 HTML 超过 {MAX_HTML_BYTES} bytes 限制")
    try:
        html = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise VideoflowError("场景 HTML 必须是 UTF-8") from None

    parser = _SceneHTML()
    try:
        parser.feed(html)
        parser.close()
    except Exception as exc:
        raise VideoflowError(f"HTML 解析失败：{exc}") from None

    if re.search(r"@import\b|@keyframes\b|\b(animation(?:-[a-z-]+)?|transition(?:-[a-z-]+)?)\s*:", html, re.IGNORECASE):
        parser.errors.append("禁止 CSS 自动动画、过渡和导入；运动必须由 render(t) 驱动")
    if _EXTERNAL_URL.search(html):
        parser.errors.append("检测到 URL 或 CSS url()；仅允许内嵌 data URI 资源")
    script = "\n".join(parser.scripts)
    match = _FORBIDDEN_JS.search(script)
    if match:
        parser.errors.append(f"JavaScript 使用了禁止 API/非确定性 API：{match.group(0)}")
    if not re.search(r"window\s*\.\s*render\s*=", script):
        parser.errors.append("缺少 window.render = (t) => ... 场景入口")
    if not re.search(r"window\s*\.\s*__ready\s*=", script):
        parser.errors.append("缺少 window.__ready 就绪标记")
    if parser.errors:
        raise VideoflowError("场景静态审计未通过：\n- " + "\n- ".join(dict.fromkeys(parser.errors)))
    return {
        "status": "passed",
        "file": str(path),
        "bytes": len(raw),
        "script_count": len(parser.scripts),
        "checks": ["self-contained HTML", "no external resources", "no network/storage/worker APIs",
                   "no timers or wall-clock APIs", "render(t) and __ready contract"],
    }


def _inside(root: Path, path: Path, label: str) -> Path:
    resolved = path.resolve()
    try:
        resolved.relative_to(root.resolve())
    except ValueError:
        raise VideoflowError(f"{label} 必须位于项目目录内：{path}") from None
    return resolved


def validate_code_animation_job(project_root: Path, job_file: Path, job: dict) -> dict:
    if not isinstance(job, dict):
        raise VideoflowError("代码动画 job 必须是 JSON 对象")
    allowed = {"title", "resolution", "fps", "output", "scenes"}
    unknown = sorted(set(job) - allowed)
    if unknown:
        raise VideoflowError("job 含有不支持的字段：" + ", ".join(unknown))
    title = job.get("title")
    if not isinstance(title, str) or not title.strip():
        raise VideoflowError("job.title 必须是非空字符串")
    resolution = job.get("resolution", "1920x1080")
    if not isinstance(resolution, str) or not re.fullmatch(r"\d{3,5}x\d{3,5}", resolution):
        raise VideoflowError("job.resolution 格式必须为 WIDTHxHEIGHT")
    width, height = map(int, resolution.split("x"))
    if width > MAX_WIDTH or height > MAX_HEIGHT or width < 320 or height < 180:
        raise VideoflowError(f"分辨率必须在 320x180 至 {MAX_WIDTH}x{MAX_HEIGHT} 范围内")
    fps = job.get("fps", 25)
    if isinstance(fps, bool) or not isinstance(fps, int) or not 1 <= fps <= MAX_FPS:
        raise VideoflowError(f"job.fps 必须是 1–{MAX_FPS} 的整数")
    scenes = job.get("scenes")
    if not isinstance(scenes, list) or not 1 <= len(scenes) <= MAX_SCENES:
        raise VideoflowError(f"job.scenes 必须包含 1–{MAX_SCENES} 个场景")
    root = Path(project_root).resolve()
    base = Path(job_file).resolve().parent
    total = 0.0
    seen = set()
    validated = []
    for index, scene in enumerate(scenes):
        if not isinstance(scene, dict) or set(scene) - {"id", "html", "duration"}:
            raise VideoflowError(f"scenes[{index}] 结构无效")
        sid = scene.get("id")
        if not isinstance(sid, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", sid) or sid in seen:
            raise VideoflowError(f"scenes[{index}].id 无效或重复")
        seen.add(sid)
        html_value = scene.get("html")
        if not isinstance(html_value, str) or not html_value.strip():
            raise VideoflowError(f"scenes[{index}].html 必须是项目内 HTML 路径")
        html_path = Path(html_value)
        if not html_path.is_absolute():
            html_path = base / html_path
        html_path = _inside(root, html_path, f"scenes[{index}].html")
        duration = scene.get("duration")
        if isinstance(duration, bool) or not isinstance(duration, (int, float)) or not 0 < duration <= MAX_DURATION:
            raise VideoflowError(f"scenes[{index}].duration 必须大于 0 且不超过 {MAX_DURATION}s")
        total += float(duration)
        validated.append({"id": sid, "html": html_path, "duration": float(duration)})
    frames = sum(max(1, round(item["duration"] * fps)) for item in validated)
    if total > MAX_DURATION or frames > MAX_FRAMES:
        raise VideoflowError(f"总时长/帧数超限：{total:.2f}s / {frames} frames")
    output_value = job.get("output")
    if not isinstance(output_value, str) or not output_value.lower().endswith(".mp4"):
        raise VideoflowError("job.output 必须是项目内 .mp4 路径")
    output = Path(output_value)
    if not output.is_absolute():
        output = base / output
    output = _inside(root, output, "job.output")
    return {"title": title, "width": width, "height": height, "fps": fps,
            "duration": total, "frames": frames, "scenes": validated, "output": output}


async def _render_async(job: dict, spec: dict, report_dir: Path) -> dict:
    try:
        from playwright.async_api import async_playwright
    except ImportError as exc:
        raise VideoflowError(f"缺少 Playwright 依赖：{exc}") from None
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        local = Path(__file__).resolve().parent.parent / "tools" / "bin" / "ffmpeg.exe"
        ffmpeg = str(local) if local.is_file() else None
    if not ffmpeg:
        try:
            import imageio_ffmpeg
            ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        except (ImportError, RuntimeError):
            ffmpeg = None
    if not ffmpeg:
        raise VideoflowError("找不到 FFmpeg；请安装 FFmpeg、imageio-ffmpeg 或配置项目 tools/bin/ffmpeg.exe")

    output = spec["output"]
    output.parent.mkdir(parents=True, exist_ok=True)
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
           "-f", "image2pipe", "-vcodec", "mjpeg", "-r", str(spec["fps"]),
           "-i", "pipe:0", "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p",
           "-movflags", "+faststart", "-fs", str(MAX_OUTPUT_BYTES), str(output)]
    stderr_log = tempfile.TemporaryFile()
    try:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                stderr=stderr_log)
    except OSError as exc:
        stderr_log.close()
        raise VideoflowError(f"无法启动 FFmpeg：{exc}") from None
    started = time.monotonic()
    frame_count = 0
    audit = []
    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True, chromium_sandbox=True)
            try:
                context = await browser.new_context(
                    viewport={"width": spec["width"], "height": spec["height"]},
                    device_scale_factor=1, service_workers="block",
                    accept_downloads=False, java_script_enabled=True,
                )
                await context.route("**/*", lambda route: route.abort())
                for scene in spec["scenes"]:
                    page = await context.new_page()
                    page.set_default_timeout(READY_TIMEOUT_SECONDS * 1000)
                    audit.append(audit_scene_html(scene["html"]))
                    html = scene["html"].read_text(encoding="utf-8")
                    # Remove inline scripts from document parsing, then execute
                    # them explicitly with a CDP execution timeout.
                    scripts = re.findall(r"<script(?:\s[^>]*)?>([\s\S]*?)</script\s*>", html, re.I)
                    if re.search(r"<script\b[^>]*\bsrc\s*=", html, re.I):
                        raise VideoflowError("禁止外部 script src")
                    clean = re.sub(r"<script(?:\s[^>]*)?>[\s\S]*?</script\s*>", "", html, flags=re.I)
                    csp = '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; img-src data:; style-src \'unsafe-inline\'; script-src \'unsafe-inline\'; connect-src \'none\';">'
                    if re.search(r"<head\b[^>]*>", clean, re.I):
                        clean = re.sub(r"(<head\b[^>]*>)", r"\1" + csp, clean, count=1, flags=re.I)
                    else:
                        clean = csp + clean
                    await asyncio.wait_for(
                        page.set_content(clean, wait_until="domcontentloaded"),
                        timeout=READY_TIMEOUT_SECONDS,
                    )
                    session = await context.new_cdp_session(page)
                    await session.send("Runtime.enable")
                    for script in scripts:
                        result = await session.send("Runtime.evaluate", {
                            "expression": script,
                            "timeout": SCRIPT_TIMEOUT_MS,
                            "returnByValue": False,
                        })
                        if result.get("exceptionDetails"):
                            raise VideoflowError(f"{scene['id']} 脚本执行失败或超时")
                    deadline = time.monotonic() + READY_TIMEOUT_SECONDS
                    ready = False
                    while time.monotonic() < deadline:
                        value = await page.evaluate("() => window.__ready === true")
                        if value:
                            ready = True
                            break
                        await asyncio.sleep(0.05)
                    if not ready:
                        raise VideoflowError(f"{scene['id']} 未在规定时间内设置 window.__ready=true")
                    count = max(1, round(scene["duration"] * spec["fps"]))
                    for i in range(count):
                        t = i / spec["fps"]
                        result = await session.send("Runtime.evaluate", {
                            "expression": f"window.render({t:.9f})",
                            "timeout": SCRIPT_TIMEOUT_MS,
                            "returnByValue": False,
                        })
                        if result.get("exceptionDetails"):
                            raise VideoflowError(f"{scene['id']} 在 t={t:.3f}s 渲染失败或超时")
                        jpeg = await asyncio.wait_for(
                            page.screenshot(type="jpeg", quality=85, animations="disabled"),
                            timeout=10,
                        )
                        if proc.poll() is not None:
                            raise VideoflowError("FFmpeg 在帧写入前意外退出")
                        try:
                            proc.stdin.write(jpeg)
                        except (BrokenPipeError, OSError):
                            raise VideoflowError("向 FFmpeg 写入视频帧失败；请检查 FFmpeg 编码器和输出路径") from None
                        frame_count += 1
                        if frame_count > MAX_FRAMES or time.monotonic() - started > 180:
                            raise VideoflowError("渲染超过帧数或墙钟时间上限")
                        if output.exists() and output.stat().st_size > MAX_OUTPUT_BYTES:
                            raise VideoflowError("渲染输出超过 256 MiB 磁盘预算")
                    await session.detach()
                    await page.close()
                proc.stdin.close()
                try:
                    code = proc.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    raise VideoflowError("FFmpeg 在关闭输入后 30 秒内未结束") from None
                stderr_log.seek(0, 2)
                size = stderr_log.tell()
                stderr_log.seek(max(0, size - 4000))
                stderr = stderr_log.read().decode("utf-8", "replace")
                if code != 0:
                    raise VideoflowError(f"FFmpeg 编码失败（退出码 {code}）：{stderr[-2000:]}")
            finally:
                await browser.close()
    except Exception:
        try:
            if proc.stdin and not proc.stdin.closed:
                proc.stdin.close()
        except OSError:
            pass
        if proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=5)
            except (OSError, subprocess.TimeoutExpired):
                proc.kill()
                proc.wait(timeout=5)
        output.unlink(missing_ok=True)
        raise
    finally:
        stderr_log.close()
    if not output.is_file() or output.stat().st_size == 0:
        raise VideoflowError("渲染结束但未生成有效 MP4")
    if output.stat().st_size > MAX_OUTPUT_BYTES:
        output.unlink(missing_ok=True)
        raise VideoflowError("MP4 超过 256 MiB 磁盘预算")
    try:
        decoded = subprocess.run(
            [ffmpeg, "-hide_banner", "-v", "error", "-i", str(output), "-f", "null", "-"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
            timeout=30, check=False,
        )
    except subprocess.TimeoutExpired:
        output.unlink(missing_ok=True)
        raise VideoflowError("MP4 解码复检超过 30 秒") from None
    if decoded.returncode != 0:
        output.unlink(missing_ok=True)
        detail = decoded.stderr.decode("utf-8", "replace")[-2000:]
        raise VideoflowError(f"MP4 解码复检失败：{detail}")
    report = {
        "status": "success", "provider": "code_animation",
        "resolution": f"{spec['width']}x{spec['height']}", "fps": spec["fps"],
        "frames": frame_count, "duration_seconds": round(frame_count / spec["fps"], 3),
        "output": str(output), "audit": audit,
        "elapsed_seconds": round(time.monotonic() - started, 2),
        "security": {"chromium_sandbox": True, "network_requests": "blocked",
                     "external_resources": "rejected", "job_limits": "enforced",
                     "output_size_limit_bytes": MAX_OUTPUT_BYTES,
                     "os_cpu_memory_quotas": "not_enforced"},
    }
    write_text(report_dir / "render_report.json", json.dumps(report, ensure_ascii=False, indent=2))
    return report


def render_code_animation(project_dir, job_path, overwrite=False):
    project = Project.open(project_dir)
    job_file = _inside(project.root, project.abs(project.rel(job_path)), "代码动画 job 文件")
    if not job_file.is_file():
        raise VideoflowError(f"代码动画 job 不存在：{project.rel(job_file)}")
    try:
        job = json.loads(job_file.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise VideoflowError(f"代码动画 job JSON 无法读取：{exc}") from None
    spec = validate_code_animation_job(project.root, job_file, job)
    for scene in spec["scenes"]:
        audit_scene_html(scene["html"])
    if spec["output"].exists() and not overwrite:
        raise VideoflowError(f"输出文件已存在：{project.rel(spec['output'])}；需显式 --overwrite")
    report_dir = _inside(project.root, spec["output"].parent / f"{spec['output'].stem}_code_animation")
    report_dir.mkdir(parents=True, exist_ok=True)
    report = asyncio.run(_render_async(job, spec, report_dir))
    return {
        "status": "success", "provider": "code_animation",
        "adapter_id": "builtin.code_animation", "operation": "render",
        "outputs": [{"path": project.rel(spec["output"]), "media_type": "video/mp4"}],
        "render_report": {k: report[k] for k in ("resolution", "fps", "frames", "duration_seconds", "elapsed_seconds")},
        "warnings": ["代码动画后端仍处于 Pending；该调用仅供开发验证，不能作为生产 Ready 依据。"],
    }
