"""video_engine — independent HTML-template video rendering module.

Extracted from Pixelle-Video (https://github.com/ATH-MaaS/Pixelle-Video,
Apache-2.0, Copyright (C) 2025 AIDC-AI). See LICENSE and NOTICE.

Scope: HTML template management/injection, Playwright rendering, image+audio
composition, concatenation, BGM, task state and output management.
No LLM calls, no content decisions, no dependency on the videoflow package.
"""

__version__ = "0.1.0"

from .compose import VideoCompositor
from .frame_html import HTMLFrameGenerator
from .job import JobError, render_job, validate_job
from .paths import EnginePaths
from .template import get_template_type, parse_template_size, resolve_template_path

__all__ = [
    "VideoCompositor",
    "HTMLFrameGenerator",
    "EnginePaths",
    "JobError",
    "render_job",
    "validate_job",
    "get_template_type",
    "parse_template_size",
    "resolve_template_path",
]
