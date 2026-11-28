"""S06R 阶段接入与旧项目兼容迁移的回归测试。运行：python -m unittest discover -s tests"""

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from videoflow.stages import GATE_IDS, STAGE_BY_ID, STAGE_IDS  # noqa: E402
from videoflow.store import Project, new_state  # noqa: E402

from test_cli import Base, run  # noqa: E402


class TestS06RStage(Base):
    def test_s06r_registered_between_s06_and_s07(self):
        self.assertIn("S06R", STAGE_IDS)
        self.assertLess(STAGE_IDS.index("S06"), STAGE_IDS.index("S06R"))
        self.assertLess(STAGE_IDS.index("S06R"), STAGE_IDS.index("S07"))
        self.assertFalse(STAGE_BY_ID["S06R"].gate)
        self.assertEqual(GATE_IDS, ["G01", "G02", "G03"])
        self.assertEqual(STAGE_BY_ID["S06R"].spec, "specs/S06R_render.md")
        self.assertTrue((ROOT / "specs" / "S06R_render.md").is_file())

    def test_new_project_can_enter_and_done_s06r(self):
        self.init()
        code, _, err = self.vf("enter", "S06R", "--task", "渲染测试")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.state()["current_stage"], "S06R")
        code, _, err = self.vf("done", "S06R", "--note", "测试完成")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.state()["stages"]["S06R"]["status"], "done")

    def test_old_project_without_s06r_migrates_on_load(self):
        self.init()
        # 模拟旧项目：从状态文件里删掉 S06R 键并落盘
        state = self.project.load()
        del state["stages"]["S06R"]
        self.project.save(state)
        raw = json.loads(self.project.state_path.read_text(encoding="utf-8"))
        self.assertNotIn("S06R", raw["stages"])

        # 加载时自动补齐，且可以进入新阶段
        migrated = self.project.load()
        self.assertEqual(migrated["stages"]["S06R"]["status"], "pending")
        code, _, err = self.vf("enter", "S06R")
        self.assertEqual(code, 0, err)
        code, _, err = self.vf("done", "S06R", "--note", "旧项目迁移后渲染")
        self.assertEqual(code, 0, err)

    def test_old_project_integrity_passes_after_sync(self):
        self.init()
        state = self.project.load()
        del state["stages"]["S06R"]
        self.project.save(state)
        # 迁移后状态页与状态文件不同步，sync 之后 check 应通过
        code, _, err = self.vf("sync")
        self.assertEqual(code, 0, err)
        code, out, err = self.vf("check")
        self.assertEqual(code, 0, err)

    def test_gates_unchanged_by_s06r(self):
        self.init()
        for gid in GATE_IDS:
            code, _, err = self.vf("gate", gid, "pass", "--comment", "测试")
            self.assertEqual(code, 0, err)
        self.assertEqual(len(GATE_IDS), 3)

    def test_status_page_orders_stages_by_catalog_after_migration(self):
        self.init()
        self.vf("done", "S00")
        # 模拟旧项目迁移：S06R 键被删掉后重新加载，会追加在字典末尾
        state = self.project.load()
        del state["stages"]["S06R"]
        self.project.save(state)
        self.project.load()
        self.vf("enter", "S06R")
        self.vf("done", "S06R", "--note", "渲染完成")
        self.vf("enter", "S07")
        self.vf("done", "S07")
        page = (self.project.root / "00_Project" / "workflow_status.md").read_text(encoding="utf-8")
        done_section = page.split("## 2. 已完成的阶段")[1].split("## 3.")[0]
        self.assertLess(done_section.index("S06R"), done_section.index("S07"))


if __name__ == "__main__":
    unittest.main()
