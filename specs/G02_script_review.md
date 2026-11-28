# G02 Human Gate 02：脚本终审

依据：记录 001 · 第 5 步；记录 008 的“最终决定权在人”。
性质：**人工闸门**。只有用户能决定脚本是否通过。

## 这一步要解决什么

- 脚本能不能进入分镜与制作。
- 用户提出的修改是否都落实。

## 做法

1. 提交给用户的材料：完整脚本、自审结论（10 条逐条结果）、来源清单、需要提醒的争议或不确定性。
2. 明确问：通过、还是要改哪几处。
3. 用户提修改：
   - 用 `version new 03_Script/script_v01.md` 生成新版本，在**新版本**上改，旧版保留。
   - 改完在 `script_review.md` 里记录“意见 → 改动 → 位置”。
   - 改完再提交，直到用户明确确认。
4. 用户确认后：
   - 把确认版另存为 `03_Script/script_final.md`（用 `version new` 后改名为 `script_final.md`，或用复制后命名，确保 `_final` 就是用户确认的那一版）。
   - 登记为 `final`，记录闸门结论。

## 记录

```bash
python -m videoflow gate G02 pass --comment "可以，就这版"
python -m videoflow gate G02 revise --comment "第二段数据太旧，换 2024 年后的"
python -m videoflow artifact set 03_Script/script_final.md --status final
```

修改轮次用 `rework G02 --note "…"` 记录；超过 3 轮仍未通过时，说明卡在哪、给两个可选方案，交用户定。

## 注意

- 不要用“我已经改好了”代替用户的确认。
- 用户说“差不多了”但没明确通过时，问一句“是否就按这一版定稿”。
- 通过后 `script_final.md` 不再改动；后续要改，先问用户，再走新版本。
