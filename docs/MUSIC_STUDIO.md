# 旧版音乐剪辑与案例展示

在历史音乐工作台的「多模态分析入口」点击「用项目方舟分析画面」，即可用根配置中的 `ark.api_key` 分析当前素材。「调用独立视觉模型」和导入会话分析仍适用于其他提供方。


新片统一进入 [VF 2.0 工作台](VF2.md)。下文用于接续已绑定旧版音乐计划的项目和原有案例。

## 历史音乐项目

音乐不是单独的产品或必须选择的创作入口。用户在原 VibeFilming Studio 上传音频/视频，在同一对话中说“根据这个音频和素材去配”“缺的镜头生成”“复刻结构但改变配乐”。主 Agent 按需组合音乐、拆镜、剧本、生成、代码合成和审片能力。

新增 `music_director` 工具与自动发现的 `music-direction` 技能。音乐子任务关联原 project_id；证据存入原项目 `reviews/music_direction/`，成片进入 `composed/`，原 `director_plan.json` 增加引用，保留原复刻计划、预算和锁定字段。工作流画布增加音乐证据节点。Studio 的“查看音乐制作细节”只是当前项目的检查面板。

正常入口保持 `.venv/bin/python agentmain.py --open-studio`。本次无付费模型的集成预览运行：

```bash
.venv/bin/python scripts/start_music_feature_preview.py --port 8770
```

该命令启动真实 Studio、绑定已有舞蹈案例，但不创建 LLM 客户端；**预览中的自然语言对话暂不能执行新任务**。已完成案例的计划编辑、音乐细节、预览及导出可以实际运行。接入正常 Agent 模型后，工具和技能自动可用；本次没有消费原项目 Token，也没有声称调用了独立 GPT API。

### 已有链路与能力边界

| 请求 | 当前支持 |
|---|---|
| 参考音频 + 素材剪辑 | 本地信号分析、可选已安装 Whisper 转写、镜头库、导入/调用视觉分析、计划校验、预览、正式导出 |
| 仅音频生成新画面 | 音乐分析、带帧区间的生成/复用/代码镜头需求，回写原导演计划；主 Agent 使用原 `gen_image`/`gen_video_t2v` 执行。未进行无凭据付费生成演示 |
| 混合素材与生成 | 同一需求表标记 `reuse`/`generate`/`code`；生成后重新分析真实产物、建立执行计划，不假设模型已经精确卡点 |
| Code to Video | 共用帧时钟，确定性裁切与合成；字幕/图形层仍交由已有 `code_run` 和合成工具，干净模式不默认加效果 |
| 爆款复刻 | 原能力保留；音乐技能要求尊重源片切点等锁定合同，仅在获得改节奏授权时重排 |

视觉证据可来自当前会话或已有 VLM 工具，也可配置独立 OpenAI-compatible 视觉服务：`VF_DIRECTOR_API_KEY`、`VF_DIRECTOR_MODEL`、可选 `VF_DIRECTOR_BASE_URL`。配置只读服务端环境，不放入页面。适配器发送时间戳抽帧拼图、音乐候选事件和可用转写，响应必须通过素材区间与时间轴校验。实现参考[官方图像输入文档](https://developers.openai.com/api/docs/guides/images-vision?api-mode=chat)；本次没有可用凭据，未做远程真实调用验证。稀疏抽帧不能证明动作峰值的帧级精度。

### 本次案例与检查

`outputs/music_agent/ec0012026117/` 保存原片索引、音乐地图、会话多模态证据、10 镜头计划、30 秒预览/成片与验证 JSON。开头改用镜面自我对照；选定展开、踏水、腾空三个动作落点，腾空记录为平台区间并保留观察误差。所有输入素材来自用户提供的视频。

`smoke_tests/test_37_music_agent.py` 检查缺证据停点、素材越界、锚点漂移、计划版本失效、旧项目合同保留和工具发现。`scripts/verify_music_agent.py --source <视频路径>` 通过真实 HTTP 验证上传到正式导出的链路，不调用外部模型。浏览器检查涵盖计划编辑、错误入点拦截、镜头定位与原 Studio 嵌入。

## 面试展示

- 离线打开 `outputs/interview_showcase/index.html`，或解压 `outputs/interview_showcase.zip` 后打开包内的 `index.html`。成片、逐镜计划、验收记录和修正前后对比都在包内。
- 更新离线包时，在项目根目录运行 `.venv/bin/python scripts/package_music_showcase.py`。
- 启动集成预览后，可从 Studio 顶部「项目展示」进入 `/case.html`，也可从展示页打开剪辑工作台。

现场可以先播放《向光而行》，再看五步制作流程，最后用审片对比说明如何定位和修正一个动作落点。

早期节奏实验室仍可通过 `./ga music --port 8770` 或 `.venv/bin/python -m film.music_server` 启动，规则剪辑界面在 `/index.html`。

## 改造范围

新增 music_server 本地服务及 buildless HTML/CSS/JS 工作台，复用 beat_sync 与 film_sdk。提供独立的无 Token 音乐入口，原 Agent/Studio 入口保留。没有把现有所有业务强制替换成音乐模式。

新项目目录保留 project.json、cues.json、规则版 script.md、director_plan.json，以及每次渲染的 MP4、cues 和 edit sidecar。分析与渲染异步运行，全局一次一个处理任务。上传音乐最长 3 分钟，单个文件最大 150MB。任务状态在内存中，服务重启后进行中的任务不会恢复；项目和完成产物保存在磁盘。

本次未使用模型 API、没有提供个人 API Token。生成视频与语义剧本接入留在后续。四段草案是规则规划，不是识别出的真实音乐曲式。素材按顺序选择；前端暂不支持任意时间轴拖拽或动作识别。CLI 支持显式动作锚点。

## 依赖与参考

运行依赖：librosa、NumPy、Pillow、imageio-ffmpeg。浏览器检验另使用 Playwright，不属于产品运行依赖。

参考 Code2Video 的共享 cue map、Motif 的信号/事件/语义分层。调研 Beat This!、Remotion 与 WaveSurfer，但没有集成它们，也没有复制它们的实现。

全部展示视频均为本项目实际生成：IN ORBIT 使用 NASA 实拍并注明来源；PULSE FIELD 和 TYPE IN MOTION 全部由程序绘图。音乐来自 scripts/beat_sync_demo.py 的原创合成。AI 辅助开发贡献与上游项目贡献在展示页中区分说明。

## 验证方式

- `scripts/verify_music_studio.py`：真实 HTTP 上传、自动分析、BPM 校正、导演草案、实际渲染、Range 下载与项目恢复。
- `scripts/verify_music_browser.py`：浏览器点击演示、生成/下载计划、校正、渲染、播放与 390px 手机布局；需要单独安装 Playwright Chromium。
- `smoke_tests/test_36_music_studio.py`：节奏密度、时间覆盖、路径校验、计划持久化与缺素材错误。
- 运行结果写入 `outputs/music_studio/`，截图写入其 `qa/`。

原型的波形面板显示逐帧低频能量，不是原始 PCM 波形；段落按音乐时长和节拍分成四段，只是编辑草案。界面调整的节奏密度会同时影响计划与渲染。音乐更新或校正后需要重新生成草案。
