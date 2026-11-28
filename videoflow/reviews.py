"""与用户人工闸门分离的 Critic 内部审核记录。"""

import hashlib
import json
from pathlib import Path

from .store import VideoflowError, dump, now, write_text

REVIEW_FILE = "00_Project/internal_reviews.json"
REVIEW_GATES = ("G01", "G02")
DECISIONS = ("pass", "fail", "blocked")


def _digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def load_reviews(project):
    path = project.root / REVIEW_FILE
    if not path.exists():
        return {"schema_version": 1, "reviews": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise VideoflowError(f"内部审核记录无法读取：{path}（{exc}）") from None
    if data.get("schema_version") != 1 or not isinstance(data.get("reviews"), list):
        raise VideoflowError("内部审核记录格式错误")
    return data


def add_review(project, gate, artifact, decision, reviewer, issues=None, note=None):
    gate = (gate or "").upper()
    if gate not in REVIEW_GATES:
        raise VideoflowError(f"内部审核只支持：{', '.join(REVIEW_GATES)}")
    if decision not in DECISIONS:
        raise VideoflowError(f"审核结论必须是：{', '.join(DECISIONS)}")
    if not reviewer or not reviewer.strip():
        raise VideoflowError("必须提供审核者名称（--reviewer）")
    rel = project.rel(artifact)
    target = project.abs(rel)
    if not target.is_file():
        raise VideoflowError(f"审核目标文件不存在：{rel}")
    allowed = ("01_Research/", "02_Creative/") if gate == "G01" else ("03_Script/",)
    if not rel.startswith(allowed):
        raise VideoflowError(f"{gate} 审核目标必须位于：{' 或 '.join(allowed)}")
    issues = [x.strip() for x in (issues or []) if x.strip()]
    if decision != "pass" and not issues and not note:
        raise VideoflowError("审核未通过时必须提供 --issue 或 --note，说明阻塞原因")
    data = load_reviews(project)
    previous = [r for r in data["reviews"] if r["gate"] == gate]
    record = {
        "id": len(data["reviews"]) + 1,
        "gate": gate,
        "reviewer": reviewer.strip(),
        "decision": decision,
        "artifact": rel,
        "artifact_sha256": _digest(target),
        "issues": issues,
        "note": note,
        "revision_round": len(previous) + 1,
        "reviewed_at": now(),
    }
    data["reviews"].append(record)
    write_text(project.root / REVIEW_FILE, dump(data))
    return record


def latest_review(project, gate):
    data = load_reviews(project)
    matches = [r for r in data["reviews"] if r["gate"] == gate]
    if not matches:
        return None, "尚无内部审核记录"
    record = matches[-1]
    target = project.abs(record["artifact"])
    if not target.is_file():
        return record, f"审核目标文件已不存在：{record['artifact']}"
    if _digest(target) != record["artifact_sha256"]:
        return record, f"审核目标已变化，旧审核自动失效：{record['artifact']}"
    if record["decision"] != "pass":
        return record, f"最近审核结论为 {record['decision']}，不能放行"
    return record, None
