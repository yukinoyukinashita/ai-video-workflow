"""项目文件、状态记录与事件日志。"""

import json
import os
import re
from datetime import datetime
from pathlib import Path

from .stages import GATE_IDS, STAGE_BY_ID, STAGE_INDEX, STAGES, STATUS_LABELS

STATE_SCHEMA = 1
STATE_FILE = "00_Project/workflow_state.json"
EVENT_FILE = "00_Project/event_log.jsonl"
STATUS_FILE = "00_Project/workflow_status.md"
CONFIG_FILE = "00_Project/project_config.json"
INFO_FILE = "00_Project/project_info.md"

# 项目目录模板：记录 010 · 10.2，加上技术方案 A9、A10 确认的补充。
# Agent 可以按视频类型增加子目录，但不改变这些主目录的含义。
DIRECTORIES = (
    "00_Project",
    "01_Research/user_materials",
    "02_Creative",
    "03_Script",
    "04_Directing/visual_references",
    "05_Assets/images",
    "05_Assets/videos",
    "05_Assets/audio",
    "05_Assets/music",
    "05_Assets/subtitles",
    "05_Assets/generated_assets",
    "06_Production/prompts",
    "06_Production/generated_clips",
    "06_Production/intermediate_files",
    "06_Production/production_logs",
    "07_PostProduction/editing_project",
    "07_PostProduction/audio_processing",
    "07_PostProduction/subtitles",
    "07_PostProduction/render_intermediate",
    "08_Quality_Check",
    "09_Final",
)

ARTIFACT_STATUSES = ("draft", "reviewed", "final")
NETWORK_MODES = ("domestic", "international", "both", "unknown")
GATE_DECISIONS = ("pass", "revise", "reject")

_FORBIDDEN = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
_VERSION_RE = re.compile(r"^(?P<base>.+?)_(?P<ver>v\d{2,}|final)(?P<ext>\.[^.]+)$", re.IGNORECASE)


class VideoflowError(Exception):
    """面向使用者的错误。命令遇到它时不写入任何东西。"""


def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2)


def dump_line(obj):
    """单行 JSON。事件日志每条记录占一行，所以不能用带缩进的格式。"""
    return json.dumps(obj, ensure_ascii=False)


def write_text(path, text):
    """先写临时文件再替换，避免留下写了一半的文件。临时文件名带进程号，互不覆盖。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    try:
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        os.replace(tmp, path)
    except OSError as e:
        raise VideoflowError(f"写入失败：{path}（{e.strerror or e}）") from None


_NAME_LIMIT = 60


def sanitize_name(name):
    cleaned = _FORBIDDEN.sub("_", name).strip(" ._")[:_NAME_LIMIT].rstrip(" ._")
    if not cleaned:
        raise VideoflowError("项目名称不能为空，也不能只由非法字符组成")
    return cleaned


def parse_version(filename):
    """把 `script_v02.md` 解析成 ("script", "v02", ".md")；`script_final.md` 解析成 ("script", "final", ".md")。

    没有版本标记的文件返回 ("script", None, ".md")。Windows 文件名不分大小写，所以版本标记按不分大小写识别，
    并统一成小写返回。
    """
    m = _VERSION_RE.match(filename)
    if not m:
        p = Path(filename)
        return p.stem.lower(), None, p.suffix
    return m.group("base").lower(), m.group("ver").lower(), m.group("ext")


def version_label(version):
    if version is None:
        return "未标版本"
    return "已确认" if version == "final" else f"历史版本 {version}"


def _sid_title(sid):
    if not sid:
        return "-"
    return f"{sid} {STAGE_BY_ID[sid].title}" if sid in STAGE_BY_ID else sid


def stage_label(sid):
    """对外使用的阶段名称，如“S04 脚本创作”。"""
    return _sid_title(sid)


def _stage_order(sid):
    """按阶段目录排序。旧项目迁移时新阶段键追加在字典末尾，展示不能按插入顺序。"""
    return STAGE_INDEX.get(sid, len(STAGE_INDEX))


def describe_event(e):
    """把一条事件写成一句话，供状态页的“最近事件”使用。"""
    kind = e.get("event")
    note = e.get("note")
    if kind == "stage_enter":
        return f"进入 {_sid_title(e.get('stage'))}"
    if kind == "stage_reenter":
        return f"重新进入 {_sid_title(e.get('stage'))}" + (f"（{e.get('reason')}）" if e.get("reason") else "")
    if kind == "stage_return":
        why = f"（{e['reason']}）" if e.get("reason") else "（未填写原因）"
        return f"从 {_sid_title(e.get('from_stage'))} 返回 {_sid_title(e.get('stage'))}{why}"
    if kind == "stage_done":
        return f"{_sid_title(e.get('stage'))} 完成" + (f"：{note}" if note else "")
    if kind == "rework":
        return (f"{_sid_title(e.get('stage'))} 第 {e.get('round')} 轮返工（{e.get('by')}）"
                + (f"：{note}" if note else "")
                + (f"（调整理由：{e.get('reason')}）" if e.get("reason") else ""))
    if kind == "gate_decided":
        label = {"pass": "通过", "revise": "需修改", "reject": "否决"}.get(e.get("decision"), e.get("decision"))
        return f"{_sid_title(e.get('stage'))}：{label}（用户决定）。意见：{e.get('comment')}"
    if kind == "waiting_for_user":
        return f"等待用户确认：{note}"
    if kind == "waiting_resolved":
        return f"用户已确认：{note}"
    if kind == "artifact_added":
        return f"登记产物 {e.get('path')}（{e.get('stage')}，{e.get('role')}）"
    if kind == "artifact_status":
        return f"{e.get('path')}：{e.get('old_status')} → {e.get('status')}"
    if kind == "version_created":
        return f"基于 {e.get('based_on')} 创建新版本 {e.get('path')}" + (f"：{note}" if note else "")
    if kind == "next_step":
        return f"下一步计划：{note}"
    if kind == "production_mode":
        return f"生产模式：{note}"
    if kind == "task":
        return f"{_sid_title(e.get('stage'))} 正在执行：{note}"
    return f"{kind}" + (f"：{note}" if note else "")


def new_state(project_id, name, video_type):
    return {
        "schema_version": STATE_SCHEMA,
        "project_id": project_id,
        "name": name,
        "video_type": video_type,
        "created_at": now(),
        "updated_at": now(),
        "current_stage": None,
        "stages": {
            s.id: {
                "status": "pending",
                "task": None,
                "visits": 0,
                "entered_at": None,
                "done_at": None,
                "done_count": 0,
                "rework_rounds": 0,
            }
            for s in STAGES
        },
        "gates": {
            gid: {"decision": None, "decided_at": None, "comment": None, "history": []}
            for gid in GATE_IDS
        },
        "waiting_for_user": [],
        "next_step": None,
        "production_mode": None,
        "artifacts": {},
        "event_count": 0,
    }


class Project:
    """一个视频项目目录。"""

    def __init__(self, root):
        self.root = Path(root)
        self.bad_event_lines = []

    # ---------- 路径 ----------

    @property
    def state_path(self):
        return self.root / STATE_FILE

    @property
    def event_path(self):
        return self.root / EVENT_FILE

    @property
    def status_path(self):
        return self.root / STATUS_FILE

    def rel(self, path):
        """把项目内或外的路径规范成项目相对路径（posix 风格）。"""
        p = Path(path)
        if not p.is_absolute():
            p = self.root / p
        try:
            rel = p.resolve().relative_to(self.root.resolve())
        except ValueError:
            raise VideoflowError(f"文件不在项目目录内：{path}")
        return rel.as_posix()

    def abs(self, rel):
        return self.root / rel

    # ---------- 创建与打开 ----------

    @classmethod
    def create(cls, root, name, video_type, network_mode):
        root = Path(root)
        if root.exists() and any(root.iterdir()):
            raise VideoflowError(f"目录已存在且不为空：{root}")
        project = cls(root)
        for d in DIRECTORIES:
            (root / d).mkdir(parents=True, exist_ok=True)
        state = new_state(root.name, name, video_type)
        project.save(state)
        write_text(root / CONFIG_FILE, dump({
            "network_mode": network_mode,
            "billing_policy": {
                "default": "free_first",
                "paid_requires": "explicit_user_consent",
            },
            "tool_registry": {},
            "runtime": {
                "interface": "workbuddy_conversation",
                "external_ui": False,
            },
        }))
        write_text(root / INFO_FILE, project.render_info(state))
        project.log(state, "project_created", video_type=video_type, network_mode=network_mode)
        project.save(state)
        return project

    @classmethod
    def open(cls, path):
        project = cls(path)
        if not project.state_path.is_file():
            raise VideoflowError(f"不是 videoflow 项目（缺少 {STATE_FILE}）：{path}")
        return project

    # ---------- 读写 ----------

    def load(self):
        try:
            with open(self.state_path, encoding="utf-8") as f:
                state = json.load(f)
        except (OSError, ValueError) as e:
            raise VideoflowError(f"状态文件无法读取：{self.state_path}（{e}）")
        # 事件日志是事实来源：日志已落盘但状态文件没来得及保存时，这里把计数对齐，项目就能继续工作。
        events = self.read_events()
        if events and events[-1]["seq"] != state.get("event_count"):
            state["event_count"] = events[-1]["seq"]
        # 向后兼容：阶段目录后来新增的阶段（如 S06R），旧项目状态里没有对应键，
        # 这里按待执行补齐，旧项目即可进入新阶段而不破坏已有记录。
        stages = state.setdefault("stages", {})
        for s in STAGES:
            if s.id not in stages:
                stages[s.id] = {
                    "status": "pending",
                    "task": None,
                    "visits": 0,
                    "entered_at": None,
                    "done_at": None,
                    "done_count": 0,
                    "rework_rounds": 0,
                }
        return state

    def save(self, state):
        """先在内存里把两份内容都准备好，再依次落盘：状态文件，然后状态页。"""
        state["updated_at"] = now()
        page = self.render_status(state)
        write_text(self.state_path, dump(state))
        try:
            write_text(self.status_path, page)
        except VideoflowError:
            raise VideoflowError("状态页写入失败。事件和状态文件已保存，状态页未更新；"
                                 "稍后运行 sync 重新生成。") from None

    def log(self, state, event, **fields):
        """向事件日志追加一条记录。只追加，不改写。调用方之后仍需 save()。

        序号取日志里最后一条加一，而不是取状态文件里的计数，这样即使上一次保存中断也不会重号。
        """
        events = self.read_events()
        seq = (events[-1]["seq"] if events else 0) + 1
        record = {"seq": seq, "time": now(), "event": event}
        record.update(fields)
        try:
            # 上一次写入中断时日志末尾可能没有换行，先补上，保证新记录独占一行。
            needs_newline = False
            if self.event_path.is_file():
                with open(self.event_path, "rb") as f:
                    f.seek(-1, os.SEEK_END)
                    needs_newline = f.read(1) != b"\n"
            with open(self.event_path, "a", encoding="utf-8", newline="\n") as f:
                if needs_newline:
                    f.write("\n")
                f.write(dump_line(record) + "\n")
        except OSError as e:
            raise VideoflowError(f"事件日志写入失败：{self.event_path}（{e.strerror or e}）") from None
        state["event_count"] = seq
        return record

    def read_events(self, limit=None):
        """读取事件日志。无法解析的行跳过并记下行号，日志末尾有半行损坏时项目仍然可以工作。"""
        self.bad_event_lines = []
        if not self.event_path.is_file():
            return []
        events = []
        with open(self.event_path, encoding="utf-8") as f:
            for lineno, line in enumerate(f, 1):
                line = line.strip()
                if not line:
                    continue
                try:
                    events.append(json.loads(line))
                except ValueError:
                    self.bad_event_lines.append(lineno)
        return events[-limit:] if limit else events

    # ---------- 展示 ----------

    def render_info(self, state):
        return (
            f"# 项目信息：{state['name']}\n"
            "\n"
            f"- 项目编号：`{state['project_id']}`\n"
            f"- 视频类型：{state['video_type'] or '未指定'}\n"
            f"- 创建时间：{state['created_at']}\n"
            "\n"
            "目录含义见策划记录 010 的 10.2。工作流状态见同目录的 `workflow_status.md`，"
            "程序读取的状态在 `workflow_state.json`，只追加的事件日志在 `event_log.jsonl`。\n"
        )

    @staticmethod
    def _stage_line(sid, st):
        return f"{sid} {STAGE_BY_ID[sid].title}（{STATUS_LABELS[st['status']]}）"

    def render_status(self, s):
        stages = s["stages"]
        L = [f"# 工作流状态：{s['name']}", ""]
        L += [
            f"- 项目编号：`{s['project_id']}`",
            f"- 视频类型：{s['video_type'] or '未指定'}",
            f"- 更新时间：{s['updated_at']}",
            "",
            "## 1. 当前阶段",
        ]
        cur = s["current_stage"]
        L.append(self._stage_line(cur, stages[cur]) if cur else "未开始")
        L += ["", "## 2. 已完成的阶段"]
        done = sorted((sid for sid in stages if stages[sid]["status"] == "done"), key=_stage_order)
        L += [f"- {self._stage_line(sid, stages[sid])}" for sid in done] if done else ["（暂无）"]
        L += ["", "## 3. 正在执行的任务"]
        active = sorted((sid for sid in stages if stages[sid]["status"] in ("in_progress", "rework", "waiting_user")),
                        key=_stage_order)
        if active:
            for sid in active:
                st = stages[sid]
                line = f"- {self._stage_line(sid, st)}"
                if st.get("task"):
                    line += f"：{st['task']}"
                if st["rework_rounds"]:
                    line += f"（已返工 {st['rework_rounds']} 轮）"
                L.append(line)
        else:
            L.append("（暂无）")
        L += ["", "## 4. 尚未完成的任务"]
        todo = sorted((sid for sid in stages if stages[sid]["status"] == "pending"), key=_stage_order)
        L += [f"- {self._stage_line(sid, stages[sid])}" for sid in todo] if todo else ["（暂无）"]
        L += ["", "## 5. 等待创作者确认的事项"]
        waiting = [w for w in s["waiting_for_user"] if not w["resolved_at"]]
        if waiting:
            L += [f"- [{w['id']}] {w['text']}（{_sid_title(w['stage'])}，{w['added_at']}）" for w in waiting]
        else:
            L.append("（暂无）")
        L += ["", "人工闸门结论："]
        decided = [(gid, g) for gid, g in s["gates"].items() if g["decision"]]
        L += ([f"- {self._stage_line(gid, stages[gid])}：{describe_event({'event': 'gate_decided', 'stage': gid, **g})}"
               for gid, g in decided] if decided else ["（还没有任何闸门作出结论）"])
        L += ["", "## 6. 已产生的主要文件"]
        arts = s["artifacts"]
        if arts:
            L += ["| 文件 | 阶段 | 角色 | 版本 | 状态 |", "| --- | --- | --- | --- | --- |"]
            for path, a in sorted(arts.items()):
                L.append(f"| `{path}` | {a['stage'] or '-'} | {a['role'] or '-'} | "
                         f"{version_label(a['version'])} | {a['status']} |")
        else:
            L.append("（暂无）")
        L += ["", "## 7. 下一步执行计划", s["next_step"] or "（未填写）"]
        L += ["", "## 8. 当前使用的生产模式", s["production_mode"] or "（未指定）"]
        L += ["", "## 最近事件"]
        recent = self.read_events(5)
        L += [f"- {e['time'][11:19]} #{e['seq']} {describe_event(e)}" for e in recent] or ["（暂无）"]
        L.append("")
        return "\n".join(L)

    # ---------- 校验 ----------

    def integrity(self, s):
        """返回发现的问题列表；空列表表示完好。只检查，不修改。"""
        problems = []
        for d in DIRECTORIES:
            if not (self.root / d).is_dir():
                problems.append(f"缺少目录：{d}")
        for path in s["artifacts"]:
            if not self.abs(path).exists():
                problems.append(f"登记的文件不存在：{path}")
        try:
            events = self.read_events()
        except (OSError, ValueError):
            events = None
            problems.append(f"事件日志无法读取：{self.event_path}")
        if events is not None:
            if self.bad_event_lines:
                shown = "、".join(str(n) for n in self.bad_event_lines[:10])
                problems.append(f"事件日志有 {len(self.bad_event_lines)} 行无法解析，已跳过（行号：{shown}）")
            if len(events) != s["event_count"]:
                problems.append(f"事件日志可读 {len(events)} 条，状态记录的序号是 {s['event_count']}")
        if not self.status_path.is_file():
            problems.append("缺少 workflow_status.md，运行 sync 重新生成")
        elif events is not None:
            with open(self.status_path, encoding="utf-8") as f:
                on_disk = f.read()
            if on_disk != self.render_status(s):
                problems.append("状态页与状态文件不同步，运行 sync 重新生成")
        leftovers = sorted(p.name for p in (self.root / "00_Project").glob("*.tmp"))
        if leftovers:
            problems.append(f"有写入中断留下的临时文件：{'、'.join(leftovers)}")
        return problems


def default_projects_root():
    return Path(__file__).resolve().parent.parent / "VideoProjects"


def list_projects(root):
    root = Path(root)
    if not root.is_dir():
        return []
    found = []
    for child in sorted(root.iterdir()):
        if child.is_dir() and (child / STATE_FILE).is_file():
            found.append(Project.open(child))
    return found


def resolve_project(arg, root):
    """定位项目：给了名称或路径就用它；没给且只有一个项目时就用那一个。"""
    if arg:
        p = Path(arg)
        if not p.is_absolute():
            cand = Path(root) / arg
            p = cand if cand.exists() else Path(arg)
        return Project.open(p)
    projects = list_projects(root)
    if len(projects) == 1:
        return projects[0]
    if not projects:
        raise VideoflowError(f"没有找到任何项目（目录：{root}）。先用 init 新建一个。")
    names = "、".join(p.root.name for p in projects)
    raise VideoflowError(f"有多个项目，请用 --project 指定：{names}")


def next_free_project_dir(root, name):
    existing = [p for p in Path(root).glob("Project_*") if p.is_dir()] if Path(root).is_dir() else []
    nums = []
    for p in existing:
        m = re.match(r"Project_(\d+)_", p.name)
        if m:
            nums.append(int(m.group(1)))
    return Path(root) / f"Project_{(max(nums) + 1) if nums else 1:03d}_{name}"
