"""从 shot_data.json 生成分镜表（md）与镜头清单（csv），保证两份产物一致。"""
import csv
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent
DATA = BASE / "shot_data.json"


def tc(sec):
    m, s = divmod(sec, 60)
    return f"{int(m)}:{s:05.2f}"


METHOD_CN = {"static": "程序绘静帧+推拉", "anim": "程序绘帧序列", "ai": "AI 生成氛围图"}


def main():
    d = json.loads(DATA.read_text(encoding="utf-8"))
    shots = d["shots"]

    # ---- CSV ----
    cols = ["镜头编号", "段落", "入点", "出点", "时长(秒)", "对应脚本", "画面描述",
            "景别", "运镜", "视觉重点", "声音设计", "转场", "制作方式", "生成要求", "备注"]
    with open(BASE / "shot_list.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for s in shots:
            w.writerow([s["id"], s["seg"] if "seg" in s else "", tc(s["t_in"]), tc(s["t_out"]),
                        f'{s["dur"]:.2f}', s["script"], s["visual"], s["size"], s["camera"],
                        s["focus"], s["audio"], s["trans"], METHOD_CN.get(s["method"], s["method"]),
                        s["req"], s["notes"]])

    # ---- MD ----
    seg_titles = {}
    total = 0.0
    lines = ["# 分镜表 v01", "",
             f"> 画布 {d['canvas']} ｜ 共 {len(shots)} 个镜头 ｜ 总长 {tc(sum(s['dur'] for s in shots))}",
             "> 时长依据 `07_PostProduction/narration_timing.json` 实测配音，最终装配时按段内比例自动微调。",
             "> 机器可读版：`shot_list.csv`；数据源：`shot_data.json`。", ""]
    for s in shots:
        total += s["dur"]
        if s["seg"] not in seg_titles:
            seg_titles[s["seg"]] = True
            seg_names = {1: "开场：一句你答得对、却说不清为什么的话",
                         2: "泼冷水：真正的突破不是大家以为的那个",
                         3: "困境：为什么那个东西非拿掉不可",
                         4: "改动：他们做的事，粗暴得有点不讲道理",
                         5: "结果：八个人，八块卡，三天半",
                         6: "转折：真正的价值不是翻译，是能堆大",
                         7: "今天：堆到极限，开始做减法",
                         8: "三条绝活，和一个共同点",
                         9: "收尾"}
            lines += ["", f"## 段落 {s['seg']} · {seg_names.get(s['seg'], '')}", "",
                      "| 编号 | 时间 | 台词 | 画面 | 景别/运镜 | 秒 | 制作 | 声音 |",
                      "| --- | --- | --- | --- | --- | --- | --- | --- |"]
        lines.append(
            f"| **{s['id']}** | {tc(s['t_in'])}–{tc(s['t_out'])} | {s['script']} | {s['visual']} "
            f"| {s['size']}/{s['camera']} | {s['dur']:.1f} | {METHOD_CN.get(s['method'])} | {s['audio']} |"
        )
    lines += ["", "---", "",
              "## 关键镜头（用户只需看这 5 个）", "",
              "| 编号 | 为什么关键 |", "| --- | --- |",
              "| SH14 → SH23 | 全片的对照实验：前者一颗一颗亮（顺序），后者几乎同时亮（并行）。这两个镜头的节奏差，就是整片论点。 |",
              "| SH30 | 一层层叠高的塔，把\"注意力\"接到\"规模\"上，是上半段的落点。 |",
              "| SH36 | 一个小点 vs 一条占满画面的长条，一万倍差距，全片最有冲击的一屏。 |",
              "| SH42 | 896 格熄灭到只剩 16 格，是\"做减法\"唯一看得见的样子。 |",
              "| SH56 | 三张卡翻到背面写着\"未公开\"，全片的转折点。 |",
              ""]
    (BASE / "storyboard_v01.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"已生成 storyboard_v01.md（{len(shots)} 镜）与 shot_list.csv")


if __name__ == "__main__":
    main()
