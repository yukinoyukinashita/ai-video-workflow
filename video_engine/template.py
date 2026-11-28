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
# Extracted from pixelle_video/utils/template_util.py. Changes: removed all
# UI/display functions and the pydantic dependency; path resolution now goes
# through the injected EnginePaths instead of global os_util; default size
# changed to 1920x1080 to match this project's delivery spec; dropped the
# legacy default.html migration.

"""Template discovery, size parsing and path resolution."""

import logging
from pathlib import Path
from typing import Literal, Optional, Tuple

from .paths import EnginePaths

logger = logging.getLogger(__name__)

DEFAULT_SIZE = "1920x1080"
DEFAULT_TEMPLATE = "image_full.html"


def parse_template_size(template_path: str) -> Tuple[int, int]:
    """Parse (width, height) from the template's parent directory name (WxH)."""
    path = Path(template_path)
    dir_name = path.parent.name
    if "x" not in dir_name:
        raise ValueError(
            f"Invalid size format in path: {template_path}. "
            f"Directory name should be 'WIDTHxHEIGHT' (e.g., '1920x1080')"
        )
    try:
        width_str, height_str = dir_name.split("x")
        width, height = int(width_str), int(height_str)
        if width < 100 or height < 100 or width > 10000 or height > 10000:
            raise ValueError(f"Invalid size dimensions: {width}x{height}")
        return width, height
    except ValueError as e:
        raise ValueError(
            f"Failed to parse size from path: {template_path}. "
            f"Expected 'WIDTHxHEIGHT/template.html'. Error: {e}"
        )


def get_template_type(template_name: str) -> Literal["static", "image", "video"]:
    """Detect template type from filename prefix (static_/image_/video_)."""
    name = Path(template_name).name
    if name.startswith("static_"):
        return "static"
    if name.startswith("video_"):
        return "video"
    if name.startswith("image_"):
        return "image"
    logger.warning(
        "Template '%s' doesn't follow naming convention (static_/image_/video_). "
        "Defaulting to 'image' type.",
        template_name,
    )
    return "image"


def resolve_template_path(
    paths: EnginePaths,
    template_input: Optional[str],
    default_size: str = DEFAULT_SIZE,
) -> str:
    """Resolve template input to an absolute path (custom > default).

    Accepts: None (default template), "name.html" (default size),
    "WxH/name.html", or an existing absolute/relative file path.
    """
    if template_input is None:
        template_input = f"{DEFAULT_SIZE}/{DEFAULT_TEMPLATE}"

    candidate = Path(template_input)
    if candidate.is_file():
        return str(candidate.resolve())

    if "/" in template_input or "\\" in template_input:
        parts = candidate.parts
        size, template_name = parts[-2], parts[-1]
    else:
        size, template_name = default_size, template_input

    try:
        return str(paths.template_path(size, template_name))
    except FileNotFoundError:
        raise FileNotFoundError(
            f"Template not found: {size}/{template_name}\n"
            f"Available sizes: {paths.list_sizes()}\n"
            f"Templates for {size}: {paths.list_templates(size)}"
        )
