# video_engine 渲染测试夹具

三个可复跑的 job JSON（2026-11-28 实测通过，见 `docs/测试报告.md`）。
素材以绝对路径只读引用 `VideoProjects/Project_001_城市里的候鸟/`，不改动该项目。

```bash
# 单镜（image_full 模板）
.venv/Scripts/python.exe -m video_engine render --input tests/video_engine/job_single.json

# 三镜 + BGM（image_film 模板，含时长偏差告警示例）
.venv/Scripts/python.exe -m video_engine render --input tests/video_engine/job_multi_film.json

# 原创横屏模板（custom_templates 扩展机制）
.venv/Scripts/python.exe -m video_engine render --input tests/video_engine/job_cleancard.json
```

输出与 workdir 落在 job 文件所在目录（即本目录）下的 `out/`、`work_*/`，属可再生产物，可随时清理。
失败保留与 `--resume` 的验证方法：把某镜 `audio` 改成不存在的路径跑一次（应 failed 且保留中间素材），改回后加 `--resume` 重跑（已完成镜头跳过）。
