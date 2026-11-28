"""阶段目录。

阶段编号只是标签，不是顺序约束。Agent 可以按需要进入、重入或回到任何一个阶段。
每个阶段的名称与出处来自 `docs/planning/项目记录.md`，不得随意改动。
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Stage:
    id: str
    title: str
    main_output: str
    directory: str
    source: str
    gate: bool = False
    spec: str = ""


STAGES = (
    Stage("S00", "环境与工具检查", "工具清单快照", "00_Project", "记录 010 · 10.4",
          spec="specs/S00_env.md"),
    Stage("S01", "选题与目标定位", "creative_directions.md", "02_Creative", "记录 001 · 第 1 步",
          spec="specs/S01_topic.md"),
    Stage("S02", "初步资料研究", "initial_research.md", "01_Research", "记录 001 · 第 2 步（前半）",
          spec="specs/S02_initial_research.md"),
    Stage("G01", "Human Gate 01：审核选题、创意讨论、确定方向", "selected_direction.md", "02_Creative",
          "记录 001 · 第 3 步", gate=True, spec="specs/G01_review.md"),
    Stage("S03", "深入资料研究", "deep_research.md 与研究档案", "01_Research", "记录 006、007",
          spec="specs/S03_deep_research.md"),
    Stage("S04", "脚本创作", "script_final.md", "03_Script", "记录 008",
          spec="specs/S04_script.md"),
    Stage("G02", "Human Gate 02：脚本终审", "闸门结论", "03_Script", "记录 001 · 第 5 步", gate=True,
          spec="specs/G02_script_review.md"),
    Stage("S05", "导演构思、视觉设定、分镜、资源规划", "storyboard_final.md", "04_Directing",
          "记录 008 · 第四、五节", spec="specs/S05_directing.md"),
    Stage("S06", "素材与镜头生成", "generated_clips/", "06_Production", "记录 001 · 第 7 步",
          spec="specs/S06_generation.md"),
    # 工程补充（2026-11-28，用户确认）：素材生产完成后的模板渲染合成阶段，
    # 调用独立模块 video_engine（提取自 Pixelle-Video，Apache-2.0）。非闸门，可跳过。
    Stage("S06R", "模板渲染合成（video-engine）", "render_report.json 与渲染成片", "07_PostProduction",
          "工程补充 · video-engine 集成方案（docs/video-engine提取与集成方案.md）",
          spec="specs/S06R_render.md"),
    Stage("S07", "剪辑与后期合成", "editing_project/", "07_PostProduction", "记录 001 · 第 8 步",
          spec="specs/S07_editing.md"),
    Stage("S08", "质量检测与返工", "quality_report.md", "08_Quality_Check", "记录 001 · 第 9 步；Quality Engine",
          spec="specs/S08_quality.md"),
    Stage("G03", "Human Gate 03：最终审核与多平台交付", "final_video", "09_Final", "记录 001 · 第 10 步", gate=True,
          spec="specs/G03_delivery.md"),
)

STAGE_BY_ID = {s.id: s for s in STAGES}
STAGE_IDS = [s.id for s in STAGES]
STAGE_INDEX = {s.id: i for i, s in enumerate(STAGES)}
GATE_IDS = [s.id for s in STAGES if s.gate]

# 记录 003 + 005 的十种视频类型。类型档案的内容在知识层（实施步骤 2）实现。
VIDEO_TYPES = (
    ("01", "热点资讯与营销传播类"),
    ("02", "科普知识与教育类"),
    ("03", "纪录片与深度解说类"),
    ("04", "文化艺术与作品赏析类"),
    ("05", "故事与剧情创作类"),
    ("06", "生活与生活方式类"),
    ("07", "产品测评与消费推荐类"),
    ("08", "游戏与娱乐类"),
    ("09", "数据分析与观点评论类"),
    ("10", "音乐与视觉艺术类"),
)

STATUS_LABELS = {
    "pending": "待执行",
    "in_progress": "进行中",
    "waiting_user": "等待用户",
    "rework": "返工中",
    "done": "已完成",
}

# 自动返工的默认轮数上限。这是建议值：Agent 可以按问题性质调整，调整时写明理由。
DEFAULT_REWORK_LIMIT = 3
