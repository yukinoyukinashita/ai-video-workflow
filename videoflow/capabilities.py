"""工作流安装级能力注册表：只管理元数据，不执行外部服务调用。"""

import json
import re
from pathlib import Path

from .store import VideoflowError, dump, now, write_text

REGISTRY_PATH = Path(__file__).resolve().parent.parent / "capabilities" / "registry.json"
VALID_STATUSES = ("pending", "ready", "unavailable", "degraded")
CAPABILITY_ID = re.compile(r"^[a-z][a-z0-9_]{1,63}$")
SECRET_HINTS = ("api_key", "apikey", "token", "password", "secret", "credential")


def default_registry():
    return {
        "schema_version": 1,
        "initialized": False,
        "updated_at": None,
        "platform": {
            "agent_host": None,
            "workspace_access": "unknown",
            "terminal_access": "unknown",
            "network_access": "unknown",
        },
        "capabilities": [],
        "selected_production_routes": [],
        "notes": [
            "Only mark a capability ready after a real verification test.",
            "Never store API keys, OAuth tokens, passwords, or other secrets here.",
        ],
    }


def _contains_secret_key(value, path=""):
    if isinstance(value, dict):
        for key, child in value.items():
            key_lower = str(key).lower()
            if any(hint in key_lower for hint in SECRET_HINTS):
                return f"{path}.{key}".strip(".")
            found = _contains_secret_key(child, f"{path}.{key}".strip("."))
            if found:
                return found
    elif isinstance(value, list):
        for index, child in enumerate(value):
            found = _contains_secret_key(child, f"{path}[{index}]")
            if found:
                return found
    return None


def validate_registry(data):
    if not isinstance(data, dict) or data.get("schema_version") != 1:
        raise VideoflowError("能力注册表格式错误：schema_version 必须为 1")
    if not isinstance(data.get("initialized"), bool):
        raise VideoflowError("能力注册表格式错误：initialized 必须是布尔值")
    capabilities = data.get("capabilities")
    if not isinstance(capabilities, list):
        raise VideoflowError("能力注册表格式错误：capabilities 必须是数组")
    seen = set()
    for item in capabilities:
        if not isinstance(item, dict):
            raise VideoflowError("能力注册表格式错误：每项 capability 必须是对象")
        cid = item.get("id")
        if not isinstance(cid, str) or not CAPABILITY_ID.fullmatch(cid):
            raise VideoflowError(f"能力 ID 无效：{cid!r}")
        if cid in seen:
            raise VideoflowError(f"能力 ID 重复：{cid}")
        seen.add(cid)
        if item.get("status") not in VALID_STATUSES:
            raise VideoflowError(f"{cid} 状态无效，必须是：{', '.join(VALID_STATUSES)}")
        if not isinstance(item.get("interfaces", {}), dict):
            raise VideoflowError(f"{cid} 的 interfaces 必须是对象")
        if item.get("status") == "ready":
            verification = item.get("verification") or {}
            if not verification.get("verified_at") or not verification.get("method"):
                raise VideoflowError(f"{cid} 标记为 ready，但缺少验证时间或验证方法")
    secret_path = _contains_secret_key(data)
    if secret_path:
        raise VideoflowError(f"注册表疑似包含敏感凭据字段：{secret_path}；请移除凭据，只保存凭据引用")
    return data


def load_registry(path=REGISTRY_PATH):
    path = Path(path)
    if not path.exists():
        return default_registry()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise VideoflowError(f"能力注册表无法读取：{path}（{exc}）") from None
    return validate_registry(data)


def save_registry(data, path=REGISTRY_PATH):
    validate_registry(data)
    data["updated_at"] = now()
    write_text(Path(path), dump(data))


def set_capability(cid, status, provider=None, interfaces=None, verification_method=None,
                   verification_note=None, path=REGISTRY_PATH):
    if not CAPABILITY_ID.fullmatch(cid or ""):
        raise VideoflowError("能力 ID 必须以小写字母开头，只能包含小写字母、数字和下划线")
    if status not in VALID_STATUSES:
        raise VideoflowError(f"状态必须是：{', '.join(VALID_STATUSES)}")
    if status == "ready" and (not verification_method or not verification_note):
        raise VideoflowError("标记 ready 必须同时提供 --verification-method 和 --verification-note；这两项应记录真实验证证据")
    data = load_registry(path)
    item = next((x for x in data["capabilities"] if x["id"] == cid), None)
    if item is None:
        item = {"id": cid, "provider": None, "status": "pending", "interfaces": {},
                "constraints": {}, "verification": {"verified_at": None, "method": None, "notes": None}}
        data["capabilities"].append(item)
    item["status"] = status
    if provider is not None:
        item["provider"] = provider
    if interfaces is not None:
        item["interfaces"] = {name: True for name in interfaces}
    if status == "ready":
        item["verification"] = {
            "verified_at": now(),
            "method": verification_method,
            "notes": verification_note,
        }
    elif status in ("pending", "unavailable"):
        item["verification"] = {"verified_at": None, "method": None, "notes": verification_note}
    data["initialized"] = any(x["status"] == "ready" for x in data["capabilities"])
    save_registry(data, path)
    return item, data


def capability_summary(data):
    counts = {status: 0 for status in VALID_STATUSES}
    for item in data["capabilities"]:
        counts[item["status"]] += 1
    return counts
