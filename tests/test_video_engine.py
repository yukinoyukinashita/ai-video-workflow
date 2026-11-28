"""video_engine 单元测试（不含浏览器/FFmpeg 重渲染）。运行：python -m unittest discover -s tests"""

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from video_engine.job import JobError, validate_job  # noqa: E402
from video_engine.paths import EnginePaths  # noqa: E402
from video_engine.template import (  # noqa: E402
    get_template_type,
    parse_template_size,
    resolve_template_path,
)


def minimal_job(**over):
    job = {
        "title": "测试",
        "output": "out.mp4",
        "shots": [{"id": "T01", "text": "你好", "audio": "a.wav"}],
    }
    job.update(over)
    return job


class TestValidateJob(unittest.TestCase):
    def test_minimal_job_passes(self):
        validate_job(minimal_job())

    def test_missing_title_rejected(self):
        with self.assertRaises(JobError):
            validate_job(minimal_job(title=""))

    def test_output_must_be_mp4(self):
        with self.assertRaises(JobError):
            validate_job(minimal_job(output="out.avi"))

    def test_empty_shots_rejected(self):
        with self.assertRaises(JobError):
            validate_job(minimal_job(shots=[]))

    def test_duplicate_shot_id_rejected(self):
        shot = {"id": "T01", "text": "x", "audio": "a.wav"}
        with self.assertRaises(JobError):
            validate_job(minimal_job(shots=[shot, dict(shot)]))

    def test_image_and_video_mutually_exclusive(self):
        with self.assertRaises(JobError):
            validate_job(minimal_job(shots=[{
                "id": "T01", "text": "x", "audio": "a.wav",
                "image": "i.png", "video": "v.mp4",
            }]))

    def test_bad_resolution_rejected(self):
        with self.assertRaises(JobError):
            validate_job(minimal_job(resolution="1920X1080"))

    def test_bad_bgm_volume_rejected(self):
        with self.assertRaises(JobError):
            validate_job(minimal_job(bgm={"path": "b.wav", "volume": 5}))

    def test_job_params_must_be_dict(self):
        with self.assertRaises(JobError):
            validate_job(minimal_job(params=["x"]))

    def test_fps_boolean_rejected(self):
        with self.assertRaises(JobError):
            validate_job(minimal_job(fps=True))


class TestTemplateSystem(unittest.TestCase):
    def setUp(self):
        self.paths = EnginePaths()

    def test_parse_size(self):
        self.assertEqual(parse_template_size("templates/1920x1080/image_full.html"), (1920, 1080))
        with self.assertRaises(ValueError):
            parse_template_size("templates/abc/image_full.html")

    def test_sizes_and_templates_discovered(self):
        sizes = self.paths.list_sizes()
        for s in ("1080x1920", "1920x1080", "1080x1080"):
            self.assertIn(s, sizes)
        self.assertIn("image_full.html", self.paths.list_templates("1920x1080"))

    def test_resolve_bare_name_uses_default_size(self):
        p = resolve_template_path(self.paths, "image_film.html")
        self.assertIn("1920x1080", p)

    def test_resolve_with_size(self):
        p = resolve_template_path(self.paths, "1080x1920/image_default.html")
        self.assertIn("1080x1920", p)

    def test_resolve_missing_raises(self):
        with self.assertRaises(FileNotFoundError):
            resolve_template_path(self.paths, "1920x1080/no_such.html")

    def test_template_type(self):
        self.assertEqual(get_template_type("static_default.html"), "static")
        self.assertEqual(get_template_type("image_full.html"), "image")
        self.assertEqual(get_template_type("video_default.html"), "video")

    def test_custom_override(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            custom = Path(tmp) / "1920x1080"
            custom.mkdir(parents=True)
            (custom / "image_full.html").write_text("<html>custom</html>", encoding="utf-8")
            paths = EnginePaths(custom_dir=tmp)
            p = paths.template_path("1920x1080", "image_full.html")
            self.assertEqual(p, custom / "image_full.html")
            self.assertIn("image_full.html", paths.list_templates("1920x1080"))


class TestParameterEscaping(unittest.TestCase):
    def test_text_escaped_image_not(self):
        from video_engine.frame_html import HTMLFrameGenerator
        gen = HTMLFrameGenerator(str(
            EnginePaths().template_path("1920x1080", "image_full.html")
        ))
        html = gen._replace_parameters(
            "{{title}}|{{text}}|{{image}}",
            {"title": "<b>标题</b>", "text": "a<b & c", "image": "file:///D:/x.png"},
        )
        self.assertIn("&lt;b&gt;", html)
        self.assertIn("a&lt;b &amp; c", html)
        self.assertIn("file:///D:/x.png", html)

    def test_default_and_bool(self):
        from video_engine.frame_html import HTMLFrameGenerator
        gen = HTMLFrameGenerator(str(
            EnginePaths().template_path("1920x1080", "image_full.html")
        ))
        html = gen._replace_parameters(
            "{{author=默认}}|{{flag:bool}}|{{n:number=3}}",
            {"flag": True},
        )
        self.assertEqual(html, "默认|true|3")

    def test_url_like_text_is_still_escaped(self):
        from video_engine.frame_html import HTMLFrameGenerator
        gen = HTMLFrameGenerator(str(
            EnginePaths().template_path("1920x1080", "image_full.html")
        ))
        html = gen._replace_parameters(
            "{{text}}", {"text": 'https://x.example/<script>"a"'}
        )
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)


class TestResumeHashAndPreflight(unittest.TestCase):
    def test_shot_hash_changes_when_audio_file_changes(self):
        import tempfile

        from video_engine.job import _shot_hash
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            audio = base / "a.wav"
            audio.write_bytes(b"one")
            shot = {"id": "T01", "audio": "a.wav", "text": "x"}
            h1 = _shot_hash(shot, "tpl.html", 25, {}, base)
            self.assertEqual(h1, _shot_hash(shot, "tpl.html", 25, {}, base))
            # 返工后在原路径重新生成配音：哈希必须变化，resume 不能误跳过
            audio.write_bytes(b"two-longer")
            self.assertNotEqual(h1, _shot_hash(shot, "tpl.html", 25, {}, base))

    def test_preflight_lists_all_missing_before_render(self):
        import tempfile

        from video_engine.job import render_job
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            job = minimal_job(
                shots=[
                    {"id": "T01", "audio": "missing1.wav"},
                    {"id": "T02", "audio": "missing2.wav", "image": "missing.png"},
                ],
                bgm={"path": "missing_bgm.wav"},
            )
            jf = base / "job.json"
            jf.write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
            with self.assertRaises(JobError) as ctx:
                render_job(str(jf))
            msg = str(ctx.exception)
            self.assertIn("素材文件缺失", msg)
            for name in ("missing1.wav", "missing2.wav", "missing.png", "missing_bgm.wav"):
                self.assertIn(name, msg)
            # 预检失败不产生任何中间产物
            self.assertFalse((base / "out_render").exists())


if __name__ == "__main__":
    unittest.main()
