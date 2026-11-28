"""Tests for the edge-tts built-in adapter; no external network calls."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from videoflow.adapters import register_adapter
from videoflow.builtin_adapters import run_edge_tts, verify_edge_tts_adapter
from videoflow.capabilities import load_registry
from videoflow.store import Project, VideoflowError


def edge_tts_manifest():
    return {
        "adapter_id": "builtin.edge_tts",
        "provider": "edge_tts",
        "capability": "text_to_speech",
        "status": "pending",
        "runtime": {"kind": "local_command", "entrypoint": "python -m videoflow"},
        "operations": {
            "synthesize": {
                "input_schema": {"job_path": "string"},
                "output_schema": {"status": "success"}
            }
        },
        "cost": {"may_incur_cost": False, "requires_confirmation": False},
        "verification": {"verified_at": None, "method": None, "notes": None}
    }


class TestEdgeTTSAdapter(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.project_dir = self.root / "Project_Test"
        Project.create(self.project_dir, "test", None, "unknown")
        self.job_path = self.project_dir / "tts_job.json"
        self.job_path.write_text(json.dumps({
            "script": "03_Script/script_final.md",
            "voice": "zh-CN-YunxiNeural",
            "rate": "+0%"
        }), encoding="utf-8")
        (self.project_dir / "03_Script" / "script_final.md").write_text(
            "## 段落一\n\n测试旁白。\n", encoding="utf-8"
        )
        self.adapter_path = self.root / "adapters.json"
        self.capability_path = self.root / "capabilities.json"
        register_adapter(edge_tts_manifest(), self.adapter_path)

    def tearDown(self):
        self.tmp.cleanup()

    @patch("tools.tts_voice.generate", new_callable=AsyncMock)
    def test_run_reuses_existing_tts_generator(self, generate):
        generate.return_value = {
            "segments": [{"file": "05_Assets/audio/narration/seg_01.mp3"}],
            "total_seconds": 1.2
        }
        result = run_edge_tts(self.project_dir, self.job_path)
        self.assertEqual(result["status"], "success")
        self.assertEqual(result["outputs"][0]["media_type"], "audio/mpeg")
        generate.assert_awaited_once()

    @patch("videoflow.builtin_adapters.smoke_test_edge_tts")
    def test_only_successful_real_smoke_marks_edge_tts_ready(self, smoke):
        smoke.return_value = {
            "verified_at": "2026-11-28T12:00:00+00:00",
            "method": "temporary real edge-tts MP3 synthesis and FFmpeg duration probe",
            "notes": "temporary MP3 generated"
        }
        evidence = verify_edge_tts_adapter(self.adapter_path, self.capability_path)
        self.assertEqual(evidence["method"], smoke.return_value["method"])
        capability = next(
            item for item in load_registry(self.capability_path)["capabilities"]
            if item["id"] == "text_to_speech"
        )
        self.assertEqual(capability["status"], "ready")
        self.assertEqual(capability["provider"], "edge_tts")

    @patch("videoflow.builtin_adapters.smoke_test_edge_tts")
    def test_existing_other_tts_provider_is_not_overwritten(self, smoke):
        from videoflow.capabilities import set_capability
        set_capability(
            "text_to_speech", "ready", provider="another_tts",
            interfaces=["synthesize"], verification_method="external test",
            verification_note="verified", path=self.capability_path
        )
        with self.assertRaises(VideoflowError):
            verify_edge_tts_adapter(self.adapter_path, self.capability_path)
        smoke.assert_not_called()


if __name__ == "__main__":
    unittest.main()
