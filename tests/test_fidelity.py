"""忠实性测试：档案里转抄的内容必须能在策划原文里逐句找到。

草稿内容（以「（待确认草稿）」开头）和工程补充不参与比对。
运行：python -m unittest discover -s tests
"""

import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from videoflow import knowledge  # noqa: E402
from videoflow.stages import VIDEO_TYPES  # noqa: E402

PLANNING = ROOT / "docs" / "planning" / "项目记录.md"
DRAFT = knowledge.GATE_DRAFT_MARK


def norm(text):
    """去掉空白、Markdown 符号，以及记录者在转录时插入的〔…〕批注。"""
    text = re.sub(r"〔[^〕]*〕", "", text)
    return re.sub(r"[\s\\*`>\-•]", "", text)


def candidate(text):
    """比对前去掉句末标点，避免因为多写一个句号而误判。"""
    return norm(text).rstrip("。！？；，、")


def app(record, field):
    value = record.get(field)
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


class TestTypeFidelity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = norm(PLANNING.read_text(encoding="utf-8"))

    def check(self, code, field, strings):
        missing = []
        for s in strings:
            if not s or s.startswith(DRAFT):
                continue
            if candidate(s) not in self.doc:
                missing.append(f"type_{code}.{field}: {s}")
        return missing

    def test_transcribed_strings_exist_in_planning(self):
        missing = []
        for code, _ in VIDEO_TYPES:
            t = knowledge.load_type(code)
            for field in ("main_content", "positioning", "structure", "hook_tactics",
                          "examples", "tips", "agent_duties"):
                missing += self.check(code, field, app(t, field))
            dth = t.get("depth_temperature_height") or {}
            missing += self.check(code, "depth_temperature_height", list(dth.values()))
            research = t.get("research") or {}
            for field in ("sources", "focus", "notes"):
                missing += self.check(code, f"research.{field}", app(research, field))
        self.assertEqual(missing, [], "以下转抄内容在策划原文里找不到：\n" + "\n".join(missing))

    def test_draft_strings_are_not_presented_as_original(self):
        """标为草稿的类型里必须有带标记的草稿内容，且 draft 标记与 status 一致。"""
        for code in ("08", "09", "10"):
            t = knowledge.load_type(code)
            text = json.dumps(t, ensure_ascii=False)
            self.assertEqual(t["status"], "draft_pending_confirmation", code)
            self.assertIn(DRAFT, text, f"type_{code} 标为草稿，但正文里没有草稿标记")


class TestEngineAndRoleFidelity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = norm(PLANNING.read_text(encoding="utf-8"))

    def test_engine_strings_exist_in_planning(self):
        missing = []
        for eid in knowledge.ENGINE_IDS:
            e = knowledge.load_engine(eid)
            for field in ("goal", "responsibility", "modes", "principles"):
                for s in app(e, field):
                    if s and norm(s) not in self.doc:
                        missing.append(f"{eid}.{field}: {s}")
        self.assertEqual(missing, [], "\n".join(missing))

    def test_role_duties_exist_in_planning(self):
        missing = []
        for rid, duty in knowledge.ROLE_DUTIES.items():
            if norm(duty) not in self.doc:
                missing.append(f"{rid}: {duty}")
        self.assertEqual(missing, [], "\n".join(missing))


if __name__ == "__main__":
    unittest.main()
