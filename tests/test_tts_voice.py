"""Tests for reusable narration generation; network TTS is mocked."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from tools import tts_voice


class TestTTSVoice(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.project = Path(self.tmp.name)
        (self.project / "03_Script").mkdir()
        (self.project / "03_Script" / "script_final.md").write_text(
            "# Demo\n\n## 段落一：开场\n\n第一句。\n\n【画面：跳过】\n\n"
            "## 段落二：解释\n\n第二句。\n",
            encoding="utf-8",
        )

    def tearDown(self):
        self.tmp.cleanup()

    def test_project_paths_reject_traversal(self):
        with self.assertRaises(ValueError):
            tts_voice.project_file(self.project, "../outside.md", "script")

    def test_load_segments_skips_visual_notes(self):
        result = tts_voice.load_segments(self.project / "03_Script" / "script_final.md")
        self.assertEqual(len(result), 2)
        self.assertNotIn("画面", result[0]["text"])

    @patch("tools.tts_voice.ffmpeg_executable", return_value="ffmpeg")
    @patch("tools.tts_voice.duration_of", return_value=2.5)
    @patch("tools.tts_voice.synth", new_callable=AsyncMock)
    async def test_generate_writes_audio_and_rebuilds_cumulative_timing(self, synth, duration, ffmpeg):
        async def write_audio(text, voice, rate, path):
            path.write_bytes(b"fake-mp3")
            return [{"text": text, "start": 0.0, "end": 0.5}]
        synth.side_effect = write_audio
        result = await tts_voice.generate(self.project, "voice", "+0%", "03_Script/script_final.md")
        self.assertEqual(len(result["segments"]), 2)
        self.assertEqual(result["segments"][0]["start"], 0.0)
        self.assertEqual(result["segments"][1]["start"], 2.5)
        self.assertEqual(result["total_seconds"], 5.0)
        self.assertTrue((self.project / "05_Assets/audio/narration/seg_01.mp3").is_file())

    @patch("tools.tts_voice.ffmpeg_executable", return_value="ffmpeg")
    @patch("tools.tts_voice.duration_of", return_value=2.0)
    @patch("tools.tts_voice.synth", new_callable=AsyncMock)
    async def test_resume_skips_existing_segment_and_preserves_timing(self, synth, duration, ffmpeg):
        async def write_audio(text, voice, rate, path):
            path.write_bytes(b"fake-mp3")
            return [{"text": text, "start": 0.0, "end": 0.5}]
        synth.side_effect = write_audio
        await tts_voice.generate(self.project, "voice", "+0%", "03_Script/script_final.md")
        synth.reset_mock()
        result = await tts_voice.generate(
            self.project, "voice", "+0%", "03_Script/script_final.md", resume=True
        )
        synth.assert_not_called()
        self.assertEqual(len(result["segments"]), 2)

    @patch("tools.tts_voice.ffmpeg_executable", return_value="ffmpeg")
    @patch("tools.tts_voice.duration_of", return_value=1.0)
    @patch("tools.tts_voice.synth", new_callable=AsyncMock)
    async def test_partial_regeneration_refuses_to_keep_stale_unselected_script_segments(
        self, synth, duration, ffmpeg
    ):
        async def write_audio(text, voice, rate, path):
            path.write_bytes(b"fake-mp3")
            return []
        synth.side_effect = write_audio
        await tts_voice.generate(self.project, "voice", "+0%", "03_Script/script_final.md")
        script = self.project / "03_Script" / "script_final.md"
        script.write_text(
            "## 段落一：开场\n\n第一句。\n\n## 段落二：解释\n\n第二句已修改。\n",
            encoding="utf-8",
        )
        with self.assertRaisesRegex(ValueError, "旧音频段未包含"):
            await tts_voice.generate(
                self.project, "voice", "+0%", "03_Script/script_final.md",
                only=["1"], overwrite=True
            )

    @patch("tools.tts_voice.ffmpeg_executable", return_value="ffmpeg")
    @patch("tools.tts_voice.duration_of", return_value=1.0)
    @patch("tools.tts_voice.synth", new_callable=AsyncMock)
    async def test_partial_overwrite_recalculates_following_segment_offsets(self, synth, duration, ffmpeg):
        async def write_audio(text, voice, rate, path):
            path.write_bytes(b"new-audio")
            return []
        synth.side_effect = write_audio
        await tts_voice.generate(self.project, "voice", "+0%", "03_Script/script_final.md")
        await tts_voice.generate(
            self.project, "voice", "+0%", "03_Script/script_final.md",
            only=["1"], overwrite=True
        )
        timing = json.loads(
            (self.project / "07_PostProduction/narration_timing.json").read_text(encoding="utf-8")
        )
        self.assertEqual(timing["segments"][1]["start"], 1.0)


if __name__ == "__main__":
    unittest.main()
