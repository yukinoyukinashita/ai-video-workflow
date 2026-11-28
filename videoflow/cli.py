"""命令行入口。

用法：python -m videoflow <命令> [参数]
所有命令都只做记录，不拦截工作流。遇到错误时什么都不写入。
"""

import argparse
import json
import shutil
import sys
from pathlib import Path

from . import __version__
from .stages import DEFAULT_REWORK_LIMIT, GATE_IDS, STAGE_BY_ID, STAGE_IDS, STAGE_INDEX, VIDEO_TYPES
from .store import (
    ARTIFACT_STATUSES,
    GATE_DECISIONS,
    NETWORK_MODES,
    Project,
    VideoflowError,
    default_projects_root,
    describe_event,
    dump,
    next_free_project_dir,
    now,
    parse_version,
    resolve_project,
    sanitize_name,
    stage_label,
    version_label,
    write_text,
)


from .capabilities import REGISTRY_PATH, capability_summary, load_registry, set_capability
from .reviews import REVIEW_GATES, add_review, latest_review, load_reviews
from .adapters import ADAPTER_REGISTRY_PATH, load_adapter_registry, plan_adapters, register_adapter
from .builtin_adapters import execute_builtin_adapter, verify_edge_tts_adapter, verify_video_engine_adapter

ROLES = ("Researcher", "Strategist", "Writer", "Director", "Producer", "Editor", "Critic", "Agent")


# ---------------- 内部工具 ----------------


def _open(args):
    project = resolve_project(args.project, args.root)
    return project, project.load()


def _stage_id(text):
    sid = (text or "").strip().upper()
    if sid not in STAGE_BY_ID:
        raise VideoflowError(f"未知阶段：{text}。可用阶段：{'、'.join(STAGE_IDS)}")
    return sid


def _commit(project, state, event, **fields):
    project.log(state, event, **fields)
    project.save(state)


def _next_version_path(project, rel):
    """在同一目录里找出同类文件的最大版本号，返回下一个 _vNN 路径。"""
    path = project.abs(rel)
    base, _, ext = parse_version(path.name)
    highest = 0
    for cand in path.parent.iterdir():
        b, v, e = parse_version(cand.name)
        if b == base and e.lower() == ext.lower() and v and v != "final":
            highest = max(highest, int(v[1:]))
    return path.parent / f"{base}_v{highest + 1:02d}{ext}"


# ---------------- 项目 ----------------


def cmd_init(args):
    name = sanitize_name(args.name)
    video_type = None
    if args.type:
        match = next(((c, n) for c, n in VIDEO_TYPES if args.type in (c, n, f"{c} {n}")), None)
        if not match:
            raise VideoflowError(f"未知视频类型：{args.type}")
        video_type = f"{match[0]} {match[1]}"
    if args.network not in NETWORK_MODES:
        raise VideoflowError(f"网络模式必须是：{'、'.join(NETWORK_MODES)}")
    root = Path(args.root)
    root.mkdir(parents=True, exist_ok=True)
    project_dir = next_free_project_dir(root, name)
    Project.create(project_dir, name, video_type, args.network)
    print(f"已创建项目：{project_dir}")
    print("目录按策划 10.2 建立。下一步用 enter 进入任意阶段，没有顺序限制。")
    return 0


def cmd_list(args):
    from .store import list_projects

    projects = list_projects(args.root)
    if not projects:
        print("还没有任何项目。用 init 新建一个。")
        return 0
    for p in projects:
        s = p.load()
        cur = s["current_stage"] or "未开始"
        print(f"{p.root}\t当前阶段：{cur}\t更新：{s['updated_at']}")
    return 0


def cmd_stages(args):
    for s in STAGE_BY_ID.values():
        flag = "人工闸门" if s.gate else "工作阶段"
        print(f"{s.id}\t{flag}\t{s.title}\t产物目录：{s.directory}\t依据：{s.source}")
    print("阶段编号只是标签，不是顺序约束。")
    return 0


# ---------------- 进度记录 ----------------


def cmd_enter(args):
    project, s = _open(args)
    sid = _stage_id(args.stage)
    if s.get("production_mode") == "theme_autopilot":
        if STAGE_INDEX[sid] >= STAGE_INDEX["S03"]:
            _, problem = latest_review(project, "G01")
            if problem:
                raise VideoflowError(f"主题托管模式尚不能进入 {sid}：G01 Critic 内部审核未放行（{problem}）")
        if STAGE_INDEX[sid] >= STAGE_INDEX["S05"]:
            _, problem = latest_review(project, "G02")
            if problem:
                raise VideoflowError(f"主题托管模式尚不能进入 {sid}：G02 Critic 内部审核未放行（{problem}）")
        if sid == "G03" and s["stages"]["S08"]["status"] != "done":
            raise VideoflowError("主题托管模式进入 G03 前，必须先完成 S08 质量检测并记录结果。")
    st = s["stages"][sid]
    prev = s["current_stage"]
    first_visit = st["visits"] == 0
    st["status"] = "in_progress"
    st["visits"] += 1
    st["entered_at"] = now()
    if args.task:
        st["task"] = args.task
    s["current_stage"] = sid
    backward = prev is not None and STAGE_INDEX[sid] < STAGE_INDEX[prev]
    event = "stage_return" if backward else ("stage_reenter" if not first_visit else "stage_enter")
    _commit(project, s, event, stage=sid, from_stage=prev, reason=args.reason, task=args.task)
    title = f"{sid} {STAGE_BY_ID[sid].title}"
    if backward:
        print(f"已从 {prev} 返回 {title}。原因：{args.reason or '未填写'}")
    else:
        print(f"已进入 {title}")
    return 0


def cmd_done(args):
    project, s = _open(args)
    sid = _stage_id(args.stage)
    if s.get("production_mode") == "theme_autopilot" and sid in REVIEW_GATES:
        review, problem = latest_review(project, sid)
        if problem:
            raise VideoflowError(f"{sid} 需要 Critic 内部审核放行：{problem}")
    if STAGE_BY_ID[sid].gate and not (s.get("production_mode") == "theme_autopilot" and sid in REVIEW_GATES) and s["gates"][sid]["decision"] != "pass":
        raise VideoflowError(
            f"{sid} 是人工闸门，只有用户能作出结论，不能用 done 标记完成。"
            f"请用 gate {sid} pass --comment \"<用户意见>\" 记录结论。")
    st = s["stages"][sid]
    open_items = [w for w in s["waiting_for_user"] if not w["resolved_at"] and w["stage"] == sid]
    if open_items and not args.force:
        listed = "；".join(f"[{w['id']}] {w['text']}" for w in open_items)
        raise VideoflowError(f"{sid} 还有等待用户确认的事项，不能标记完成：{listed}。"
                             "先用 wait resolve 处理，或用 --force 连同它们一起关闭。")
    for w in open_items:
        w["resolved_at"] = now()
    st["status"] = "done"
    st["done_at"] = now()
    st["done_count"] += 1
    st["task"] = None
    _commit(project, s, "stage_done", stage=sid, note=args.note,
            closed_waiting=[w["id"] for w in open_items])
    print(f"{sid} {STAGE_BY_ID[sid].title} 已标记为完成。")
    if open_items:
        print(f"连同 {len(open_items)} 项等待事项一起关闭。")
    if args.note:
        print(f"备注：{args.note}")
    return 0


def cmd_rework(args):
    project, s = _open(args)
    sid = _stage_id(args.stage)
    st = s["stages"][sid]
    st["rework_rounds"] += 1
    st["status"] = "rework"
    st["entered_at"] = now()
    s["current_stage"] = sid
    _commit(project, s, "rework", stage=sid, round=st["rework_rounds"], note=args.note,
            reason=args.reason, by=args.by)
    print(f"{sid} {STAGE_BY_ID[sid].title} 第 {st['rework_rounds']} 轮返工。问题：{args.note or '未填写'}")
    if st["rework_rounds"] > DEFAULT_REWORK_LIMIT:
        if args.reason:
            print(f"已超过默认的 {DEFAULT_REWORK_LIMIT} 轮，调整理由：{args.reason}")
        else:
            print(f"提醒：已超过默认的 {DEFAULT_REWORK_LIMIT} 轮。继续返工请用 --reason 写明理由；"
                  "解决不了、会改变方向或涉及费用时，交给用户决定。")
    return 0


def cmd_gate(args):
    project, s = _open(args)
    gid = args.gate.upper()
    if gid not in GATE_IDS:
        raise VideoflowError(f"未知闸门：{args.gate}。可用闸门：{'、'.join(GATE_IDS)}")
    if args.decision not in GATE_DECISIONS:
        raise VideoflowError(f"闸门结论必须是：{'、'.join(GATE_DECISIONS)}")
    if s.get("production_mode") == "theme_autopilot" and gid in REVIEW_GATES:
        raise VideoflowError(f"{gid} 在主题托管模式中不是用户闸门；请使用 decision 记录 Agent 决策，再用 review add 记录 Critic 内部审核。")
    if not (args.comment or "").strip():
        raise VideoflowError("闸门结论必须附上用户的意见（--comment）")
    return_to = _stage_id(args.return_to) if args.return_to else None
    at = now()
    g = s["gates"][gid]
    st = s["stages"][gid]
    g["decision"] = args.decision
    g["decided_at"] = at
    g["comment"] = args.comment
    g["history"].append({"decision": args.decision, "at": at, "comment": args.comment})
    st["visits"] += 1
    s["current_stage"] = gid
    if args.decision == "pass":
        st["status"] = "done"
        st["done_at"] = at
        st["done_count"] += 1
    else:
        st["status"] = "in_progress"
        st["entered_at"] = at
    _commit(project, s, "gate_decided", stage=gid, decision=args.decision, comment=args.comment,
            return_to=return_to, decided_by="user")
    label = {"pass": "通过", "revise": "需修改", "reject": "否决"}[args.decision]
    print(f"{gid} {STAGE_BY_ID[gid].title}：{label}。意见：{args.comment}")
    if return_to:
        print(f"指定的返回阶段：{return_to} {STAGE_BY_ID[return_to].title}。用 enter 进入它。")
    return 0


def cmd_wait(args):
    project, s = _open(args)
    text = (args.text or "").strip()
    if not text:
        raise VideoflowError("内容不能为空")
    if args.action == "add":
        cur = s["current_stage"]
        w = {"id": len(s["waiting_for_user"]) + 1, "text": text, "stage": cur,
             "added_at": now(), "resolved_at": None,
             "prev_status": s["stages"][cur]["status"] if cur else None}
        s["waiting_for_user"].append(w)
        if cur and s["stages"][cur]["status"] != "waiting_user":
            s["stages"][cur]["status"] = "waiting_user"
        _commit(project, s, "waiting_for_user", stage=cur, note=text)
        print(f"已记录等待事项 [{w['id']}]：{text}")
    else:
        # 只按编号或完整文字匹配，避免“1”误命中所有带 1 的事项。
        hits = [w for w in s["waiting_for_user"] if not w["resolved_at"]
                and text in (str(w["id"]), w["text"])]
        if not hits:
            raise VideoflowError(f"没有匹配的未解决事项：{text}（按编号或完整文字匹配）")
        for w in hits:
            w["resolved_at"] = now()
            cur = w["stage"]
            still_waiting = any(not o["resolved_at"] and o["stage"] == cur for o in s["waiting_for_user"])
            if cur and not still_waiting and s["stages"][cur]["status"] == "waiting_user":
                # 恢复到这个阶段第一次登记等待之前的状态（例如返工中），而不是一律变成进行中。
                siblings = [o for o in s["waiting_for_user"] if o["stage"] == cur
                            and o.get("prev_status") not in (None, "waiting_user")]
                s["stages"][cur]["status"] = (siblings[0]["prev_status"] if siblings else None) or "in_progress"
        _commit(project, s, "waiting_resolved", note=text, ids=[w["id"] for w in hits])
        print(f"已解决等待事项：{'、'.join(str(w['id']) for w in hits)}")
    return 0


def cmd_next(args):
    project, s = _open(args)
    s["next_step"] = args.text
    _commit(project, s, "next_step", note=args.text)
    print(f"下一步计划已记录：{args.text}")
    return 0


def cmd_mode(args):
    project, s = _open(args)
    raw = args.text.strip()
    aliases = {
        "a": "mode_a", "模式a": "mode_a", "mode_a": "mode_a",
        "b": "mode_b", "模式b": "mode_b", "mode_b": "mode_b",
        "c": "theme_autopilot", "模式c": "theme_autopilot",
        "theme_autopilot": "theme_autopilot",
    }
    normalized = aliases.get(raw.lower().replace(" ", ""), raw)
    s["production_mode"] = normalized
    _commit(project, s, "production_mode", note=normalized)
    print(f"生产模式已记录：{normalized}")
    return 0


def cmd_task(args):
    project, s = _open(args)
    cur = s["current_stage"]
    if not cur:
        raise VideoflowError("还没有进入任何阶段，先用 enter 进入")
    s["stages"][cur]["task"] = args.text
    _commit(project, s, "task", stage=cur, note=args.text)
    print(f"{cur} 正在执行的任务：{args.text}")
    return 0


def cmd_note(args):
    project, s = _open(args)
    _commit(project, s, "note", stage=s["current_stage"], note=args.text)
    print("已记录。")
    return 0


# ---------------- 产物与版本 ----------------


def cmd_artifact_add(args):
    project, s = _open(args)
    if args.status is not None and args.status not in ARTIFACT_STATUSES:
        raise VideoflowError(f"产物状态必须是：{'、'.join(ARTIFACT_STATUSES)}")
    rels = []
    for p in args.paths:
        rel = project.rel(p)
        if not project.abs(rel).is_file():
            raise VideoflowError(f"文件不存在，未登记任何内容：{p}")
        rels.append(rel)
    for rel in rels:
        old = s["artifacts"].get(rel)
        base, ver, _ = parse_version(Path(rel).name)
        if args.stage:
            stage = _stage_id(args.stage)
        elif old:
            stage = old["stage"]  # 重复登记：没指定阶段就沿用原先登记的阶段
        else:
            stage = s["current_stage"]
        if not stage:
            raise VideoflowError("请用 --stage 指明产物属于哪个阶段")
        # 重复登记同一路径时，没有明确给出 --status 就保留原来的状态，不把 reviewed / final 悄悄降回 draft。
        status = args.status if args.status is not None else (old["status"] if old else "draft")
        s["artifacts"][rel] = {
            "stage": stage,
            "role": args.role if args.role != "Agent" or not old else old["role"],
            "kind": args.kind or (old and old.get("kind")) or base,
            "version": ver,
            "status": status,
            "added_at": old["added_at"] if old else now(),
            "note": args.note or (old and old["note"]),
        }
        project.log(s, "artifact_added" if not old else "artifact_updated", stage=stage, path=rel,
                    role=s["artifacts"][rel]["role"], version=ver, status=status, note=args.note)
        print(f"{'已更新登记' if old else '已登记'}：{rel}（{version_label(ver)}，{status}）")
    project.save(s)
    return 0


def cmd_artifact_list(args):
    project, s = _open(args)
    if not s["artifacts"]:
        print("还没有登记任何产物。")
        return 0
    for rel, a in sorted(s["artifacts"].items()):
        print(f"{rel}\t{a['stage']}\t{a['role']}\t{version_label(a['version'])}\t{a['status']}")
    return 0


def cmd_artifact_set(args):
    project, s = _open(args)
    if args.status not in ARTIFACT_STATUSES:
        raise VideoflowError(f"产物状态必须是：{'、'.join(ARTIFACT_STATUSES)}")
    rel = project.rel(args.path)
    if rel not in s["artifacts"]:
        raise VideoflowError(f"这个文件还没有登记：{args.path}")
    old = s["artifacts"][rel]["status"]
    s["artifacts"][rel]["status"] = args.status
    _commit(project, s, "artifact_status", path=rel, status=args.status, old_status=old, note=args.note)
    print(f"{rel}：{old} → {args.status}")
    return 0


def cmd_version_new(args):
    project, s = _open(args)
    rel = project.rel(args.path)
    src = project.abs(rel)
    if not src.is_file():
        raise VideoflowError(f"源文件不存在：{args.path}")
    dst = _next_version_path(project, rel)
    dst_rel = dst.relative_to(project.root).as_posix()
    if dst.exists():
        raise VideoflowError(f"目标版本已存在：{dst_rel}")
    if args.empty:
        write_text(dst, "")
    else:
        try:
            shutil.copyfile(src, dst)
        except OSError as e:
            raise VideoflowError(f"复制失败：{e.strerror or e}") from None
    base, ver, _ = parse_version(src.name)
    try:
        _commit(project, s, "version_created", path=dst_rel, based_on=rel, note=args.note)
    except VideoflowError:
        # 记录没写成，就不能留下一个没有登记的版本文件。这个文件是刚刚才创建的，可以放心移除。
        try:
            dst.unlink()
        except OSError:
            pass
        raise
    print(f"已基于 {rel} 创建新版本：{dst_rel}（旧版本原样保留）")
    if ver == "final":
        print("提醒：这是基于已确认的版本。改动已确认的内容之前，先取得用户同意。")
    return 0


# ---------------- 查询与校验 ----------------


def _workflow_integrity(project, state):
    problems = project.integrity(state)
    if state.get("production_mode") == "theme_autopilot":
        for gate in REVIEW_GATES:
            if state["stages"][gate]["status"] == "done":
                record, problem = latest_review(project, gate)
                if problem:
                    problems.append(f"{gate} 已标记完成，但 Critic 放行无效：{problem}")
    return problems


def cmd_status(args):
    project, s = _open(args)
    if args.json:
        print(dump(s))
        return 0
    # 始终按状态文件现场生成，状态页文件缺失或过期时也能看到真实进度。
    sys.stdout.write(project.render_status(s) + "\n")
    if args.check:
        problems = _workflow_integrity(project, s)
        print("\n".join(["校验结果：" + ("完好" if not problems else "发现问题")] +
                        [f"- {p}" for p in problems]))
    return 0


def cmd_sync(args):
    """按状态文件和事件日志重新生成状态页，对齐计数。只修复记录，不改动任何创作文件。"""
    project, s = _open(args)
    fixed = _workflow_integrity(project, s)
    project.save(s)
    _commit(project, s, "sync", note="重新生成状态页并对齐记录")
    remaining = _workflow_integrity(project, s)
    print("已重新生成状态页。")
    if fixed:
        print("修复了：" + "；".join(fixed))
    if remaining:
        print("仍需处理：" + "；".join(remaining))
    return 0


def cmd_check(args):
    project, s = _open(args)
    problems = _workflow_integrity(project, s)
    if problems:
        print("发现问题：")
        for p in problems:
            print(f"- {p}")
        return 1
    print(f"校验完好：{project.root.name}，事件 {s['event_count']} 条，产物 {len(s['artifacts'])} 项。")
    return 0


def cmd_knowledge(args):
    from . import knowledge

    if args.action == "check":
        problems = knowledge.check_all()
        if problems:
            print(f"知识层校验：发现 {len(problems)} 个问题")
            for p in problems:
                print(f"- {p}")
            return 1
        info = knowledge.summary()
        draft = "、".join(info["types_draft"]) if info["types_draft"] else "无"
        print(f"知识层校验：完好。类型 {info['types']}/10（含草稿的类型：{draft}），"
              f"引擎 {info['engines']}/5，角色 {info['roles']}/7。")
        return 0
    if args.action == "list":
        if args.kind in (None, "types"):
            print("类型档案：")
            for t in knowledge.list_types():
                flag = "含待确认草稿" if t.get("status") == "draft_pending_confirmation" else "已转录"
                weights = "、".join(t.get("engines", {}).get("high_weight") or []) or "未指定"
                print(f"  {t['id']} {t['name']}（{flag}；高权重引擎：{weights}）")
        if args.kind in (None, "engines"):
            print("引擎档案：")
            for e in knowledge.list_engines():
                print(f"  {e['id']} {e['name']} {e['name_zh']}：{e['goal']}")
        if args.kind in (None, "roles"):
            print("角色档案：")
            for rid in knowledge.ROLE_IDS:
                exists = knowledge.role_path(rid).is_file()
                print(f"  {rid}{'' if exists else '（缺失）'}")
        return 0
    # show
    if args.action == "show":
        if not args.target:
            raise VideoflowError("show 需要指定 id，例如 02 / hook / writer")
        target = args.target
        if args.kind == "engines" or target in knowledge.ENGINE_IDS:
            print(dump(knowledge.load_engine(target)))
        elif args.kind == "roles" or target in knowledge.ROLE_IDS:
            sys.stdout.write(knowledge.read_role(target))
        else:
            code = target.zfill(2)
            profile = knowledge.load_type(code)
            print(dump(profile))
        return 0
    raise VideoflowError("knowledge 支持的动作：list / show / check")


def cmd_brief(args):
    """中断恢复时的一页纸：当前在哪、该读哪份规程、等谁、下一步做什么。"""
    project, s = _open(args)
    sid = s["current_stage"]
    st = STAGE_BY_ID.get(sid) if sid else None
    print(f"项目：{s['name']}（{s['project_id']}）")
    print(f"类型：{s['video_type'] or '未指定'}    生产模式：{s['production_mode'] or '未指定'}")
    if st:
        print(f"当前阶段：{sid} {st.title}")
        print(f"阶段规程：{st.spec or '（尚未编写）'}")
        print(f"产物目录：{st.directory}    主要产物：{st.main_output}")
        if st.gate and s.get("production_mode") == "theme_autopilot" and sid in REVIEW_GATES:
            record, problem = latest_review(project, sid)
            print("注意：主题托管模式由 Critic 内部审核放行，不代表用户通过。")
            print(f"内部审核：{record['decision'] if record else '尚无记录'}"
                  + (f"（{problem}）" if problem else ""))
        elif st.gate:
            print("注意：这是人工闸门，只有用户能作出结论。")
    else:
        print("当前阶段：未开始（用 stages 看地图，用 enter 进入任意阶段）")
    waiting = [w for w in s["waiting_for_user"] if not w["resolved_at"]]
    if waiting:
        print("等待用户确认：")
        for w in waiting:
            print(f"  [{w['id']}] {w['text']}（{stage_label(w['stage'])}）")
    else:
        print("等待用户确认：无")
    print(f"下一步计划：{s['next_step'] or '（未填写）'}")
    recent = project.read_events(3)
    if recent:
        print("最近事件：")
        for e in recent:
            print(f"  {e['time'][11:19]} {describe_event(e)}")
    return 0



def cmd_capability(args):
    path = Path(args.file) if args.file else REGISTRY_PATH
    if args.action == "list":
        data = load_registry(path)
        print(f"初始化状态：{'已登记能力' if data['initialized'] else '未完成'}")
        counts = capability_summary(data)
        print("能力统计：" + " / ".join(f"{k}={v}" for k, v in counts.items()))
        for item in data["capabilities"]:
            print(f"- {item['id']}\t{item['status']}\t{item.get('provider') or 'provider 未指定'}")
        return 0
    if args.action == "show":
        data = load_registry(path)
        item = next((x for x in data["capabilities"] if x["id"] == args.id), None)
        if item is None:
            raise VideoflowError(f"未登记能力：{args.id}")
        print(dump(item))
        return 0
    item, data = set_capability(
        args.id, args.status, provider=args.provider, interfaces=args.interface,
        verification_method=args.verification_method,
        verification_note=args.verification_note, path=path,
    )
    print(f"能力 {item['id']} 已登记为 {item['status']}。")
    print(f"注册表：{path}")
    return 0



def cmd_adapter(args):
    registry_path = Path(args.registry) if args.registry else ADAPTER_REGISTRY_PATH
    if args.action == "list":
        data = load_adapter_registry(registry_path)
        if not data["adapters"]:
            print("尚未登记任何生产适配器。")
            return 0
        for item in data["adapters"]:
            ops = ", ".join(item["operations"])
            print(f"- {item['adapter_id']}\t{item['capability']}\t{item['provider']}\t{item['status']}\t[{ops}]")
        return 0
    if args.action == "show":
        data = load_adapter_registry(registry_path)
        item = next((x for x in data["adapters"] if x["adapter_id"] == args.adapter_id), None)
        if item is None:
            raise VideoflowError(f"未登记适配器：{args.adapter_id}")
        print(dump(item))
        return 0
    if args.action == "verify":
        capability_path = Path(args.capability_file) if args.capability_file else REGISTRY_PATH
        if args.adapter_id == "builtin.video_engine":
            evidence = verify_video_engine_adapter(registry_path, capability_path)
            print("video_engine 真实渲染验证通过，适配器和 video_rendering 能力已标记 Ready。")
        elif args.adapter_id == "builtin.edge_tts":
            evidence = verify_edge_tts_adapter(registry_path, capability_path)
            print("edge-tts 真实网络合成验证通过，适配器和 text_to_speech 能力已标记 Ready。")
        else:
            raise VideoflowError(f"当前不支持验证该内置适配器：{args.adapter_id}")
        print(dump(evidence))
        return 0
    if args.action == "run":
        data = load_adapter_registry(registry_path)
        manifest = next((x for x in data["adapters"] if x["adapter_id"] == args.adapter_id), None)
        if manifest is None:
            raise VideoflowError(f"未登记适配器：{args.adapter_id}")
        capability_path = Path(args.capability_file) if args.capability_file else REGISTRY_PATH
        capability_data = load_registry(capability_path)
        if not capability_data.get("initialized"):
            raise VideoflowError("工作流尚未完成首次初始化；先验证能力并执行 setup complete。")
        route_names = [
            route.get("name") for route in capability_data.get("selected_production_routes", [])
            if manifest["capability"] in route.get("required_capabilities", [])
        ]
        if not route_names:
            raise VideoflowError(
                f"当前没有已选择且包含 {manifest['capability']} 的生产路线；"
                "请先用 setup complete 声明本路线的最低能力集。"
            )
        candidates = plan_adapters(
            manifest["capability"], args.operation, adapter_path=registry_path,
            capability_path=capability_path,
        )
        if not any(x["adapter_id"] == args.adapter_id for x in candidates):
            raise VideoflowError("适配器未通过 Ready 能力/provider/operation 检查，拒绝执行。")
        result = execute_builtin_adapter(
            args.adapter_id, args.operation, args.project, args.job,
            resume=args.resume, overwrite=args.overwrite,
        )
        print(dump(result))
        return 0
    if args.action == "add":
        manifest_path = Path(args.manifest)
        try:
            item = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise VideoflowError(f"适配器清单无法读取：{manifest_path}（{exc}）") from None
        register_adapter(item, registry_path)
        print(f"适配器已登记：{item['adapter_id']}（{item['capability']} / {item['provider']}）")
        print("注意：登记不代表执行环境已验证；只有 Ready 且匹配能力注册表的适配器才会进入候选计划。")
        return 0
    candidates = plan_adapters(args.capability, args.operation,
                               adapter_path=registry_path,
                               capability_path=args.capability_file)
    if not candidates:
        print(f"没有已验证且匹配的适配器：{args.capability}.{args.operation}")
        return 1
    print(f"可用适配器候选：{args.capability}.{args.operation}")
    for candidate in candidates:
        print(dump(candidate))
        if candidate["requires_user_confirmation"]:
            print("调用前必须向用户展示费用/授权信息并取得明确确认。")
    print("本命令只生成候选计划，不会执行适配器或调用外部服务。")
    return 0


def cmd_setup(args):
    path = Path(args.file) if args.file else REGISTRY_PATH
    data = load_registry(path)
    if args.action == "complete":
        if not args.route or not args.require:
            raise VideoflowError("完成初始化必须提供 --route 和至少一个 --require capability_id")
        by_id = {item["id"]: item for item in data["capabilities"]}
        missing = [cid for cid in args.require if cid not in by_id or by_id[cid]["status"] != "ready"]
        if missing:
            raise VideoflowError("所选路线仍缺少 Ready 能力：" + ", ".join(missing))
        data["selected_production_routes"] = [x for x in data.get("selected_production_routes", [])
                                                if x.get("name") != args.route]
        data["selected_production_routes"].append({"name": args.route, "required_capabilities": args.require,
                                                    "configured_at": now()})
        data["initialized"] = True
        from .capabilities import save_registry
        save_registry(data, path)
        print(f"工作流初始化完成，路线：{args.route}")
        print("最低能力集：" + ", ".join(args.require))
        return 0
    counts = capability_summary(data)
    print(f"工作流初始化：{'已有 Ready 能力' if data['initialized'] else '尚未完成能力验证'}")
    print(f"能力数量：{len(data['capabilities'])}")
    for status, count in counts.items():
        print(f"  {status}: {count}")
    if not data["capabilities"]:
        print("尚未登记任何能力。根据当前平台逐项执行 capability set；不要预先假设工具可用。")
    if getattr(args, "route", None):
        ready = [x["id"] for x in data["capabilities"] if x["status"] == "ready"]
        print(f"指定路线：{args.route}")
        print("Ready 能力：" + (", ".join(ready) if ready else "无"))
    print("注意：此命令只检查注册数据，不会自动探测平台或调用外部服务。")
    return 0


def cmd_review(args):
    project, state = _open(args)
    gate = args.gate.upper()
    if state.get("production_mode") != "theme_autopilot":
        raise VideoflowError("Critic 内部审核命令当前仅用于 theme_autopilot；模式 A/B 请使用原有人工闸门。")
    rel = project.rel(args.artifact)
    artifact_record = state["artifacts"].get(rel)
    if not artifact_record:
        raise VideoflowError(f"审核前必须先登记产物：{rel}（使用 artifact add --stage ...）")
    allowed_stages = ("S01", "S02", "G01") if gate == "G01" else ("S04",)
    if artifact_record.get("stage") not in allowed_stages:
        raise VideoflowError(f"{gate} 审核要求产物阶段属于：{', '.join(allowed_stages)}；当前登记为 {artifact_record.get('stage')}")
    record = add_review(project, gate, rel, args.decision, args.reviewer,
                        issues=args.issue, note=args.note)
    stage = state["stages"][gate]
    state["current_stage"] = gate
    stage["visits"] += 1
    stage["entered_at"] = record["reviewed_at"]
    if args.decision == "pass":
        stage["status"] = "done"
        stage["done_at"] = record["reviewed_at"]
        stage["done_count"] += 1
        stage["task"] = None
    else:
        stage["status"] = "rework" if args.decision == "fail" else "waiting_user"
        stage["task"] = "Critic 内部审核未放行：" + (args.note or "；".join(record["issues"]) or "需补充信息")
    _commit(project, state, "internal_review", stage=gate, decision=args.decision,
            artifact=record["artifact"], artifact_sha256=record["artifact_sha256"],
            reviewer=record["reviewer"], revision_round=record["revision_round"],
            issues=record["issues"], note=record["note"])
    print(f"Critic 内部审核 {gate}：{args.decision}，目标 {record['artifact']}。")
    print(f"产物 SHA-256：{record['artifact_sha256']}")
    if record["issues"]:
        for issue in record["issues"]:
            print(f"- {issue}")
    if args.decision != "pass":
        print("当前版本未放行；修订产物后必须重新提交审核。")
    return 0


def cmd_review_status(args):
    project, state = _open(args)
    gates = [args.gate.upper()] if args.gate else list(REVIEW_GATES)
    for gate in gates:
        record, problem = latest_review(project, gate)
        if record is None:
            print(f"{gate}: {problem}")
            continue
        print(f"{gate}: {record['decision']} | {record['artifact']} | {record['reviewed_at']}")
        print(f"  reviewer={record['reviewer']} revision_round={record['revision_round']}")
        if problem:
            print(f"  状态：{problem}")
        for issue in record["issues"]:
            print(f"  - {issue}")
    return 0


def cmd_decision(args):
    project, state = _open(args)
    gate = args.gate.upper()
    if gate not in REVIEW_GATES:
        raise VideoflowError(f"主题托管模式的 Agent 决策只支持：{', '.join(REVIEW_GATES)}")
    if state.get("production_mode") != "theme_autopilot":
        raise VideoflowError("agent decision 仅用于 theme_autopilot 模式；请先用 mode theme_autopilot")
    if not args.reason.strip():
        raise VideoflowError("Agent 决策必须记录理由（--reason）")
    payload = {"gate": gate, "decision": "agent_decision", "summary": args.summary,
               "reason": args.reason, "decided_at": now()}
    _commit(project, state, "agent_decision", **payload)
    print(f"{gate} 已记录 Agent 决策（不是用户通过）：{args.summary}")
    return 0


# ---------------- 解析器 ----------------


def build_parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--root", default=str(default_projects_root()),
                        help="项目根目录（默认：项目仓库下的 VideoProjects/）")
    common.add_argument("--project", help="项目目录或名称；只有一个项目时可以省略")

    p = argparse.ArgumentParser(prog="videoflow", description="AI 视频自动化生产工作流的状态引擎（只记录，不拦截）")
    p.add_argument("--version", action="version", version=f"videoflow {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    root_only = argparse.ArgumentParser(add_help=False)
    root_only.add_argument("--root", default=str(default_projects_root()),
                           help="项目根目录（默认：项目仓库下的 VideoProjects/）")
    c = sub.add_parser("init", parents=[root_only], help="新建视频项目（按策划 10.2 建目录）")
    c.add_argument("name")
    c.add_argument("--type", help="视频类型，例如 02 或“科普知识与教育类”")
    c.add_argument("--network", default="unknown", help="网络模式：domestic / international / both / unknown")
    c.set_defaults(func=cmd_init)



    ad = sub.add_parser("adapter", help="登记和规划平台无关的生产适配器（不执行外部调用）")
    ada = ad.add_subparsers(dest="action", required=True)
    c = ada.add_parser("list", help="列出适配器")
    c.add_argument("--registry", help="适配器注册表路径")
    c.set_defaults(func=cmd_adapter)
    c = ada.add_parser("show", help="查看适配器清单")
    c.add_argument("adapter_id")
    c.add_argument("--registry", help="适配器注册表路径")
    c.set_defaults(func=cmd_adapter)
    c = ada.add_parser("add", help="登记 JSON 适配器清单")
    c.add_argument("manifest", help="适配器 manifest JSON 文件")
    c.add_argument("--registry", help="适配器注册表路径")
    c.set_defaults(func=cmd_adapter)
    c = ada.add_parser("plan", help="根据 Ready 能力和适配器清单生成调用候选")
    c.add_argument("capability")
    c.add_argument("operation")
    c.add_argument("--registry", help="适配器注册表路径")
    c.add_argument("--capability-file", help="能力注册表路径")
    c.set_defaults(func=cmd_adapter)

    c = ada.add_parser("verify", help="对内置 video_engine/edge-tts 执行真实能力验证")
    c.add_argument("adapter_id", choices=["builtin.video_engine", "builtin.edge_tts"])
    c.add_argument("--registry", help="适配器注册表路径")
    c.add_argument("--capability-file", help="能力注册表路径")
    c.set_defaults(func=cmd_adapter)

    c = ada.add_parser("run", help="执行已验证的内置适配器")
    c.add_argument("adapter_id")
    c.add_argument("operation")
    c.add_argument("--project", required=True, help="videoflow 项目目录")
    c.add_argument("--job", required=True, help="项目内 video_engine job JSON 路径")
    c.add_argument("--resume", action="store_true", help="按渲染报告续跑")
    c.add_argument("--overwrite", action="store_true", help="允许覆盖已存在的输出文件")
    c.add_argument("--registry", help="适配器注册表路径")
    c.add_argument("--capability-file", help="能力注册表路径")
    c.set_defaults(func=cmd_adapter)

    cap = sub.add_parser("capability", help="查看或登记工作流安装级能力（不执行外部服务调用）")
    ca = cap.add_subparsers(dest="action", required=True)
    c = ca.add_parser("list", help="列出能力及状态")
    c.add_argument("--file", help="能力注册表路径（默认 capabilities/registry.json）")
    c.set_defaults(func=cmd_capability)
    c = ca.add_parser("show", help="查看一项能力")
    c.add_argument("id")
    c.add_argument("--file", help="能力注册表路径")
    c.set_defaults(func=cmd_capability)
    c = ca.add_parser("set", help="登记能力状态；Ready 必须附真实验证记录")
    c.add_argument("id")
    c.add_argument("status", choices=["pending", "ready", "unavailable", "degraded"])
    c.add_argument("--provider")
    c.add_argument("--interface", action="append", default=[])
    c.add_argument("--verification-method")
    c.add_argument("--verification-note")
    c.add_argument("--file", help="能力注册表路径")
    c.set_defaults(func=cmd_capability)

    c = sub.add_parser("setup", help="检查或完成首次安装初始化（不自动探测）")
    c.add_argument("--file", help="能力注册表路径")
    sa = c.add_subparsers(dest="action")
    check = sa.add_parser("status", help="查看当前初始化状态")
    check.add_argument("--route", help="仅展示用户选择的路线")
    check.set_defaults(func=cmd_setup)
    complete = sa.add_parser("complete", help="在最低能力集均已验证后完成初始化")
    complete.add_argument("--route", required=True, help="用户选择的生产路线名称")
    complete.add_argument("--require", action="append", required=True, help="该路线必需且已验证的能力 ID，可重复")
    complete.set_defaults(func=cmd_setup)
    c.set_defaults(func=cmd_setup, action="status")

    rev = sub.add_parser("review", help="Critic 内部审核（与用户 G01/G02 闸门分离）")
    ra = rev.add_subparsers(dest="action", required=True)
    c = ra.add_parser("add", help="对产物当前版本记录内部审核")
    c.add_argument("gate", choices=["G01", "G02"])
    c.add_argument("artifact")
    c.add_argument("decision", choices=["pass", "fail", "blocked"])
    c.add_argument("--reviewer", default="Critic")
    c.add_argument("--issue", action="append", default=[])
    c.add_argument("--note")
    c.add_argument("--root", default=str(default_projects_root()))
    c.add_argument("--project")
    c.set_defaults(func=cmd_review)
    c = ra.add_parser("status", help="查看当前有效的内部审核")
    c.add_argument("gate", nargs="?", choices=["G01", "G02"])
    c.add_argument("--root", default=str(default_projects_root()))
    c.add_argument("--project")
    c.set_defaults(func=cmd_review_status)

    c = sub.add_parser("decision", help="记录主题托管模式的 Agent 决策（不是用户通过）")
    c.add_argument("gate", choices=["G01", "G02"])
    c.add_argument("summary")
    c.add_argument("--reason", required=True)
    c.add_argument("--root", default=str(default_projects_root()))
    c.add_argument("--project")
    c.set_defaults(func=cmd_decision)

    sub.add_parser("list", parents=[common], help="列出所有项目").set_defaults(func=cmd_list)
    sub.add_parser("stages", help="列出阶段目录（地图）").set_defaults(func=cmd_stages)

    c = sub.add_parser("enter", parents=[common], help="进入、重入或返回某个阶段")
    c.add_argument("stage")
    c.add_argument("--task", help="在这个阶段正在执行的任务")
    c.add_argument("--reason", help="返回或重入的原因")
    c.set_defaults(func=cmd_enter)

    c = sub.add_parser("done", parents=[common], help="把某个阶段标记为完成")
    c.add_argument("stage")
    c.add_argument("--note")
    c.add_argument("--force", action="store_true", help="连同该阶段未解决的等待事项一起关闭")
    c.set_defaults(func=cmd_done)

    c = sub.add_parser("rework", parents=[common], help="记录一轮返工")
    c.add_argument("stage")
    c.add_argument("--note", help="要修的问题")
    c.add_argument("--reason", help="超过默认轮数时的调整理由")
    c.add_argument("--by", default="Agent")
    c.set_defaults(func=cmd_rework)

    c = sub.add_parser("gate", parents=[common], help="记录人工闸门的结论")
    c.add_argument("gate", help="G01 / G02 / G03")
    c.add_argument("decision", help="pass / revise / reject")
    c.add_argument("--comment", help="用户的意见（必填）")
    c.add_argument("--return-to", help="否决时指定的返回阶段")
    c.set_defaults(func=cmd_gate)

    c = sub.add_parser("wait", parents=[common], help="记录等待用户确认的事项")
    c.add_argument("action", choices=["add", "resolve"])
    c.add_argument("text")
    c.set_defaults(func=cmd_wait)

    for name, func, h in (("next", cmd_next, "记录下一步执行计划"),
                         ("mode", cmd_mode, "记录当前使用的生产模式"),
                         ("task", cmd_task, "记录当前阶段正在执行的任务"),
                         ("note", cmd_note, "记录一条自由备注")):
        c = sub.add_parser(name, parents=[common], help=h)
        c.add_argument("text")
        c.set_defaults(func=func)

    # 有二级子命令的命令，公共参数挂在二级子命令上，这样“artifact add ... --project X”才能被识别。
    a = sub.add_parser("artifact", help="登记、查看、更新产物")
    aa = a.add_subparsers(dest="action", required=True)
    c = aa.add_parser("add", parents=[common], help="登记产物（文件必须已经存在）")
    c.add_argument("paths", nargs="+")
    c.add_argument("--stage")
    c.add_argument("--role", default="Agent")
    c.add_argument("--kind")
    c.add_argument("--status", default=None, choices=ARTIFACT_STATUSES,
                   help="不填则：新登记为 draft，重复登记保留原状态")
    c.add_argument("--note")
    c.set_defaults(func=cmd_artifact_add)
    aa.add_parser("list", parents=[common], help="列出已登记的产物").set_defaults(func=cmd_artifact_list)
    c = aa.add_parser("set", parents=[common], help="更新某个产物的状态")
    c.add_argument("path")
    c.add_argument("--status", required=True, choices=ARTIFACT_STATUSES)
    c.add_argument("--note")
    c.set_defaults(func=cmd_artifact_set)

    c = sub.add_parser("version", help="版本管理")
    va = c.add_subparsers(dest="action", required=True)
    c = va.add_parser("new", parents=[common], help="基于现有文件创建下一个历史版本，旧版本保留")
    c.add_argument("path")
    c.add_argument("--empty", action="store_true", help="创建空文件而不是复制内容")
    c.add_argument("--note")
    c.set_defaults(func=cmd_version_new)

    c = sub.add_parser("status", parents=[common], help="查看工作流状态（中断恢复时先看这个）")
    c.add_argument("--json", action="store_true")
    c.add_argument("--check", action="store_true", help="同时做完整性校验")
    c.set_defaults(func=cmd_status)
    c = sub.add_parser("knowledge", help="查看与校验知识层（类型 / 引擎 / 角色）")
    ka = c.add_subparsers(dest="action", required=True)
    c = ka.add_parser("list", help="列出档案")
    c.add_argument("--kind", choices=["types", "engines", "roles"])
    c.set_defaults(func=cmd_knowledge)
    c = ka.add_parser("show", help="查看一份档案")
    c.add_argument("target", nargs="?")
    c.add_argument("--kind", choices=["types", "engines", "roles"])
    c.set_defaults(func=cmd_knowledge)
    ka.add_parser("check", help="校验知识层完整性").set_defaults(func=cmd_knowledge)

    sub.add_parser("brief", parents=[common], help="一页纸：当前阶段、该读的规程、等待事项、下一步").set_defaults(
        func=cmd_brief)
    sub.add_parser("check", parents=[common], help="校验项目完整性").set_defaults(func=cmd_check)
    sub.add_parser("sync", parents=[common], help="重新生成状态页并对齐记录（不改动创作文件）").set_defaults(
        func=cmd_sync)
    return p


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except VideoflowError as e:
        print(f"错误：{e}", file=sys.stderr)
        return 2
    except OSError as e:
        # 磁盘、占用、路径过长之类的系统错误：说清楚是哪一步，不输出一大段内部堆栈。
        print(f"系统错误：{e.strerror or e}（{getattr(e, 'filename', '') or ''}）。"
              "之后运行 check 查看项目记录是否完好。", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
