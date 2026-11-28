"""知识层测试：档案结构、草稿标注、命名统一、校验命令。

运行：python -m unittest discover -s tests
"""

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from videoflow import knowledge  # noqa: E402
from videoflow.cli import main  # noqa: E402


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(list(argv))
    return code, out.getvalue(), err.getvalue()


class TestRealKnowledge(unittest.TestCase):
    def test_whole_layer_passes_validation(self):
        problems = knowledge.check_all()
        self.assertEqual(problems, [], "\n".join(problems))

    def test_counts(self):
        info = knowledge.summary()
        self.assertEqual(info["types"], 10)
        self.assertEqual(info["engines"], 5)
        self.assertEqual(info["roles"], 7)
        self.assertEqual(info["types_draft"], ["08", "09", "10"])

    def test_type_02_matches_the_exemplar(self):
        t = knowledge.load_type("02")
        self.assertEqual(t["name"], "科普知识与教育类")
        self.assertEqual(len(t["structure"]), 5)
        self.assertEqual(t["structure"][0], "提出问题：一个现象或令人好奇的问题。")
        self.assertEqual(t["depth_temperature_height"]["depth"], "解释原理，而不只是背诵结论。")
        self.assertEqual(t["engines"]["high_weight"], ["knowledge", "visual"])
        self.assertEqual(t["status"], "transcribed")

    def test_draft_types_are_marked_and_explained(self):
        for tid in ("08", "09", "10"):
            t = knowledge.load_type(tid)
            self.assertEqual(t["status"], "draft_pending_confirmation", tid)
            self.assertTrue(t["gaps"], tid)
            text = json.dumps(t, ensure_ascii=False)
            self.assertIn(knowledge.GATE_DRAFT_MARK, text, tid)

    def test_transcribed_types_have_no_draft_marker(self):
        for tid in ("01", "02", "03", "04", "05", "06", "07"):
            t = knowledge.load_type(tid)
            self.assertEqual(t["status"], "transcribed", tid)
            self.assertNotIn(knowledge.GATE_DRAFT_MARK, json.dumps(t, ensure_ascii=False), tid)

    def test_engines_keep_original_counts(self):
        expected = {"hook": (7, 4), "knowledge": (6, 4), "emotion": (6, 4),
                    "visual": (8, 5), "quality": (9, 4)}
        for eid, (modes, principles) in expected.items():
            e = knowledge.load_engine(eid)
            self.assertEqual(len(e["modes"]), modes, eid)
            self.assertEqual(len(e["principles"]), principles, eid)

    def test_roles_quote_original_duties(self):
        for rid, duty in knowledge.ROLE_DUTIES.items():
            text = knowledge.read_role(rid)
            self.assertIn(duty, text, rid)
            self.assertIn("工程补充", text, rid)

    def test_cli_check_and_list(self):
        code, out, _ = run("knowledge", "check")
        self.assertEqual(code, 0)
        self.assertIn("类型 10/10", out)
        code, out, _ = run("knowledge", "list")
        self.assertEqual(code, 0)
        self.assertIn("含待确认草稿", out)
        code, out, _ = run("knowledge", "show", "hook")
        self.assertIn("Hook Engine", out)
        code, out, _ = run("knowledge", "show", "5")
        self.assertIn("故事与剧情创作类", out)


class TestValidationCatchesProblems(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        for d in ("types", "engines", "roles"):
            (self.root / d).mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def base_type(self):
        return {
            "id": "01", "name": "热点资讯与营销传播类", "status": "transcribed",
            "source": ["记录 003"], "main_content": "x", "positioning": "x",
            "structure": ["x"], "hook_tactics": ["x"], "examples": [],
            "depth_temperature_height": {"depth": "x", "temperature": "x", "height": "x"},
            "tips": ["x"], "agent_duties": ["x"],
            "research": {"sources": ["x"], "focus": ["x"], "notes": []},
            "engines": {"high_weight": None, "basis": "原文未给出", "note": ""},
            "gaps": [],
        }

    def write_type(self, data):
        path = self.root / "types" / f"type_{data['id']}.json"
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return path

    def test_missing_type_files_are_reported(self):
        problems = knowledge.check_all(self.root)
        self.assertTrue(any("缺少类型档案" in p for p in problems), problems)
        self.assertTrue(any("缺少引擎档案" in p for p in problems), problems)
        self.assertTrue(any("缺少角色档案" in p for p in problems), problems)

    def test_missing_field_and_empty_structure(self):
        data = self.base_type()
        del data["tips"]
        data["structure"] = []
        path = self.write_type(data)
        problems = []
        knowledge._check_type({**data, "id": "01"}, path, problems)
        self.assertTrue(any("缺少字段 tips" in p for p in problems), problems)
        self.assertTrue(any("structure 必须是非空数组" in p for p in problems), problems)

    def test_draft_marker_requires_draft_status_and_gaps(self):
        data = self.base_type()
        data["tips"] = ["（待确认草稿）补写的建议。"]
        path = self.write_type(data)
        problems = []
        knowledge._check_type(data, path, problems)
        self.assertTrue(any("status 必须是 draft_pending_confirmation" in p for p in problems), problems)

        data["status"] = "draft_pending_confirmation"
        problems = []
        knowledge._check_type(data, path, problems)
        self.assertTrue(any("gaps 必须逐条写明" in p for p in problems), problems)

    def test_engine_id_must_match_filename(self):
        path = self.root / "engines" / "hook.json"
        record = {"id": "vigor", "name": "Hook Engine", "name_zh": "开头", "goal": "x",
                  "responsibility": "x", "modes": ["x"], "principles": ["x"], "answers": "x",
                  "related_stages": {"stages": [], "basis": "原文未明确指定阶段"},
                  "status": "transcribed", "source": ["x"]}
        path.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
        problems = []
        knowledge._check_engine(record, path, problems)
        self.assertTrue(any("id 应等于文件名" in p for p in problems), problems)

    def test_role_rejects_old_file_names(self):
        path = self.root / "roles" / "writer.md"
        path.write_text(
            "# Writer\n\n## 职责\n\n脚本与叙事。\n\n工程补充。\n\n"
            "## 主责阶段\n\n## 主要输入\n\n`03_Script/final_script.md`\n\n"
            "## 主要产出\n\n## 自检清单\n", encoding="utf-8")
        problems = []
        knowledge._check_role("writer", self.root, problems)
        self.assertTrue(any("命名不符合统一方案" in p for p in problems), problems)
        self.assertTrue(any("final_script.md" in p for p in problems), problems)


if __name__ == "__main__":
    unittest.main()
