"""video_engine CLI.

Usage:
    python -m video_engine render --input job.json [--resume] [--base-dir DIR]
    python -m video_engine validate --input job.json
    python -m video_engine templates [--size 1920x1080]
"""

import argparse
import json
import logging
import sys

from .job import JobError, render_job, validate_job
from .paths import EnginePaths


def _setup_logging(verbose: bool) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )


def cmd_render(args) -> int:
    try:
        report = render_job(args.input, resume=args.resume, base_dir=args.base_dir)
    except JobError as e:
        print(f"渲染失败：{e}", file=sys.stderr)
        return 1
    print(json.dumps(
        {"status": report["status"], "output": report["output"],
         "workdir": report["workdir"], "warnings": report["warnings"]},
        ensure_ascii=False, indent=2,
    ))
    return 0


def cmd_validate(args) -> int:
    try:
        job = json.loads(open(args.input, encoding="utf-8").read())
        validate_job(job)
    except (OSError, json.JSONDecodeError, JobError) as e:
        print(f"校验失败：{e}", file=sys.stderr)
        return 1
    print("job 校验通过")
    return 0


def cmd_templates(args) -> int:
    paths = EnginePaths()
    sizes = [args.size] if args.size else paths.list_sizes()
    for size in sizes:
        print(f"{size}:")
        for name in paths.list_templates(size):
            print(f"  {name}")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="video_engine", description="HTML 模板视频渲染引擎")
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="command", required=True)

    p_render = sub.add_parser("render", help="按 job JSON 渲染 MP4")
    p_render.add_argument("--input", required=True, help="job JSON 路径")
    p_render.add_argument("--resume", action="store_true", help="跳过参数未变且已完成的镜头")
    p_render.add_argument("--base-dir", help="相对路径基准目录（默认 job 文件所在目录）")
    p_render.set_defaults(func=cmd_render)

    p_validate = sub.add_parser("validate", help="只校验 job JSON")
    p_validate.add_argument("--input", required=True)
    p_validate.set_defaults(func=cmd_validate)

    p_templates = sub.add_parser("templates", help="列出可用模板")
    p_templates.add_argument("--size", help="只看指定尺寸，如 1920x1080")
    p_templates.set_defaults(func=cmd_templates)

    args = parser.parse_args(argv)
    _setup_logging(args.verbose)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
