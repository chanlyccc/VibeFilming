# 历史音乐项目恢复

适用于项目现有 `director_plan.music_direction` 已绑定旧版音乐剪辑和证据包，并且本次继续原剪。保留同一 `music_id`、已锁定的区间、用户授权和任务状态。

- `music_director(action=prepare)` 需要音频或有音轨的视频。现有证据仍适用时沿用 `analysis_id`。补齐视觉证据后用 `import_evidence` 导入，再用 `plan` 保存选段。音频单独输入时可以传 `videos=[]`。
- `generation_requirements` 保存补镜头要求和帧范围。另使用应用实际可用的生成工具，登记返回的片段并复核源动作。干净计划校验只接受原速及空 `effects`。预处理画面后需重新索引、更新锚点并保留原速音乐主轨。
- 用 `preview` 看接缝、查动作和听卡点，再用 `render` 回写项目。历史详情在主工作台的「历史音乐工作台」打开。已有验证过的旧版输出可以用 `scripts/build_music_report.py --project <music_id>` 导出。
