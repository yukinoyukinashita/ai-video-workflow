"""安全な代码动画 job/场景预检测试；不替代真实 Chromium smoke render。"""
import tempfile
import unittest
from pathlib import Path

from videoflow.code_animation import audit_scene_html, validate_code_animation_job
from videoflow.store import VideoflowError


SAFE_HTML = """<!doctype html><html><head><style>body{margin:0}</style></head>
<body><canvas id="c"></canvas><script>
window.render = (t) => { document.body.dataset.t = String(t); };
window.__ready = true;
</script></body></html>"""


class TestCodeAnimationAudit(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.scene = self.root / "scene.html"
        self.scene.write_text(SAFE_HTML, encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_accepts_self_contained_deterministic_scene(self):
        result = audit_scene_html(self.scene)
        self.assertEqual(result["status"], "passed")

    def test_rejects_network_api(self):
        self.scene.write_text(
            "<script>window.render=t=>fetch('https://example.com');window.__ready=true;</script>",
            encoding="utf-8",
        )
        with self.assertRaises(VideoflowError):
            audit_scene_html(self.scene)

    def test_rejects_external_resources(self):
        self.scene.write_text(
            '<script src="https://example.com/a.js"></script>'
            '<script>window.render=t=>{};window.__ready=true;</script>',
            encoding="utf-8",
        )
        with self.assertRaises(VideoflowError):
            audit_scene_html(self.scene)

    def test_rejects_wall_clock_and_timer_apis(self):
        self.scene.write_text(
            "<script>window.render=t=>Date.now();window.__ready=true;</script>",
            encoding="utf-8",
        )
        with self.assertRaises(VideoflowError):
            audit_scene_html(self.scene)

    def test_rejects_css_keyframes_and_imports(self):
        self.scene.write_text(
            "<style>@import 'theme.css'; @keyframes pulse {from{opacity:0}to{opacity:1}}</style>"
            "<script>window.render=t=>{};window.__ready=true;</script>",
            encoding="utf-8",
        )
        with self.assertRaises(VideoflowError):
            audit_scene_html(self.scene)

    def test_rejects_location_navigation(self):
        self.scene.write_text(
            "<script>window.render=t=>{location='file:///C:/secret.txt'};window.__ready=true;</script>",
            encoding="utf-8",
        )
        with self.assertRaises(VideoflowError):
            audit_scene_html(self.scene)

    def test_rejects_meta_refresh_navigation(self):
        self.scene.write_text(
            '<meta http-equiv="refresh" content="0;url=file:///C:/secret.txt">'
            "<script>window.render=t=>{};window.__ready=true;</script>",
            encoding="utf-8",
        )
        with self.assertRaises(VideoflowError):
            audit_scene_html(self.scene)

    def test_rejects_missing_scene_contract(self):
        self.scene.write_text("<p>no script</p>", encoding="utf-8")
        with self.assertRaises(VideoflowError):
            audit_scene_html(self.scene)


class TestCodeAnimationJob(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.scene = self.root / "scene.html"
        self.scene.write_text(SAFE_HTML, encoding="utf-8")
        self.job_file = self.root / "job.json"

    def tearDown(self):
        self.tmp.cleanup()

    def job(self, **changes):
        value = {
            "title": "test animation",
            "resolution": "1280x720",
            "fps": 25,
            "output": "out.mp4",
            "scenes": [{"id": "S01", "html": "scene.html", "duration": 2.0}],
        }
        value.update(changes)
        return value

    def test_valid_job_is_accepted(self):
        result = validate_code_animation_job(self.root, self.job_file, self.job())
        self.assertEqual(result["frames"], 50)
        self.assertEqual(result["width"], 1280)

    def test_path_traversal_is_rejected(self):
        with self.assertRaises(VideoflowError):
            validate_code_animation_job(
                self.root, self.job_file,
                self.job(scenes=[{"id": "S01", "html": "../../outside.html", "duration": 1}]),
            )

    def test_frame_budget_is_enforced(self):
        with self.assertRaises(VideoflowError):
            validate_code_animation_job(
                self.root, self.job_file,
                self.job(scenes=[
                    {"id": "S01", "html": "scene.html", "duration": 8},
                    {"id": "S02", "html": "scene.html", "duration": 8},
                ], fps=30),
            )

    def test_per_scene_frame_rounding_cannot_exceed_global_budget(self):
        scenes = [
            {"id": f"S{i:02d}", "html": "scene.html", "duration": 1.25}
            for i in range(12)
        ]
        with self.assertRaises(VideoflowError):
            validate_code_animation_job(
                self.root, self.job_file,
                self.job(scenes=scenes, fps=30),
            )

    def test_unknown_job_fields_are_rejected(self):
        with self.assertRaises(VideoflowError):
            validate_code_animation_job(self.root, self.job_file, self.job(command="python"))

    def test_duplicate_scene_ids_are_rejected(self):
        with self.assertRaises(VideoflowError):
            validate_code_animation_job(
                self.root, self.job_file,
                self.job(scenes=[
                    {"id": "S01", "html": "scene.html", "duration": 1},
                    {"id": "S01", "html": "scene.html", "duration": 1},
                ]),
            )


if __name__ == "__main__":
    unittest.main()
