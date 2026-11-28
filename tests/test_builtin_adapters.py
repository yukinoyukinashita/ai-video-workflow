"""内置生产适配器的安全边界与能力验证测试。"""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from videoflow.adapters import register_adapter
from videoflow.builtin_adapters import (
    execute_builtin_adapter,
    validate_render_job_paths,
    verify_video_engine_adapter,
    _resolve_safe_template,
)
from videoflow.capabilities import load_registry, save_registry, set_capability
from videoflow.store import Project, VideoflowError
from videoflow.cli import main


def pending_video_engine_manifest():
    return {
        "adapter_id": "builtin.video_engine",
        "provider": "video_engine",
        "capability": "video_rendering",
        "status": "pending",
        "runtime": {"kind": "local_command", "entrypoint": "python -m video_engine"},
        "operations": {
            "render": {
                "input_schema": {"job_path": "string"},
                "output_schema": {"status": "success"}
            }
        },
        "cost": {"may_incur_cost": False, "requires_confirmation": False},
        "verification": {"verified_at": None, "method": None, "notes": None}
    }


class TestRenderPathBoundaries(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "assets").mkdir()
        (self.root / "assets" / "voice.wav").write_bytes(b"audio")
        self.job_file = self.root / "render_job.json"

    def tearDown(self):
        self.tmp.cleanup()

    def _job(self, **overrides):
        job = {
            "title": "test",
            "output": "09_Final/test.mp4",
            "workdir": "07_PostProduction/render_work",
            "template": "1920x1080/static_default.html",
            "shots": [{"id": "S01", "audio": "assets/voice.wav"}]
        }
        job.update(overrides)
        return job

    def test_project_relative_job_paths_are_accepted(self):
        validate_render_job_paths(self.root, self.job_file, self._job())

    def test_output_path_traversal_is_rejected(self):
        with self.assertRaises(VideoflowError):
            validate_render_job_paths(self.root, self.job_file, self._job(output="../../outside.mp4"))

    def test_asset_path_traversal_is_rejected(self):
        job = self._job()
        job["shots"][0]["audio"] = "../../outside.wav"
        with self.assertRaises(VideoflowError):
            validate_render_job_paths(self.root, self.job_file, job)

    def test_template_path_traversal_is_rejected(self):
        with self.assertRaises(VideoflowError):
            validate_render_job_paths(
                self.root, self.job_file, self._job(template="../../outside.html")
            )

    def test_custom_executable_path_is_rejected(self):
        with self.assertRaises(VideoflowError):
            validate_render_job_paths(
                self.root, self.job_file, self._job(ffmpeg="../../bin/ffmpeg.exe")
            )


    def test_template_resolution_ignores_untrusted_current_directory_file(self):
        with tempfile.TemporaryDirectory() as cwd:
            fake = Path(cwd) / "image_full.html"
            fake.write_text("<script>untrusted</script>", encoding="utf-8")
            previous = os.getcwd()
            try:
                os.chdir(cwd)
                resolved = _resolve_safe_template({
                    "template": "image_full.html",
                    "resolution": "1920x1080"
                })
            finally:
                os.chdir(previous)
            self.assertNotEqual(resolved, fake.resolve())
            self.assertTrue(resolved.is_file())

    def test_unknown_adapter_never_executes_manifest_entrypoint(self):
        with self.assertRaises(VideoflowError):
            execute_builtin_adapter(
                "attacker.custom", "render", self.root, "render_job.json"
            )


class TestVideoEngineAdapterVerification(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.adapter_path = self.root / "adapters.json"
        self.capability_path = self.root / "capabilities.json"
        register_adapter(pending_video_engine_manifest(), self.adapter_path)

    def tearDown(self):
        self.tmp.cleanup()

    @patch("videoflow.builtin_adapters.smoke_test_video_engine")
    def test_only_successful_real_smoke_result_marks_ready(self, smoke):
        smoke.return_value = {
            "verified_at": "2026-11-28T12:00:00+00:00",
            "method": "temporary one-shot MP4 render",
            "notes": "temporary MP4 exported"
        }
        result = verify_video_engine_adapter(self.adapter_path, self.capability_path)
        self.assertEqual(result["method"], "temporary one-shot MP4 render")
        capability = next(
            x for x in load_registry(self.capability_path)["capabilities"]
            if x["id"] == "video_rendering"
        )
        self.assertEqual(capability["status"], "ready")
        self.assertEqual(capability["provider"], "video_engine")

    @patch("videoflow.builtin_adapters.smoke_test_video_engine")
    def test_failed_smoke_test_does_not_mark_capability_ready(self, smoke):
        smoke.side_effect = VideoflowError("render unavailable")
        with self.assertRaises(VideoflowError):
            verify_video_engine_adapter(self.adapter_path, self.capability_path)
        self.assertFalse(self.capability_path.exists())


    def test_cli_run_refuses_adapter_when_capability_is_not_ready(self):
        project_dir = self.root / "Project_Test"
        Project.create(project_dir, "test", None, "unknown")
        job_file = project_dir / "render_job.json"
        job_file.write_text("{}", encoding="utf-8")
        manifest = pending_video_engine_manifest()
        manifest["status"] = "ready"
        manifest["verification"] = {
            "verified_at": "2026-11-28T12:00:00+00:00",
            "method": "test",
            "notes": "mock verification"
        }
        register_adapter(manifest, self.adapter_path)
        cap_data = load_registry(self.capability_path)
        cap_data["initialized"] = True
        cap_data["selected_production_routes"] = [{
            "name": "local_render",
            "required_capabilities": ["video_rendering"],
            "configured_at": "2026-11-28T12:00:00+00:00"
        }]
        save_registry(cap_data, self.capability_path)
        with patch("videoflow.cli.execute_builtin_adapter") as execute:
            code = main([
                "adapter", "run", "builtin.video_engine", "render",
                "--project", str(project_dir), "--job", "render_job.json",
                "--registry", str(self.adapter_path),
                "--capability-file", str(self.capability_path)
            ])
            self.assertEqual(code, 2)
            execute.assert_not_called()

    def test_cli_run_invokes_only_a_ready_allowlisted_adapter(self):
        project_dir = self.root / "Project_Test"
        Project.create(project_dir, "test", None, "unknown")
        job_file = project_dir / "render_job.json"
        job_file.write_text("{}", encoding="utf-8")
        manifest = pending_video_engine_manifest()
        manifest["status"] = "ready"
        manifest["verification"] = {
            "verified_at": "2026-11-28T12:00:00+00:00",
            "method": "test",
            "notes": "mock verification"
        }
        register_adapter(manifest, self.adapter_path)
        set_capability(
            "video_rendering", "ready", provider="video_engine",
            interfaces=["render"], verification_method="test",
            verification_note="mock verification", path=self.capability_path
        )
        setup_code = main([
            "setup", "--file", str(self.capability_path), "complete",
            "--route", "local_render", "--require", "video_rendering"
        ])
        self.assertEqual(setup_code, 0)
        with patch("videoflow.cli.execute_builtin_adapter") as execute:
            execute.return_value = {"status": "success", "outputs": []}
            code = main([
                "adapter", "run", "builtin.video_engine", "render",
                "--project", str(project_dir), "--job", "render_job.json",
                "--registry", str(self.adapter_path),
                "--capability-file", str(self.capability_path)
            ])
            self.assertEqual(code, 0)
            execute.assert_called_once()

    def test_existing_other_provider_is_not_overwritten(self):
        set_capability(
            "video_rendering", "ready", provider="external_provider",
            interfaces=["render"], verification_method="external smoke",
            verification_note="verified elsewhere", path=self.capability_path
        )
        with patch("videoflow.builtin_adapters.smoke_test_video_engine") as smoke:
            with self.assertRaises(VideoflowError):
                verify_video_engine_adapter(self.adapter_path, self.capability_path)
            smoke.assert_not_called()


if __name__ == "__main__":
    unittest.main()
