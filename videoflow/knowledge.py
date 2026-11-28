"""知识层：十种类型档案、五个引擎、七个角色的加载与校验。

档案内容来自 `docs/planning/项目记录.md`，本模块只负责读取和检查，不改写内容。
"""

import json
from pathlib import Path

from .stages import VIDEO_TYPES

ROOT = Path(__file__).resolve().parent.parent
TYPE_DIR = ROOT / "types"
ENGINE_DIR = ROOT / "engines"
ROLE_DIR = ROOT / "roles"

ENGINE_IDS = ("hook", "knowledge", "emotion", "visual", "quality")
ROLE_IDS = ("researcher", "strategist", "writer", "director", "producer", "editor", "critic")
STATUSES = ("transcribed", "draft_pending_confirmation")
GATE_DRAFT_MARK = "（待确认草稿）"

TYPE_REQUIRED = (
    "id", "name", "status", "source", "main_content", "positioning", "structure",
    "hook_tactics", "examples", "depth_temperature_height", "tips", "agent_duties",
    "research", "engines", "gaps",
)
ENGINE_REQUIRED = (
    "id", "name", "name_zh", "goal", "responsibility", "modes", "principles",
    "answers", "related_stages", "status", "source",
)

ROLE_DUTIES = {
    "researcher": "资料检索、事实核查、来源管理。",
    "strategist": "选题分析、受众定位、内容角度。",
    "writer": "脚本与叙事。",
    "director": "分镜、视觉风格、镜头语言。",
    "producer": "模型选择、生成任务调度。",
    "editor": "剪辑、配音、字幕。",
    "critic": "质量检查，专门寻找其他 Agent 的问题。",
}


class KnowledgeError(Exception):
    """档案缺失或格式不对。"""


def _load_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        raise KnowledgeError(f"档案不存在：{path}")
    except ValueError as e:
        raise KnowledgeError(f"JSON 无法解析：{path}（{e}）")


def type_path(type_id, root=ROOT):
    return root / "types" / f"type_{type_id}.json"


def load_type(type_id, root=ROOT):
    return _load_json(type_path(type_id, root))


def list_types(root=ROOT):
    return [load_type(code, root) for code, _ in VIDEO_TYPES if type_path(code, root).is_file()]


def load_engine(engine_id, root=ROOT):
    return _load_json(root / "engines" / f"{engine_id}.json")


def list_engines(root=ROOT):
    return [load_engine(eid, root) for eid in ENGINE_IDS if (root / "engines" / f"{eid}.json").is_file()]


def role_path(role_id, root=ROOT):
    return root / "roles" / f"{role_id}.md"


def read_role(role_id, root=ROOT):
    path = role_path(role_id, root)
    if not path.is_file():
        raise KnowledgeError(f"角色档案不存在：{path}")
    return path.read_text(encoding="utf-8")


# ---------------- 校验 ----------------


def _missing(record, fields):
    return [f for f in fields if f not in record]


def _check_type(profile, path, problems):
    name = path.name
    for field in _missing(profile, TYPE_REQUIRED):
        problems.append(f"{name}：缺少字段 {field}")
    if profile.get("status") not in STATUSES:
        problems.append(f"{name}：status 只能是 {' / '.join(STATUSES)}")
    if not isinstance(profile.get("structure"), list) or not profile.get("structure"):
        problems.append(f"{name}：structure 必须是非空数组")
    for field in ("hook_tactics", "tips", "agent_duties"):
        if not isinstance(profile.get(field), list) or not profile.get(field):
            problems.append(f"{name}：{field} 必须是非空数组")
    dth = profile.get("depth_temperature_height") or {}
    for key in ("depth", "temperature", "height"):
        if not (dth.get(key) or "").strip():
            problems.append(f"{name}：depth_temperature_height.{key} 不能为空")
    research = profile.get("research") or {}
    for key in ("sources", "focus"):
        if not isinstance(research.get(key), list) or not research.get(key):
            problems.append(f"{name}：research.{key} 必须是非空数组")
    if not isinstance(profile.get("source"), list) or not profile.get("source"):
        problems.append(f"{name}：source 必须是非空数组")
    engines = profile.get("engines") or {}
    high = engines.get("high_weight")
    if high is not None:
        if not isinstance(high, list) or any(e not in ENGINE_IDS for e in high):
            problems.append(f"{name}：engines.high_weight 只能填 {ENGINE_IDS} 里的项，或 null")
        if not (engines.get("basis") or "").strip():
            problems.append(f"{name}：给了 high_weight 就必须写 engines.basis")
    if not (engines.get("basis") or "").strip():
        problems.append(f"{name}：engines.basis 不能为空（没有依据就写“原文未给出”）")

    text = json.dumps(profile, ensure_ascii=False)
    has_draft = GATE_DRAFT_MARK in text
    if has_draft and profile.get("status") != "draft_pending_confirmation":
        problems.append(f"{name}：有草稿内容，status 必须是 draft_pending_confirmation")
    if profile.get("status") == "draft_pending_confirmation":
        if not has_draft:
            problems.append(f"{name}：标为草稿，但正文里找不到「{GATE_DRAFT_MARK}」标记")
        if not profile.get("gaps"):
            problems.append(f"{name}：标为草稿，gaps 必须逐条写明缺什么、依据是什么")
    if not isinstance(profile.get("gaps"), list):
        problems.append(f"{name}：gaps 必须是数组（没有缺口就写空数组）")


def _check_engine(record, path, problems):
    name = path.name
    for field in _missing(record, ENGINE_REQUIRED):
        problems.append(f"{name}：缺少字段 {field}")
    if record.get("id") != path.stem:
        problems.append(f"{name}：id 应等于文件名 {path.stem}")
    for field in ("modes", "principles", "source"):
        if not isinstance(record.get(field), list) or not record.get(field):
            problems.append(f"{name}：{field} 必须是非空数组")
    for field in ("goal", "responsibility", "answers", "name_zh"):
        if not (record.get(field) or "").strip():
            problems.append(f"{name}：{field} 不能为空")
    stages = record.get("related_stages") or {}
    if not isinstance(stages, dict) or "stages" not in stages or not (stages.get("basis") or "").strip():
        problems.append(f"{name}：related_stages 需要 stages 数组和 basis 说明")


DEPRECATED_NAMES = ("final_script.md", "storyboard.md", "script_draft.md")


def _check_role(role_id, root, problems):
    path = role_path(role_id, root)
    if not path.is_file():
        problems.append(f"缺少角色档案：{path.name}")
        return
    text = path.read_text(encoding="utf-8")
    if "## 职责" not in text:
        problems.append(f"{path.name}：缺少「## 职责」小节")
    duty = ROLE_DUTIES[role_id]
    if duty not in text:
        problems.append(f"{path.name}：职责原文没有逐字出现（应为「{duty}」）")
    if "工程补充" not in text:
        problems.append(f"{path.name}：工程补充的内容必须标注「工程补充」")
    for section in ("## 主责阶段", "## 主要输入", "## 主要产出", "## 自检清单"):
        if section not in text:
            problems.append(f"{path.name}：缺少「{section}」小节")
    for bad in DEPRECATED_NAMES:
        if bad in text:
            problems.append(f"{path.name}：文件命名不符合统一方案，{bad} 应改为 "
                            "script_v01.md / script_final.md / storyboard_final.md")


def check_all(root=ROOT):
    """检查整个知识层。返回问题列表；空列表表示完好。"""
    problems = []
    expected_types = dict(VIDEO_TYPES)
    for code, expected_name in VIDEO_TYPES:
        path = type_path(code, root)
        if not path.is_file():
            problems.append(f"缺少类型档案：types/type_{code}.json")
            continue
        profile = _load_json(path)
        _check_type(profile, path, problems)
        if profile.get("id") != code:
            problems.append(f"{path.name}：id 应为 {code}")
        if profile.get("name") != expected_name:
            problems.append(f"{path.name}：name 应为「{expected_name}」")
    for path in sorted((root / "types").glob("type_*.json")):
        code = path.stem.replace("type_", "")
        if code not in expected_types:
            problems.append(f"{path.name}：编号 {code} 不在十种类型里")
    for path in sorted((root / "types").glob("*.json")):
        if not path.stem.startswith("type_"):
            problems.append(f"{path.name}：types 目录下只放 type_NN.json")
    for eid in ENGINE_IDS:
        path = root / "engines" / f"{eid}.json"
        if not path.is_file():
            problems.append(f"缺少引擎档案：engines/{eid}.json")
            continue
        _check_engine(_load_json(path), path, problems)
    for rid in ROLE_IDS:
        _check_role(rid, root, problems)
    return problems


def summary(root=ROOT):
    """给状态展示用的一行概况。"""
    types = list_types(root)
    draft = [t["id"] for t in types if t.get("status") == "draft_pending_confirmation"]
    return {
        "types": len(types),
        "types_draft": draft,
        "engines": len(list_engines(root)),
        "roles": sum(1 for r in ROLE_IDS if role_path(r, root).is_file()),
    }
