"""基础骨架的自动化测试。运行：python -m unittest discover -s tests"""

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from videoflow import __version__  # noqa: E402
from videoflow import store as store_mod  # noqa: E402
from videoflow.cli import main  # noqa: E402
from videoflow.stages import STAGE_IDS  # noqa: E402
from videoflow.store import DIRECTORIES, Project, VideoflowError, parse_version, resolve_project  # noqa: E402


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(list(argv))
    return code, out.getvalue(), err.getvalue()


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "VideoProjects"

    def tearDown(self):
        self._tmp.cleanup()

    def init(self, name="测试片", *extra):
        code, out, err = run("init", name, "--root", str(self.root), *extra)
        self.assertEqual(code, 0, err)
        self.project = Project.open(sorted(self.root.glob("Project_*"))[-1])
        return out

    def vf(self, *argv):
        return run(*argv, "--project", str(self.project.root))

    def state(self):
        return self.project.load()


class TestInit(Base):
    def test_creates_directory_template_and_state_files(self):
        self.init("测试片", "--type", "02", "--network", "both")
        for d in DIRECTORIES:
            self.assertTrue((self.project.root / d).is_dir(), d)
        self.assertEqual(self.project.root.name, "Project_001_测试片")
        for f in ("workflow_state.json", "workflow_status.md", "project_config.json",
                  "project_info.md", "event_log.jsonl"):
            self.assertTrue((self.project.root / "00_Project" / f).is_file(), f)
        config = json.loads((self.project.root / "00_Project" / "project_config.json").read_text(encoding="utf-8"))
        self.assertEqual(config["network_mode"], "both")
        self.assertEqual(config["billing_policy"]["paid_requires"], "explicit_user_consent")
        self.assertEqual(config["runtime"]["external_ui"], False)
        s = self.state()
        self.assertEqual(s["video_type"], "02 科普知识与教育类")
        self.assertEqual(list(s["stages"]), STAGE_IDS)
        self.assertEqual(s["event_count"], 1)

    def test_project_numbers_increase(self):
        self.init("甲")
        self.init("乙")
        self.assertEqual(self.project.root.name, "Project_002_乙")

    def test_rejects_bad_type_and_bad_network(self):
        code, _, err = run("init", "x", "--type", "99", "--root", str(self.root))
        self.assertEqual(code, 2)
        self.assertIn("未知视频类型", err)
        code, _, err = run("init", "x", "--network", "mars", "--root", str(self.root))
        self.assertEqual(code, 2)
        self.assertFalse(self.root.exists() and any(self.root.iterdir()))

    def test_name_is_sanitized(self):
        self.init('a/b:c*d?"<>|')
        self.assertEqual(self.project.root.name, "Project_001_a_b_c_d")

    def test_status_page_has_eight_sections(self):
        self.init()
        text = (self.project.root / "00_Project" / "workflow_status.md").read_text(encoding="utf-8")
        for i in range(1, 9):
            self.assertIn(f"## {i}.", text)
        self.assertIn("未开始", text)


class TestStages(Base):
    def test_any_stage_can_be_entered_first(self):
        self.init()
        code, out, _ = self.vf("enter", "S04")
        self.assertEqual(code, 0)
        s = self.state()
        self.assertEqual(s["current_stage"], "S04")
        self.assertEqual(s["stages"]["S04"]["status"], "in_progress")
        self.assertEqual(s["stages"]["S01"]["status"], "pending")

    def test_return_to_earlier_stage_is_recorded_not_blocked(self):
        self.init()
        self.vf("enter", "S02")
        self.vf("done", "S02")
        self.vf("enter", "G01")
        self.vf("gate", "G01", "pass", "--comment", "方向可以")
        self.vf("enter", "S04")
        code, out, _ = self.vf("enter", "S03", "--reason", "脚本写作时发现研究有缺口")
        self.assertEqual(code, 0)
        self.assertIn("返回", out)
        events = self.project.read_events()
        self.assertEqual(events[-1]["event"], "stage_return")
        self.assertEqual(events[-1]["from_stage"], "S04")
        self.assertEqual(events[-1]["reason"], "脚本写作时发现研究有缺口")
        self.assertEqual(self.state()["stages"]["S04"]["status"], "in_progress")
        page = (self.project.root / "00_Project" / "workflow_status.md").read_text(encoding="utf-8")
        self.assertIn("从 S04 脚本创作 返回 S03 深入资料研究（脚本写作时发现研究有缺口）", page)

    def test_reenter_a_finished_stage_keeps_history(self):
        self.init()
        self.vf("enter", "S02")
        self.vf("done", "S02")
        self.vf("enter", "S02")
        st = self.state()["stages"]["S02"]
        self.assertEqual(st["visits"], 2)
        self.assertEqual(st["done_count"], 1)
        self.assertEqual(st["status"], "in_progress")
        self.assertEqual(self.project.read_events()[-1]["event"], "stage_reenter")

    def test_unknown_stage_writes_nothing(self):
        self.init()
        before = self.state()["event_count"]
        code, _, err = self.vf("enter", "S99")
        self.assertEqual(code, 2)
        self.assertEqual(self.state()["event_count"], before)

    def test_rework_default_limit_is_advisory(self):
        self.init()
        self.vf("enter", "S04")
        for i in range(3):
            code, out, _ = self.vf("rework", "S04", "--note", f"问题{i}")
            self.assertEqual(code, 0)
            self.assertNotIn("超过默认", out)
        code, out, _ = self.vf("rework", "S04", "--note", "问题3")
        self.assertEqual(code, 0)
        self.assertIn("超过默认", out)
        code, out, _ = self.vf("rework", "S04", "--note", "问题4", "--reason", "字幕时间轴错位，需多试一轮")
        self.assertEqual(code, 0)
        self.assertIn("调整理由", out)
        self.assertEqual(self.state()["stages"]["S04"]["rework_rounds"], 5)
        self.assertIn("已返工 5 轮", (self.project.root / "00_Project" / "workflow_status.md").read_text(encoding="utf-8"))


class TestGates(Base):
    def test_pass_marks_gate_done_and_records_user_decision(self):
        self.init()
        self.vf("gate", "G01", "pass", "--comment", "选题二更好")
        s = self.state()
        self.assertEqual(s["gates"]["G01"]["decision"], "pass")
        self.assertEqual(s["stages"]["G01"]["status"], "done")
        self.assertEqual(self.project.read_events()[-1]["decided_by"], "user")

    def test_reject_keeps_gate_open_and_names_return_stage(self):
        self.init()
        code, out, _ = self.vf("gate", "G02", "reject", "--comment", "第三段事实有误",
                               "--return-to", "S03")
        self.assertEqual(code, 0)
        self.assertIn("S03", out)
        s = self.state()
        self.assertEqual(s["stages"]["G02"]["status"], "in_progress")
        self.assertEqual(s["gates"]["G02"]["history"][0]["comment"], "第三段事实有误")

    def test_gate_needs_comment_and_history_accumulates(self):
        self.init()
        code, _, err = self.vf("gate", "G01", "pass")
        self.assertEqual(code, 2)
        self.vf("gate", "G01", "revise", "--comment", "再想想")
        self.vf("gate", "G01", "pass", "--comment", "可以了")
        h = self.state()["gates"]["G01"]["history"]
        self.assertEqual([x["decision"] for x in h], ["revise", "pass"])

    def test_done_cannot_close_gate_without_user_pass(self):
        self.init()
        code, _, err = self.vf("done", "G01")
        self.assertEqual(code, 2)
        self.assertIn("人工闸门", err)
        self.assertEqual(self.state()["stages"]["G01"]["status"], "pending")
        self.vf("gate", "G01", "revise", "--comment", "再改改")
        code, _, err = self.vf("done", "G01")
        self.assertEqual(code, 2)
        self.vf("gate", "G01", "pass", "--comment", "通过")
        code, _, err = self.vf("done", "G01")
        self.assertEqual(code, 0, err)


class TestWaiting(Base):
    def test_wait_marks_stage_and_resolve_restores(self):
        self.init()
        self.vf("enter", "S01")
        self.vf("wait", "add", "请在三个创意方向里选一个")
        s = self.state()
        self.assertEqual(s["stages"]["S01"]["status"], "waiting_user")
        self.assertIn("请在三个创意方向里选一个",
                      (self.project.root / "00_Project" / "workflow_status.md").read_text(encoding="utf-8"))
        self.vf("wait", "resolve", "1")
        s = self.state()
        self.assertEqual(s["stages"]["S01"]["status"], "in_progress")
        self.assertIsNotNone(s["waiting_for_user"][0]["resolved_at"])
        code, _, err = self.vf("wait", "resolve", "不存在的事项")
        self.assertEqual(code, 2)


class TestArtifactsAndVersions(Base):
    def touch(self, rel, text="x"):
        p = self.project.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        return str(p)

    def test_artifact_requires_existing_file_and_stage(self):
        self.init()
        code, _, err = self.vf("artifact", "add", "03_Script/script_v01.md")
        self.assertEqual(code, 2)
        p = self.touch("03_Script/script_v01.md")
        code, _, err = self.vf("artifact", "add", p)
        self.assertEqual(code, 2)
        self.assertIn("--stage", err)
        code, out, _ = self.vf("artifact", "add", p, "--stage", "S04", "--role", "Writer")
        self.assertEqual(code, 0)
        a = self.state()["artifacts"]["03_Script/script_v01.md"]
        self.assertEqual((a["stage"], a["role"], a["version"], a["status"]),
                         ("S04", "Writer", "v01", "draft"))
        self.vf("artifact", "set", p, "--status", "reviewed")
        self.assertEqual(self.state()["artifacts"]["03_Script/script_v01.md"]["status"], "reviewed")
        code, out, _ = self.vf("artifact", "list")
        self.assertIn("历史版本 v01", out)

    def test_artifact_outside_project_is_rejected(self):
        self.init()
        outside = Path(self._tmp.name) / "outside.txt"
        outside.write_text("x", encoding="utf-8")
        code, _, err = self.vf("artifact", "add", str(outside), "--stage", "S04")
        self.assertEqual(code, 2)

    def test_version_new_copies_and_preserves_old(self):
        self.init()
        p = self.touch("03_Script/script_v01.md", "第一稿")
        code, out, _ = self.vf("version", "new", p, "--note", "按用户意见修改")
        self.assertEqual(code, 0)
        new = self.project.root / "03_Script" / "script_v02.md"
        self.assertEqual(new.read_text(encoding="utf-8"), "第一稿")
        self.assertEqual(Path(p).read_text(encoding="utf-8"), "第一稿")
        self.vf("version", "new", str(new), "--empty")
        self.assertTrue((self.project.root / "03_Script" / "script_v03.md").is_file())
        self.assertEqual((self.project.root / "03_Script" / "script_v03.md").read_text(encoding="utf-8"), "")

    def test_version_based_on_final_warns(self):
        self.init()
        final = self.touch("04_Directing/storyboard_final.md")
        code, out, _ = self.vf("version", "new", final)
        self.assertEqual(code, 0)
        self.assertIn("已确认", out)
        self.assertTrue((self.project.root / "04_Directing" / "storyboard_v01.md").is_file())

    def test_parse_version(self):
        self.assertEqual(parse_version("script_v02.md"), ("script", "v02", ".md"))
        self.assertEqual(parse_version("script_final.md"), ("script", "final", ".md"))
        self.assertEqual(parse_version("sources.json"), ("sources", None, ".json"))


class TestResume(Base):
    def test_state_survives_restart_and_check_passes(self):
        self.init("恢复测试", "--type", "05")
        self.vf("enter", "S02", "--task", "搜集初步资料")
        self.vf("next", "整理三个创意方向")
        self.vf("mode", "模式 B（人机交互式）")
        (self.project.root / "01_Research" / "initial_research.md").write_text("资料", encoding="utf-8")
        self.vf("artifact", "add", "01_Research/initial_research.md", "--role", "Researcher")
        # 模拟中断：丢弃内存里的对象，重新从磁盘打开
        reopened = resolve_project(str(self.project.root.name), self.root)
        code, out, _ = run("status", "--check", "--project", str(reopened.root))
        self.assertEqual(code, 0)
        for needle in ("S02 初步资料研究（进行中）", "搜集初步资料", "整理三个创意方向",
                       "模式 B（人机交互式）", "initial_research.md", "校验结果：完好"):
            self.assertIn(needle, out)

    def test_event_log_is_one_json_object_per_line(self):
        self.init()
        self.vf("enter", "S01", "--task", "带换行的任务\n第二行")
        self.vf("note", "带引号的备注 \"引号\" 和 {花括号}")
        raw = (self.project.root / "00_Project" / "event_log.jsonl").read_text(encoding="utf-8")
        lines = [ln for ln in raw.split("\n") if ln.strip()]
        records = [json.loads(ln) for ln in lines]
        self.assertEqual(len(records), self.state()["event_count"])
        self.assertEqual(records[-1]["note"], '带引号的备注 "引号" 和 {花括号}')
        self.assertEqual(len(self.project.read_events()), len(records))

    def test_check_reports_missing_file(self):
        self.init()
        p = self.project.root / "01_Research" / "initial_research.md"
        p.write_text("x", encoding="utf-8")
        self.vf("artifact", "add", str(p), "--stage", "S02")
        p.unlink()
        code, out, _ = self.vf("check")
        self.assertEqual(code, 1)
        self.assertIn("登记的文件不存在", out)

    def test_list_and_multiple_projects_need_explicit_choice(self):
        self.init("甲")
        self.init("乙")
        code, out, _ = run("list", "--root", str(self.root))
        self.assertEqual(code, 0)
        self.assertEqual(out.count("Project_"), 2)
        code, _, err = run("status", "--root", str(self.root))
        self.assertEqual(code, 2)
        self.assertIn("多个项目", err)


class TestRobustness(Base):
    """独立审查（轻量子代理）指出的场景：写入中断、状态一致性、版本回滚。"""

    def touch(self, rel, text="x"):
        p = self.project.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        return p

    def log_path(self):
        return self.project.root / "00_Project" / "event_log.jsonl"

    def test_half_written_last_log_line_does_not_break_the_project(self):
        self.init()
        before = self.state()["event_count"]
        with open(self.log_path(), "a", encoding="utf-8") as f:
            f.write('{"seq": 99, "ev')
        code, _, err = self.vf("note", "日志损坏后继续工作")
        self.assertEqual(code, 0, err)
        events = self.project.read_events()
        self.assertEqual([e["seq"] for e in events], list(range(1, before + 2)))
        code, out, _ = self.vf("check")
        self.assertEqual(code, 1)
        self.assertIn("无法解析", out)

    def test_event_logged_but_state_not_saved_is_realigned(self):
        self.init()
        s = self.state()
        n = s["event_count"]
        # 模拟：事件已追加，状态文件没来得及保存
        with open(self.log_path(), "a", encoding="utf-8") as f:
            f.write(json.dumps({"seq": n + 1, "time": "t", "event": "note"}) + "\n")
        self.assertEqual(self.project.load()["event_count"], n + 1)
        code, _, err = self.vf("note", "接着记")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.project.read_events()[-1]["seq"], n + 2)
        self.assertEqual(self.vf("check")[0], 0)

    def test_version_new_rolls_back_when_record_cannot_be_saved(self):
        self.init()
        p = self.touch("03_Script/script_v01.md", "稿")
        real_write = store_mod.write_text

        def failing_write(path, text):
            if Path(path).name == "workflow_status.md":
                raise VideoflowError("写入失败：被占用")
            real_write(path, text)

        with mock.patch("videoflow.store.write_text", side_effect=failing_write):
            code, _, err = self.vf("version", "new", str(p))
        self.assertEqual(code, 2)
        self.assertIn("状态页写入失败", err)
        self.assertFalse((self.project.root / "03_Script" / "script_v02.md").exists())
        self.assertEqual(Path(p).read_text(encoding="utf-8"), "稿")

    def test_rework_status_survives_wait_roundtrip_and_matching_is_exact(self):
        self.init()
        self.vf("enter", "S04")
        self.vf("rework", "S04", "--note", "开头不吸引人", "--by", "Critic")
        self.vf("wait", "add", "请确认第 1 版第 11 行的数字")
        self.vf("wait", "add", "请确认整体口吻")
        self.assertEqual(self.state()["stages"]["S04"]["status"], "waiting_user")
        code, _, err = self.vf("wait", "resolve", "1 行")  # 子串不应命中
        self.assertEqual(code, 2)
        code, _, err = self.vf("wait", "resolve", " ")
        self.assertEqual(code, 2)
        code, _, err = self.vf("done", "S04")  # 还有两项没解决，不能完成
        self.assertEqual(code, 2)
        self.assertEqual(self.state()["stages"]["S04"]["status"], "waiting_user")
        self.vf("wait", "resolve", "1")
        self.assertEqual(self.state()["stages"]["S04"]["status"], "waiting_user")
        self.vf("wait", "resolve", "请确认整体口吻")
        self.assertEqual(self.state()["stages"]["S04"]["status"], "rework")
        self.vf("wait", "add", "又一个待确认项")
        code, out, _ = self.vf("done", "S04", "--force")
        self.assertEqual(code, 0)
        self.assertIn("一起关闭", out)

    def test_duplicate_artifact_registration_keeps_reviewed_status(self):
        self.init()
        p = self.touch("03_Script/script_v01.md")
        self.vf("artifact", "add", str(p), "--stage", "S04", "--role", "Writer", "--status", "reviewed")
        self.vf("artifact", "add", str(p))
        a = self.state()["artifacts"]["03_Script/script_v01.md"]
        self.assertEqual((a["status"], a["stage"], a["role"]), ("reviewed", "S04", "Writer"))
        self.vf("artifact", "add", str(p), "--status", "final")
        self.assertEqual(self.state()["artifacts"]["03_Script/script_v01.md"]["status"], "final")

    def test_status_page_lists_gate_decisions_and_status_command_is_always_fresh(self):
        self.init()
        self.vf("gate", "G01", "revise", "--comment", "方向太泛")
        page = (self.project.root / "00_Project" / "workflow_status.md").read_text(encoding="utf-8")
        self.assertIn("G01 Human Gate 01", page)
        self.assertIn("需修改", page)
        self.assertIn("方向太泛", page)
        # 状态页文件被别的程序改成过期内容：status 命令仍按状态文件现场生成，不会显示过期内容
        (self.project.root / "00_Project" / "workflow_status.md").write_text("过期内容", encoding="utf-8")
        code, out, _ = self.vf("status")
        self.assertEqual(code, 0)
        self.assertIn("## 1. 当前阶段", out)
        self.assertNotIn("过期内容", out)
        code, out, _ = self.vf("check")
        self.assertEqual(code, 1)
        self.assertIn("不同步", out)
        self.assertEqual(self.vf("sync")[0], 0)
        self.assertEqual(self.vf("check")[0], 0)

    def test_sync_regenerates_a_missing_status_page(self):
        self.init()
        with mock.patch.object(Project, "integrity", return_value=["缺少 workflow_status.md，运行 sync 重新生成"]):
            code, out, _ = self.vf("sync")
        self.assertEqual(code, 0)
        self.assertIn("修复了", out)

    def test_check_detects_stale_status_page_and_sync_fixes_it(self):
        self.init()
        status_md = self.project.root / "00_Project" / "workflow_status.md"
        status_md.write_text("过期内容", encoding="utf-8")
        code, out, _ = self.vf("check")
        self.assertEqual(code, 1)
        self.assertIn("不同步", out)
        self.assertEqual(self.vf("sync")[0], 0)
        self.assertEqual(self.vf("check")[0], 0)
        self.assertIn("当前阶段", status_md.read_text(encoding="utf-8"))

    def test_version_family_ignores_case_on_windows(self):
        self.init()
        self.touch("04_Directing/StoryBoard_V02.md")
        code, out, _ = self.vf("version", "new", "04_Directing/storyboard_v02.md")
        self.assertEqual(code, 0)
        self.assertTrue((self.project.root / "04_Directing" / "storyboard_v03.md").is_file())

    def test_version_scan_ignores_extension_case(self):
        self.init()
        self.touch("09_Final/film_v01.MP4", "a")
        p = self.touch("09_Final/film_final.mp4", "b")
        code, out, err = self.vf("version", "new", str(p))
        self.assertEqual(code, 0, err)
        self.assertIn("film_v02.mp4", out)

    def test_oserror_reports_cleanly_with_exit_code_3(self):
        # 系统层面的错误（例如磁盘已满）应给出简短说明，而不是一大段内部堆栈
        with mock.patch("videoflow.cli.Project.create", side_effect=OSError(28, "磁盘已满")):
            code, out, err = run("init", "x", "--root", str(self.root))
        self.assertEqual(code, 3)
        self.assertIn("系统错误", err)
        self.assertNotIn("Traceback", err)


class TestBrief(Base):
    def test_brief_shows_stage_spec_waiting_and_next_step(self):
        self.init()
        self.vf("enter", "S03", "--task", "专业内容研究")
        self.vf("wait", "add", "两个关联创意需要你判断")
        self.vf("next", "写研究档案六部分")
        code, out, _ = self.vf("brief")
        self.assertEqual(code, 0)
        for needle in ("当前阶段：S03 深入资料研究",
                       "阶段规程：specs/S03_deep_research.md",
                       "产物目录：01_Research",
                       "[1] 两个关联创意需要你判断",
                       "下一步计划：写研究档案六部分",
                       "最近事件"):
            self.assertIn(needle, out)

    def test_brief_marks_gate_as_user_only(self):
        self.init()
        self.vf("enter", "G02")
        code, out, _ = self.vf("brief")
        self.assertEqual(code, 0)
        self.assertIn("人工闸门", out)
        self.assertIn("specs/G02_script_review.md", out)

    def test_brief_before_any_stage(self):
        self.init()
        code, out, _ = self.vf("brief")
        self.assertEqual(code, 0)
        self.assertIn("未开始", out)


class TestCatalog(unittest.TestCase):
    def test_version_flag_and_stage_catalog(self):
        with redirect_stdout(io.StringIO()) as out:
            with self.assertRaises(SystemExit):
                main(["--version"])
        self.assertIn(__version__, out.getvalue())
        code, out, _ = run("stages")
        self.assertEqual(code, 0)
        self.assertEqual(out.count("人工闸门"), 3)
        self.assertEqual(out.count("工作阶段"), len(STAGE_IDS) - 3)


if __name__ == "__main__":
    unittest.main()
