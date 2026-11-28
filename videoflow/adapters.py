"""平台无关的生产适配器清单与候选路由。

本模块只验证声明、登记适配器并生成候选计划，不执行 API、终端命令或 Agent 平台工具。
真正的调用由安装者当前的 Agent 平台/适配器负责。
"""

import json
import re
from pathlib import Path

from .capabilities import SECRET_HINTS, load_registry
from .store import VideoflowError, dump, now, write_text

ADAPTER_REGISTRY_PATH = Path(__file__).resolve().parent.parent / "adapters" / "registry.json"
ADAPTER_STATUSES = ("pending", "ready", "unavailable", "degraded")
RUNTIME_KINDS = ("agent_tool", "connector", "local_command", "http_api", "browser_workflow", "user_managed")
IDENTIFIER = re.compile(r"^[a-z][a-z0-9_.-]{1,95}$")


def default_adapter_registry():
    return {"schema_version": 1, "updated_at": None, "adapters": []}


def _secret_key_path(value, path=""):
    if isinstance(value, dict):
        for key, child in value.items():
            lowered = str(key).lower()
            if any(hint in lowered for hint in SECRET_HINTS):
                return f"{path}.{key}".strip(".")
            found = _secret_key_path(child, f"{path}.{key}".strip("."))
            if found:
                return found
    elif isinstance(value, list):
        for index, child in enumerate(value):
            found = _secret_key_path(child, f"{path}[{index}]")
            if found:
                return found
    return None


def validate_adapter(item):
    if not isinstance(item, dict):
        raise VideoflowError("适配器清单必须是 JSON 对象")
    for key in ("adapter_id", "provider", "capability", "status", "runtime", "operations", "cost", "verification"):
        if key not in item:
            raise VideoflowError(f"适配器清单缺少字段：{key}")
    if not isinstance(item["adapter_id"], str) or not IDENTIFIER.fullmatch(item["adapter_id"]):
        raise VideoflowError("adapter_id 格式无效")
    if not isinstance(item["provider"], str) or not item["provider"].strip():
        raise VideoflowError("provider 不能为空")
    if not isinstance(item["capability"], str) or not IDENTIFIER.fullmatch(item["capability"]):
        raise VideoflowError("capability 格式无效")
    if item["status"] not in ADAPTER_STATUSES:
        raise VideoflowError(f"适配器状态必须是：{', '.join(ADAPTER_STATUSES)}")
    runtime = item["runtime"]
    if not isinstance(runtime, dict) or runtime.get("kind") not in RUNTIME_KINDS:
        raise VideoflowError(f"runtime.kind 必须是：{', '.join(RUNTIME_KINDS)}")
    if not isinstance(item["operations"], dict) or not item["operations"]:
        raise VideoflowError("operations 必须是非空对象")
    for operation, spec in item["operations"].items():
        if not IDENTIFIER.fullmatch(operation) or not isinstance(spec, dict):
            raise VideoflowError(f"操作声明无效：{operation}")
        if not isinstance(spec.get("input_schema", {}), dict) or not isinstance(spec.get("output_schema", {}), dict):
            raise VideoflowError(f"{operation} 的 input_schema/output_schema 必须是对象")
    if not isinstance(item["cost"], dict) or not isinstance(item["cost"].get("may_incur_cost"), bool):
        raise VideoflowError("cost.may_incur_cost 必须明确声明 true/false")
    if not isinstance(item["cost"].get("requires_confirmation"), bool):
        raise VideoflowError("cost.requires_confirmation 必须明确声明 true/false")
    if item["cost"]["may_incur_cost"] and not item["cost"]["requires_confirmation"]:
        raise VideoflowError("可能产生费用的适配器必须要求用户确认")
    verification = item["verification"]
    if not isinstance(verification, dict):
        raise VideoflowError("verification 必须是对象")
    if item["status"] == "ready" and not (verification.get("verified_at") and verification.get("method") and verification.get("notes")):
        raise VideoflowError("Ready 适配器必须有真实验证时间、方法和结果说明")
    secret_path = _secret_key_path(item)
    if secret_path:
        raise VideoflowError(f"适配器清单疑似包含敏感凭据字段：{secret_path}；请使用平台安全凭据引用，不要存储凭据值")
    return item


def load_adapter_registry(path=ADAPTER_REGISTRY_PATH):
    path = Path(path)
    if not path.exists():
        return default_adapter_registry()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise VideoflowError(f"适配器注册表无法读取：{path}（{exc}）") from None
    if not isinstance(data, dict) or data.get("schema_version") != 1 or not isinstance(data.get("adapters"), list):
        raise VideoflowError("适配器注册表格式错误")
    seen = set()
    for item in data["adapters"]:
        validate_adapter(item)
        if item["adapter_id"] in seen:
            raise VideoflowError(f"适配器 ID 重复：{item['adapter_id']}")
        seen.add(item["adapter_id"])
    return data


def save_adapter_registry(data, path=ADAPTER_REGISTRY_PATH):
    load_data = {"schema_version": 1, "updated_at": data.get("updated_at"), "adapters": data.get("adapters")}
    load_adapter_registry_from_data(load_data)
    load_data["updated_at"] = now()
    write_text(Path(path), dump(load_data))


def load_adapter_registry_from_data(data):
    if not isinstance(data, dict) or data.get("schema_version") != 1 or not isinstance(data.get("adapters"), list):
        raise VideoflowError("适配器注册表格式错误")
    seen = set()
    for item in data["adapters"]:
        validate_adapter(item)
        if item["adapter_id"] in seen:
            raise VideoflowError(f"适配器 ID 重复：{item['adapter_id']}")
        seen.add(item["adapter_id"])
    return data


def register_adapter(item, path=ADAPTER_REGISTRY_PATH):
    validate_adapter(item)
    data = load_adapter_registry(path)
    existing = next((i for i, x in enumerate(data["adapters"]) if x["adapter_id"] == item["adapter_id"]), None)
    if existing is None:
        data["adapters"].append(item)
    else:
        data["adapters"][existing] = item
    save_adapter_registry(data, path)
    return item


def plan_adapters(capability, operation, adapter_path=ADAPTER_REGISTRY_PATH,
                  capability_path=None):
    adapters = load_adapter_registry(adapter_path)["adapters"]
    capability_path = Path(capability_path) if capability_path else None
    cap_data = load_registry(capability_path) if capability_path else load_registry()
    cap_item = next((x for x in cap_data["capabilities"] if x["id"] == capability), None)
    if not cap_item or cap_item["status"] != "ready":
        raise VideoflowError(f"能力 {capability} 尚未在能力注册表中验证为 Ready")
    if cap_item.get("interfaces", {}).get(operation) is not True:
        raise VideoflowError(f"能力 {capability} 未验证接口 {operation}；不能仅凭适配器声明推断接口可用")
    candidates = []
    for item in adapters:
        if item["capability"] != capability or item["status"] != "ready":
            continue
        if item["provider"] != cap_item.get("provider"):
            continue
        if operation not in item["operations"]:
            continue
        candidates.append({
            "adapter_id": item["adapter_id"],
            "provider": item["provider"],
            "runtime": item["runtime"],
            "operation": operation,
            "cost": item["cost"],
            "constraints": item.get("constraints", {}),
            "requires_user_confirmation": item["cost"]["requires_confirmation"],
        })
    candidates.sort(key=lambda x: x["adapter_id"])
    return candidates
