"""主题托管、能力注册与内部审核的运行时测试。"""

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from videoflow.capabilities import load_registry, set_capability  # noqa: E402
from videoflow.adapters import plan_adapters, register_adapter
from videoflow.cli import main  # noqa: E402
from videoflow.reviews import add_review, latest_review  # noqa: E402
from videoflow.store import Project  # noqa: E402

from test_cli import run  # noqa: E402


class TestCapabilityRegistry(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "registry.json"

    def tearDown(self):
        self.tmp.cleanup()

    def test_ready_requires_real_verification_metadata(self):
        self.path.write_text(json.dumps({
            "schema_version": 1, "initialized": False, "capabilities": [
                {"id": "video_rendering", "status": "ready", "interfaces": {}}
            ]
        }), encoding="utf-8")
        with self.assertRaises(Exception):
            load_registry(self.path)

    def test_capability_ready_does_not_mark_workflow_initialized(self):
        item, data = set_capability(
            "video_rendering", "ready", provider="local_ffmpeg",
            interfaces=["render", "export"],
            verification_method="ffmpeg -version + test render",
            verification_note="在临时目录完成 2 秒测试渲染",
            path=self.path,
        )
        self.assertEqual(item["status"], "ready")
        self.assertFalse(data["initialized"])
        self.assertEqual(load_registry(self.path)["capabilities"][0]["provider"], "local_ffmpeg")

    def test_secret_fields_are_rejected(self):
        self.path.write_text(json.dumps({
            "schema_version": 1, "initialized": False, "capabilities": [],
            "provider": {"api_key": "do-not-store"}
        }), encoding="utf-8")
        with self.assertRaises(Exception):
            load_registry(self.path)

    def test_setup_completion_requires_all_route_capabilities_ready(self):
        set_capability(
            "file_io", "ready", provider="host",
            verification_method="write/read roundtrip",
            verification_note="临时文件读写成功", path=self.path,
        )
        code, _, err = run("setup", "--file", str(self.path), "complete",
                           "--route", "script_only", "--require", "file_io", "--require", "research")
        self.assertEqual(code, 2)
        self.assertIn("research", err)
        set_capability(
            "research", "ready", provider="host_search",
            verification_method="search smoke test",
            verification_note="成功检索并打开公开页面", path=self.path,
        )
        code, out, err = run("setup", "--file", str(self.path), "complete",
                             "--route", "script_only", "--require", "file_io", "--require", "research")
        self.assertEqual(code, 0, err)
        self.assertIn("初始化完成", out)
        self.assertTrue(load_registry(self.path)["initialized"])


class TestInternalReview(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name) / "VideoProjects"
        code, _, err = run("init", "审核测试", "--root", str(root))
        self.assertEqual(code, 0, err)
        self.project = Project.open(next(root.glob("Project_*")))
        code, _, err = run("mode", "theme_autopilot", "--project", str(self.project.root))
        self.assertEqual(code, 0, err)
        self.script = self.project.root / "03_Script" / "script_v01.md"
        self.script.write_text("第一版脚本", encoding="utf-8")
        code, _, err = run("artifact", "add", "03_Script/script_v01.md", "--stage", "S04",
                           "--role", "Writer", "--project", str(self.project.root))
        self.assertEqual(code, 0, err)

    def tearDown(self):
        self.tmp.cleanup()

    def test_review_pass_is_bound_to_exact_artifact_bytes(self):
        record = add_review(self.project, "G02", self.script, "pass", "Critic")
        current, problem = latest_review(self.project, "G02")
        self.assertIsNone(problem)
        self.assertEqual(current["artifact_sha256"], record["artifact_sha256"])
        self.script.write_text("修改过但没有复检的脚本", encoding="utf-8")
        current, problem = latest_review(self.project, "G02")
        self.assertIsNotNone(current)
        self.assertIn("自动失效", problem)

    def test_failed_review_requires_issue(self):
        with self.assertRaises(Exception):
            add_review(self.project, "G02", self.script, "fail", "Critic")

    def test_theme_autopilot_blocks_user_gate_and_requires_critic_review(self):
        code, _, err = run("gate", "G02", "pass", "--comment", "我通过",
                           "--project", str(self.project.root))
        self.assertEqual(code, 2)
        self.assertIn("不是用户闸门", err)
        code, _, err = run("done", "G02", "--project", str(self.project.root))
        self.assertEqual(code, 2)
        self.assertIn("Critic 内部审核", err)

    def test_theme_autopilot_review_command_releases_gate_without_faking_user_gate(self):
        code, _, err = run("review", "add", "G02", "03_Script/script_v01.md", "pass",
                           "--project", str(self.project.root))
        self.assertEqual(code, 0, err)
        state = self.project.load()
        self.assertIsNone(state["gates"]["G02"]["decision"])
        self.assertEqual(state["stages"]["G02"]["status"], "done")
        self.assertEqual(self.project.read_events()[-1]["event"], "internal_review")

    def test_agent_decision_requires_autopilot_and_rationale(self):
        code, _, err = run("decision", "G01", "选择角度二", "--reason", "受众更明确",
                           "--project", str(self.project.root))
        self.assertEqual(code, 0, err)
        event = self.project.read_events()[-1]
        self.assertEqual(event["decision"], "agent_decision")
        self.assertNotEqual(event.get("decided_by"), "user")


    def test_project_check_detects_completed_gate_with_stale_review(self):
        add_review(self.project, "G02", self.script, "pass", "Critic")
        code, _, err = run("review", "add", "G02", "03_Script/script_v01.md", "pass",
                           "--project", str(self.project.root))
        self.assertEqual(code, 0, err)
        self.script.write_text("后来又修改的脚本", encoding="utf-8")
        code, out, _ = run("check", "--project", str(self.project.root))
        self.assertEqual(code, 1)
        self.assertIn("Critic 放行无效", out)



    def test_autopilot_cannot_skip_internal_reviews_when_entering_downstream_stages(self):
        code, _, err = run("enter", "S03", "--project", str(self.project.root))
        self.assertEqual(code, 2)
        self.assertIn("G01 Critic 内部审核未放行", err)

        direction = self.project.root / "02_Creative" / "selected_direction.md"
        direction.write_text("方向二：面向初学者解释", encoding="utf-8")
        add_review(self.project, "G01", direction, "pass", "Critic")
        code, _, err = run("enter", "S04", "--project", str(self.project.root))
        self.assertEqual(code, 0, err)

        code, _, err = run("enter", "S05", "--project", str(self.project.root))
        self.assertEqual(code, 2)
        self.assertIn("G02 Critic 内部审核未放行", err)

        add_review(self.project, "G02", self.script, "pass", "Critic")
        code, _, err = run("enter", "S05", "--project", str(self.project.root))
        self.assertEqual(code, 0, err)

    def test_review_gate_rejects_artifact_from_wrong_stage(self):
        with self.assertRaises(Exception):
            add_review(self.project, "G01", self.script, "pass", "Critic")
        direction = self.project.root / "02_Creative" / "selected_direction.md"
        direction.write_text("方向", encoding="utf-8")
        with self.assertRaises(Exception):
            add_review(self.project, "G02", direction, "pass", "Critic")


    def test_autopilot_keeps_final_gate_for_user_after_quality_stage(self):
        direction = self.project.root / "02_Creative" / "selected_direction.md"
        direction.write_text("方向", encoding="utf-8")
        add_review(self.project, "G01", direction, "pass", "Critic")
        add_review(self.project, "G02", self.script, "pass", "Critic")
        code, _, err = run("enter", "G03", "--project", str(self.project.root))
        self.assertEqual(code, 2)
        self.assertIn("必须先完成 S08", err)
        code, _, err = run("enter", "S08", "--project", str(self.project.root))
        self.assertEqual(code, 0, err)
        code, _, err = run("done", "S08", "--project", str(self.project.root))
        self.assertEqual(code, 0, err)
        code, _, err = run("enter", "G03", "--project", str(self.project.root))
        self.assertEqual(code, 0, err)
        code, _, err = run("done", "G03", "--project", str(self.project.root))
        self.assertEqual(code, 2)
        self.assertIn("只有用户", err)


    def test_review_cli_requires_registered_artifact_with_matching_stage(self):
        code, _, err = run("review", "add", "G01", "03_Script/script_v01.md", "pass",
                           "--project", str(self.project.root))
        self.assertEqual(code, 2)
        self.assertIn("产物阶段属于", err)


class TestAdapterRegistry(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.cap_path = self.root / "capabilities.json"
        self.adapter_path = self.root / "adapters.json"
        set_capability(
            "video_rendering", "ready", provider="local_ffmpeg",
            interfaces=["render"],
            verification_method="render smoke test",
            verification_note="在临时目录成功导出短视频",
            path=self.cap_path,
        )
        self.manifest = {
            "adapter_id": "local.ffmpeg",
            "provider": "local_ffmpeg",
            "capability": "video_rendering",
            "status": "ready",
            "runtime": {"kind": "local_command", "entrypoint": "ffmpeg"},
            "operations": {
                "render": {
                    "input_schema": {"type": "object"},
                    "output_schema": {"type": "object"}
                }
            },
            "cost": {"may_incur_cost": False, "requires_confirmation": False},
            "verification": {
                "verified_at": "2026-11-28T12:00:00+08:00",
                "method": "临时目录 smoke test",
                "notes": "真实渲染成功"
            },
            "constraints": {"formats": ["mp4"]}
        }

    def tearDown(self):
        self.tmp.cleanup()

    def test_plan_only_returns_ready_provider_and_verified_operation(self):
        register_adapter(self.manifest, self.adapter_path)
        candidates = plan_adapters("video_rendering", "render",
                                   adapter_path=self.adapter_path, capability_path=self.cap_path)
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0]["adapter_id"], "local.ffmpeg")

    def test_unverified_operation_cannot_be_planned(self):
        self.manifest["operations"]["transcode"] = {"input_schema": {}, "output_schema": {}}
        register_adapter(self.manifest, self.adapter_path)
        with self.assertRaises(Exception):
            plan_adapters("video_rendering", "transcode",
                          adapter_path=self.adapter_path, capability_path=self.cap_path)

    def test_paid_adapter_must_require_confirmation(self):
        self.manifest["cost"] = {"may_incur_cost": True, "requires_confirmation": False}
        with self.assertRaises(Exception):
            register_adapter(self.manifest, self.adapter_path)

    def test_manifest_rejects_secret_values(self):
        self.manifest["auth"] = {"api_key": "not-a-real-key"}
        with self.assertRaises(Exception):
            register_adapter(self.manifest, self.adapter_path)

    def test_adapter_cli_registers_manifest_and_prints_non_executing_plan(self):
        manifest_path = self.root / "manifest.json"
        manifest_path.write_text(json.dumps(self.manifest), encoding="utf-8")
        code, out, err = run("adapter", "add", str(manifest_path),
                             "--registry", str(self.adapter_path))
        self.assertEqual(code, 0, err)
        code, out, err = run("adapter", "plan", "video_rendering", "render",
                             "--registry", str(self.adapter_path),
                             "--capability-file", str(self.cap_path))
        self.assertEqual(code, 0, err)
        self.assertIn("local.ffmpeg", out)
        self.assertIn("不会执行适配器", out)




if __name__ == "__main__":
    unittest.main()
