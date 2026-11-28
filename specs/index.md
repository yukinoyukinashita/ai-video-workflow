# 阶段规程索引

| 阶段 | 规程文件 | 主要产物 | 依据 |
| --- | --- | --- | --- |
| S00 环境与工具检查 | `S00_env.md` | 工具清单快照、费用与网络设置 | 记录 010 · 10.4 |
| S01 选题与目标定位 | `S01_topic.md` | `02_Creative/creative_directions.md` | 记录 001 · 第 1 步 |
| S02 初步资料研究 | `S02_initial_research.md` | `01_Research/initial_research.md` | 记录 001 · 第 2 步 |
| G01 Human Gate 01 | `G01_review.md` | `02_Creative/selected_direction.md` | 记录 001 · 第 3 步 |
| S03 深入资料研究 | `S03_deep_research.md` | `01_Research/deep_research.md` 及研究档案 | 记录 006、007 |
| S04 脚本创作 | `S04_script.md` | `03_Script/creative_outline.md`、`script_*.md` | 记录 008 |
| G02 Human Gate 02 | `G02_script_review.md` | 闸门结论、`script_final.md` | 记录 001 · 第 5 步 |
| S05 导演构思与分镜 | `S05_directing.md` | `04_Directing/` 下六项交付物 | 记录 008 · 第四、五节 |
| S06 素材与镜头生成 | `S06_generation.md` | `05_Assets/`、`06_Production/` | 记录 001 · 第 7 步 |
| S06R 模板渲染合成（可跳过） | `S06R_render.md` | `07_PostProduction/render_intermediate/`、渲染成片 | 工程补充 · video-engine 集成方案 |
| S07 剪辑与后期合成 | `S07_editing.md` | `07_PostProduction/`、`09_Final/` 候选 | 记录 001 · 第 8 步 |
| S08 质量检测与返工 | `S08_quality.md` | `08_Quality_Check/quality_report.md` | 记录 001 · 第 9 步；Quality Engine |
| G03 Human Gate 03 | `G03_delivery.md` | 交付包与平台版本 | 记录 001 · 第 10 步 |

## 怎么用

1. 先 `python -m videoflow brief --project <项目>`，看当前阶段、待确认事项、下一步。
2. 打开对应阶段的规程，按里面的“输入 → 做法 → 产物 → 展示 → 记录”执行。
3. 规程与策划冲突时以策划为准，并在对话里说明冲突；规程里标「工程补充」的内容可以按情况调整。
4. **G02 之后默认自主推进**：S05 到 S08 由 Agent 自己做完，只有五类情况停下——可能花钱、素材授权或要发布、要改动用户已确认的内容、G03、Agent 判断无法可靠完成。

## 阶段之外还会用到的文件

- `specs/_common.md`：所有阶段共用的规则（记录、展示、费用、网络、版权、版本、事实、说话方式）。
- `specs/_assets.md`：素材与来源管理（生成、他人视频、代码图表、第三方平台、配音、字幕），含素材台账字段与组装约定。
- `types/type_NN.json`：当前视频类型的创作规范（结构、吸引力技巧、深度/温度/高度、Agent 职责、研究来源）。
- `engines/*.json`：五个可调用能力模块（Hook、Knowledge、Emotion、Visual、Quality）。
- `roles/*.md`：七个角色的职责与接口。
- `.workbuddy/skills/video-workflow/SKILL.md`：编排入口（怎么在对话里跑整个流程）。
