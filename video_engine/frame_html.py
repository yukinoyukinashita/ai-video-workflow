# Copyright (C) 2025 AIDC-AI
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#     http://www.apache.org/licenses/LICENSE-2.0
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
# Modified from Pixelle-Video (https://github.com/ATH-MaaS/Pixelle-Video):
# Extracted from pixelle_video/services/frame_html.py. Changes:
# - loguru replaced by standard logging; bs4 meta parsing replaced by regex
# - fixed `_browser_loop_id` typo in browser reset (stale reference bug)
# - text values are HTML-escaped before injection (only image values exempt;
#   URL-like text is escaped too, to prevent raw HTML injection)
# - waits for document.fonts.ready in addition to networkidle
# - added a synchronous API backed by a dedicated persistent event loop
# - PLAYWRIGHT_BROWSERS_PATH defaults to the project-local .venv/ms-playwright
# - on render failure the temporary HTML file is kept for diagnostics
# - output_path is required (no os_util/cwd dependency)

"""HTML template rendering via Playwright headless Chromium.

Template variable DSL (unchanged from Pixelle-Video):
    {{name}}  {{name=default}}  {{name:type}}  {{name:type=default}}
    type in {text, number, color, bool}; preset variables: title/text/image/index.
"""

import asyncio
import html as html_lib
import logging
import os
import re
import tempfile
import threading
from pathlib import Path
from typing import Any, Dict, Optional

from .template import parse_template_size

logger = logging.getLogger(__name__)

PARAM_PATTERN = r"\{\{([a-zA-Z_][a-zA-Z0-9_]*)(?::([a-z]+))?(?:=([^}]+))?\}\}"
PRESET_PARAMS = {"title", "text", "image", "index"}
_URL_PREFIXES = ("http://", "https://", "data:", "file://")

# Project-local browser install (see docs/工具配置清单.md). Only set when the
# caller has not chosen a location and the directory actually exists.
_REPO_ROOT = Path(__file__).resolve().parent.parent
_LOCAL_BROWSERS = _REPO_ROOT / ".venv" / "ms-playwright"


def _escape_value(param_name: str, value: Any) -> str:
    """Stringify a value; HTML-escape everything except the image parameter.

    Only `image` is exempt (it is a file URI / URL placed into src attributes).
    Text that merely starts with a URL prefix must still be escaped, otherwise
    script text could inject raw HTML into the template.
    """
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return ""
    text = str(value)
    if param_name == "image":
        return text
    return html_lib.escape(text, quote=True)


class _LoopThread:
    """Persistent background event loop so the shared browser survives calls."""

    _lock = threading.Lock()
    _loop: Optional[asyncio.AbstractEventLoop] = None
    _thread: Optional[threading.Thread] = None

    @classmethod
    def run(cls, coro):
        with cls._lock:
            if cls._loop is None or cls._loop.is_closed():
                cls._loop = asyncio.new_event_loop()
                cls._thread = threading.Thread(
                    target=cls._loop.run_forever, name="video-engine-loop", daemon=True
                )
                cls._thread.start()
        return asyncio.run_coroutine_threadsafe(coro, cls._loop).result()

    @classmethod
    def shutdown(cls):
        with cls._lock:
            if cls._loop is not None and not cls._loop.is_closed():
                cls._loop.call_soon_threadsafe(cls._loop.stop)
                cls._thread.join(timeout=5)
                cls._loop.close()
            cls._loop = None
            cls._thread = None


class HTMLFrameGenerator:
    """Render an HTML template to a PNG frame with variable substitution."""

    _browser = None
    _playwright = None
    _browser_loop = None

    def __init__(self, template_path: str):
        self.template_path = str(template_path)
        self.template = self._load_template(self.template_path)
        self.width, self.height = parse_template_size(self.template_path)
        logger.debug(
            "Loaded HTML template: %s (size: %dx%d)",
            self.template_path, self.width, self.height,
        )

    @staticmethod
    def _load_template(template_path: str) -> str:
        path = Path(template_path)
        if not path.exists():
            raise FileNotFoundError(f"Template not found: {template_path}")
        return path.read_text(encoding="utf-8")

    def get_media_size(self) -> tuple:
        """Media size from <meta name="template:media-width/height"> tags."""
        w = re.search(
            r'<meta[^>]+name=["\']template:media-width["\'][^>]+content=["\'](\d+)["\']',
            self.template,
        )
        h = re.search(
            r'<meta[^>]+name=["\']template:media-height["\'][^>]+content=["\'](\d+)["\']',
            self.template,
        )
        if w and h:
            return int(w.group(1)), int(h.group(1))
        return 1024, 1024

    def parse_template_parameters(self) -> Dict[str, Dict[str, Any]]:
        """Discover custom parameters declared in the template DSL."""
        params: Dict[str, Dict[str, Any]] = {}
        for match in re.finditer(PARAM_PATTERN, self.template):
            name = match.group(1)
            ptype = match.group(2) or "text"
            default_str = match.group(3)
            if name in PRESET_PARAMS or name in params:
                continue
            if ptype not in {"text", "number", "color", "bool"}:
                logger.warning("Unknown parameter type '%s' for '%s'", ptype, name)
                ptype = "text"
            params[name] = {
                "type": ptype,
                "default": self._parse_default_value(ptype, default_str),
                "label": name,
            }
        return params

    @staticmethod
    def _parse_default_value(param_type: str, value_str: Optional[str]) -> Any:
        if value_str is None:
            return {"text": "", "number": 0, "color": "#000000", "bool": False}.get(param_type, "")
        if param_type == "number":
            try:
                return float(value_str) if "." in value_str else int(value_str)
            except ValueError:
                return 0
        if param_type == "bool":
            return value_str.lower() in {"true", "1", "yes", "on"}
        if param_type == "color":
            return value_str if value_str.startswith("#") else f"#{value_str}"
        return value_str

    def _replace_parameters(self, html: str, values: Dict[str, Any]) -> str:
        def replacer(match):
            name = match.group(1)
            default_str = match.group(3)
            if name in values:
                return _escape_value(name, values[name])
            if default_str:
                return default_str
            return ""

        return re.sub(PARAM_PATTERN, replacer, html)

    @classmethod
    async def _ensure_browser(cls):
        current_loop = asyncio.get_running_loop()
        usable = (
            cls._browser is not None
            and cls._browser_loop is current_loop
            and cls._browser.is_connected()
        )
        if not usable:
            if cls._browser is not None and cls._browser_loop is not current_loop:
                logger.warning("Cross-loop browser reuse detected; recreating browser")
            cls._browser = None
            cls._playwright = None
            if "PLAYWRIGHT_BROWSERS_PATH" not in os.environ and _LOCAL_BROWSERS.is_dir():
                os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(_LOCAL_BROWSERS)
            from playwright.async_api import async_playwright

            cls._playwright = await async_playwright().start()
            cls._browser = await cls._playwright.chromium.launch(
                args=[
                    "--no-sandbox",
                    "--disable-dev-shm-usage",
                    "--disable-gpu",
                    "--disable-extensions",
                ]
            )
            cls._browser_loop = current_loop
            logger.debug("Initialized Playwright Chromium browser")
        return cls._browser

    @classmethod
    async def _reset_browser(cls):
        if cls._browser:
            try:
                if cls._browser.is_connected():
                    await asyncio.wait_for(cls._browser.close(), timeout=5)
            except Exception as e:
                logger.debug("Ignoring error closing stale browser: %s", e)
            finally:
                cls._browser = None
        if cls._playwright:
            try:
                await asyncio.wait_for(cls._playwright.stop(), timeout=5)
            except Exception as e:
                logger.debug("Ignoring error stopping stale Playwright: %s", e)
            finally:
                cls._playwright = None
                cls._browser_loop = None  # fixed: was `_browser_loop_id` upstream

    @classmethod
    async def close_browser_async(cls):
        await cls._reset_browser()

    @classmethod
    def close_browser(cls):
        """Synchronous teardown of the shared browser and its event loop."""
        try:
            _LoopThread.run(cls.close_browser_async())
        finally:
            _LoopThread.shutdown()

    async def generate_frame_async(
        self,
        title: str,
        text: str,
        image: str = "",
        ext: Optional[Dict[str, Any]] = None,
        output_path: str = "",
    ) -> str:
        if not output_path:
            raise ValueError("output_path is required")
        if image and not image.startswith(_URL_PREFIXES):
            image_path = Path(image)
            if not image_path.is_absolute():
                image_path = Path.cwd() / image
            if not image_path.exists():
                logger.warning("Image file not found: %s", image_path)
            else:
                image = image_path.as_uri()

        context: Dict[str, Any] = {"title": title, "text": text, "image": image}
        if ext:
            context.update(ext)
        html = self._replace_parameters(self.template, context)

        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
        tmp_html_path = None
        page = None
        succeeded = False
        try:
            try:
                browser = await self._ensure_browser()
            except Exception as e:
                logger.warning("Browser connection failed, restarting once: %s", e)
                await self._reset_browser()
                browser = await self._ensure_browser()
            page = await browser.new_page(
                viewport={"width": self.width, "height": self.height},
                device_scale_factor=1,
            )
            # Write HTML to a temp file and load via file:// so local image
            # references share the same origin.
            fd, tmp_html_path = tempfile.mkstemp(suffix=".html", prefix="ve_frame_")
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(html)
            await page.goto(Path(tmp_html_path).as_uri(), wait_until="networkidle")
            await page.evaluate("() => document.fonts.ready.then(() => true)")
            await page.screenshot(path=output_path, type="png", omit_background=True)
            succeeded = True
            logger.info("Frame generated: %s", output_path)
            return output_path
        except Exception as e:
            # Keep the temp HTML for diagnostics; caller may archive it.
            raise RuntimeError(
                f"HTML rendering failed: {type(e).__name__}: {e}"
                + (f" (problem HTML kept at: {tmp_html_path})" if tmp_html_path else "")
            ) from e
        finally:
            if page:
                await page.close()
            # On success remove the temp HTML; on failure it is kept (above).
            if succeeded and tmp_html_path and os.path.exists(tmp_html_path):
                try:
                    os.unlink(tmp_html_path)
                except OSError:
                    pass

    def generate_frame(
        self,
        title: str,
        text: str,
        image: str = "",
        ext: Optional[Dict[str, Any]] = None,
        output_path: str = "",
    ) -> str:
        """Synchronous wrapper around generate_frame_async."""
        return _LoopThread.run(
            self.generate_frame_async(title, text, image, ext, output_path)
        )
