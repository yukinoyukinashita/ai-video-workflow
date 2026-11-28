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
# Rewritten from pixelle_video/utils/os_util.py as a parameterized path
# provider. Changes: root directory is injected explicitly (no cwd fallback,
# no PIXELLE_VIDEO_ROOT env dependency), no mkdir side effects on reads,
# resource scope reduced to templates only.

"""Parameterized path provider for video_engine.

Replaces Pixelle-Video's os_util global/cwd-based path resolution.
All paths derive from an explicitly injected root; nothing depends on
the process working directory.
"""

from pathlib import Path
from typing import List, Optional

PACKAGE_ROOT = Path(__file__).resolve().parent


class EnginePaths:
    """Template/resource path resolution with custom override support.

    Search priority: custom_templates/{size}/{name} > templates/{size}/{name}
    """

    def __init__(self, root: Optional[str] = None, custom_dir: Optional[str] = None):
        self.root = Path(root).resolve() if root else PACKAGE_ROOT
        self.templates_dir = self.root / "templates"
        self.custom_dir = (
            Path(custom_dir).resolve() if custom_dir else self.root / "custom_templates"
        )

    def has_template(self, size: str, name: str) -> bool:
        return (
            (self.custom_dir / size / name).is_file()
            or (self.templates_dir / size / name).is_file()
        )

    def template_path(self, size: str, name: str) -> Path:
        """Resolve template file path (custom first). Raises FileNotFoundError."""
        custom = self.custom_dir / size / name
        if custom.is_file():
            return custom
        default = self.templates_dir / size / name
        if default.is_file():
            return default
        raise FileNotFoundError(
            f"Template not found: {size}/{name}\n"
            f"  Searched:\n    1. {custom} (custom)\n    2. {default} (default)"
        )

    def list_sizes(self) -> List[str]:
        """List valid WxH size directories merged from default and custom."""
        dirs = set()
        for base in (self.templates_dir, self.custom_dir):
            if base.is_dir():
                for item in base.iterdir():
                    if not item.is_dir() or "x" not in item.name:
                        continue
                    w, _, h = item.name.partition("x")
                    if w.isdigit() and h.isdigit():
                        dirs.add(item.name)
        return sorted(dirs)

    def list_templates(self, size: str) -> List[str]:
        """List .html template filenames for a size (custom overrides default)."""
        files = {}
        for base in (self.templates_dir, self.custom_dir):
            d = base / size
            if d.is_dir():
                for item in d.iterdir():
                    if item.is_file() and item.name.endswith(".html"):
                        files[item.name] = str(item)
        return sorted(files)
