# VF 2.0 分阶段实现计划

VF 2.0 复用现有影片项目和七个制作阶段。素材理解与音频理解在同一项目内并行执行。剧本消费创作含义，导演规划同时消费剧本和带时间码的分析数据。镜头逐个选择执行路线，生成后的片段、字幕与音轨按同一份剪辑时间轴交付。 [整体架构图](vf-2-architecture.html) · [现有总控制作流程](../skills/skill_movie/SKILL.md#流程)

## 现有代码与接入点

| 模块 | 现有能力 | VF 2.0 接入点 |
|---|---|---|
| [`film/studio.py`](../film/studio.py#L3101) · [`film/workspace.py`](../film/workspace.py#L52) | 同项目素材上传、音频参考类型、项目状态 | 沿用上传入口，记录音频用途、源文件和选段。给素材分析与音频分析各自记录执行状态。 |
| [`film/reference_breakdown.py`](../film/reference_breakdown.py#L799) · [`film/film_sdk.py`](../film/film_sdk.py#L384) | 参考视频拆镜、图片与视频理解 | 负责视觉与文本一侧的素材事实和可用镜头，给汇总步骤提供结果。 |
| [`music_analyze`](../film/tools.py#L2210) · [`beat_sync.analyze`](../film/beat_sync.py#L34) · [`music_agent.inspect_media`](../film/music_agent.py#L277) | MP3/WAV 解码、节拍和起音候选、频带特征、原曲和选段时间对应。现有子流程在本地模型可用时可做候选转写。 | 在写剧本前启动音频分析。加入乐句与结构判断、带依据的情绪解读、歌词来源及对齐状态。 |
| [剧本 Skill](../skills/skill_script/SKILL.md#职责) · [导演 Skill](../skills/skill_director/SKILL.md#执行合同) · [`artifact_contracts.py`](../film/artifact_contracts.py) | `script.md`、`director_plan.json` 和既有产物合同 | 剧本接收音乐语义。导演接收带时间码的事件，并扩展现有 `music_direction` 引用和合成计划。 |
| [`film/video_models.py`](../film/video_models.py#L153) · [`gen_video_t2v`](../film/tools.py#L1465) · [`query_video_task`](../film/tools.py#L1722) | 普通视频模型能力、稳定生成单元 ID、提交、查任务及回收视频 | 保留普通模型执行链。在单元级选择引擎后，仅将普通生成单元送入这条路。 |
| [`music_agent.generation_requirements`](../film/music_agent.py#L222) · [`ga.code_run`](../ga.py#L11) | 已能登记生成、复用或代码镜头需求。项目也有通用代码执行入口。 | 复用需求表和任务身份，给 Code2Video 新增专用渲染适配层。现有需求表只规划生成，实际提交和回收仍须接通。 |
| [`video_concat`](../film/tools.py#L1976) · [`film/film_sdk.py`](../film/film_sdk.py#L1183) · [`audio_process`](../film/tools.py#L2150) · [`workflow_canvas.py`](../film/workflow_canvas.py#L287) | FFmpeg 裁切、拼接、铺音与混音，现有片段和合成旁车、画布状态 | 增加整片帧计划执行、Code2Video 字幕与切点渲染调用，以及最终文件实测。 |

## 第一阶段 · 同一项目内并行分析

从 Studio 原入口创建或打开影片项目。保留现有 `breakdown → story → entity → asset → animate → compose → review` 状态，前置分析里增加可独立完成的素材理解和音频分析任务。任一分支可按文件与设置重新分析，汇总时只等待当前任务需要的结果。单纯上传一首歌也走这个入口，可直接进入音乐分析和后续剧本。

建议新增一份版本化的 `analysis.json`，引用现有视觉拆镜产物和音频事件表。音频记录素材 ID、用途、分析方法、段落、情绪依据、事件 ID、原曲时间和可核查状态。纯音乐和带歌词的音乐共同分析节拍、起音、停顿、音色和段落。有歌词时优先使用用户提供的文本或时码，否则可转写，保留校对和对齐状态。弱节拍素材可使用有依据的乐句或段落边界；参考音频的语义也可用于创作。

**验收** 同一项目能接收纯音乐、带歌词歌曲、仅视觉素材及音视频混合输入，分析产物可追溯到源文件。替换音乐时旧时间码能被识别为过期，旧项目的素材流程能继续读取。 

## 第二阶段 · 把分析传进剧本和导演计划

沿用 `script.md`，把音乐情绪、段落关系和可用的歌词含义交给剧本。导演节点直接读取分析 JSON 和剧本，选取有表达价值的事件，规划镜头、动作落点、停留和字幕。 `director_plan.json` 保留 v1 合同和 `composition` 字段，通过扩展引用记录音轨、选段、输出帧率、事件 ID、目标帧、镜头区间和字幕区间。

选定成片音轨后，若原速播放，目标帧等于「音轨在成片的起点 + 原曲事件时间 − 原曲选段起点」乘输出帧率后统一取整。每个点从绝对时间独立换算。镜头生成后复测动作实际出现的位置，供成片裁切使用。用于风格参考的音乐只影响创作意图，帧级对齐以实际采用的音轨为准。

**验收** 同一事件能从原曲时间追溯到导演计划和目标帧。裁掉原曲前 4 秒时，原曲 16 秒的事件对应成片 12 秒。无配乐项目按既有分镜时序执行。

## 第三阶段 · 素材准备与逐镜路由

在导演计划和素材准备完成后，为每个生成单元记录所需资产、目标时长、能力要求、采用的路线及原因。

- **普通视频模型**承担真实人物、自然画面和复杂表演。沿用 `gen_video_t2v → query_video_task`，保留项目里的模型选择、能力校验和预算。真实动作卡点在片段返回后量测。
- **Code2Video**承担需要精确控制的图表、标题、产品标注、UI 或节拍动效。建议新增 `render_shot` 适配入口，接收固定尺寸、帧率、目标帧数和素材引用，回传预览、视频及实际媒体信息。以公开的 SenseNova Code2Video 作为首个候选，模型服务与渲染执行分别配置，执行器在项目隔离目录运行。 [上游模型与部署说明](https://github.com/OpenSenseNova/SenseNova-6.8-Code2Video/blob/main/README.zh-CN.md) · [上游逐帧渲染说明](https://github.com/OpenSenseNova/SenseNova-6.8-Code2Video/blob/main/skills/code-video/SKILL.md)
- **已有素材可直接复用**。与生成结果一起归一为片段记录，包含单元 ID、引擎或来源、路径、实际帧数、可用入出点及动作锚点。两类生成都按稳定单元 ID 登记任务及结果，失败后可单元级恢复。

**验收** 同一影片可以混用普通视频与 Code2Video 镜头，每段可追溯路线并独立重试，保留普通模型选型和预算的现有行为。

## 第四阶段 · 整片合成时再次调用 Code2Video

`compose` 读取已采用片段、导演 JSON 和选定音轨，形成唯一的执行时间轴。FFmpeg 执行裁切、拼接、铺音或混音以及最终编码。Code2Video 在**这个合成环节**通过建议新增的 `render_layer` 入口，按整片帧渲染对白字幕、文案、选用的歌词字幕、切点转场及动效，返回可合入整片的图层或转场片段。硬切和转场的起止由同一份计划控制，现有 FFmpeg 合成负责落地采用的画面次序。重叠转场的时长要纳入计划，字幕与音频仍按成片帧定位。 [现有合成执行与审查](../skills/skill_movie/SKILL.md#合成执行合同) · [上游音乐对齐做法](https://github.com/OpenSenseNova/SenseNova-6.8-Code2Video/blob/main/skills/code-video/crafts/music-and-beat-sync.md)

**验收** 一条时间轴可合成两种生成方式的镜头，并混合所选音乐与需要保留的对白或环境音。解码验证指定切点、字幕首尾、音轨偏移和时长。修改一条字幕时，可用同一组片段重新合成。

## 第五阶段 · 在 Studio 完成验收与回归

在现有工作流画布展示两路分析的关系、每个镜头选用的路线和合成阶段的字幕调用。用纯音乐、有歌词歌曲和无配乐项目各走一次，覆盖用户提供歌词时码、弱节拍、选段偏移、普通与代码镜头混剪、失败重试和字幕改字。先验收画面与字幕是否在计划帧，再试听检查所选卡点和歌词对齐是否合适。单独记录上游生成调用、渲染和成片审查的结果。

## 本次实测 · 《Carefree》

用 Kevin MacLeod 的纯音乐《Carefree》做离线基线测试。分析原曲前 20 秒，复用 1.0 的 `beat_sync.analyze`，估计 **96.598 BPM**，得到 **31 个节拍候选**和 **111 个起音候选**。取原曲第 4 至 16 秒，手动选三个检测到的候选，交给现有 FFmpeg 拼接与铺音工具。画面使用四个本地测试片段，配一条由测试代码按帧渲染的字幕。 [曲目来源](https://www.incompetech.com/music/royalty-free/index.html?isrc=USUAN1400037) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

| 检查项 | 实际结果 |
|---|---|
| 成片时长 | 12 秒，30 fps，共 360 帧 |
| 三个镜头切点 | 计划和解码结果均为第 97、191、284 帧 |
| 测试字幕 | 计划和解码结果均在第 191 帧出现、第 221 帧退出 |
| 最终音轨 | 与选段音轨在 8 kHz 解码波形互相关下测得 0 ms 偏移 |
| 现有回归 | 节拍、音乐规划、普通视频模型选型、片段接缝和 Studio 项目入口共 28 项通过 |

本次验证的是候选时间码换算、素材拼接、字幕首尾和铺音的执行精度，节拍数字仍是算法估计。普通视频模型和上游 Code2Video 的真实调用、歌曲语义理解与歌词转写留在后续集成验收。 12 秒实测试片（完整工程中的 `outputs/vf2-architecture-smoke/carefree-sync-preview.mp4`） · 解码验证数据（完整工程中的 `outputs/vf2-architecture-smoke/verification.json`）
