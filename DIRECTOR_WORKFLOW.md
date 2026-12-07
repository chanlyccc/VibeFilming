# VibeFilming 导演工作流与扩展指南

[返回 VF2.0 首页](./README.md)

## 看得见的制作过程

VF 2.0 Studio 将项目对话与实时制作工作区并排。素材与音频并行分析，在写剧本前汇总；Director Plan 逐镜决定素材复用、普通视频模型或 Blender、Three.js、Canvas、WebGL 等 Code2Video 路线。各片段进入同一帧轴剪辑、铺音和加歌词。工作台可播放成片和镜头、查看实际选型与回执、下载 SRT 及离线 HTML ZIP。 [VF 2.0 使用与架构](./docs/VF2.md)

![VibeFilming 实时工作流画布](./docs/全流程自动画布.png)

工作台保留「工作流画布」，可切回上图的节点详情。
想看从需求到成片、再到对话改片的制作记录，打开[使用示例](./demo.md)。

## 给它一个明确的修改目标

| 场景 | 可以这样说 |
|---|---|
| 换背景 | “背景改成冰雪环境，保留人物、玩法、动作、镜头、HUD 和原音轨，完整复刻。” |
| 换游戏角色 | “只换成我上传的角色设计，保持原游戏画风、背景、事件、切点和数字时机。” |
| 换核心玩法 | “非真人游戏段改成磁力打捞物资 → 净水处理 → 水上基地升级，其他内容保持。” |
| 产品广告 | “用这张冷萃咖啡产品图做一条 15 秒竖屏广告，先让我确认剧本。” |
| 自由创作 | “做一条 30 秒雨夜武侠预告，自由创作剧情，镜头节奏快、动作接触清楚。” |
| 局部修改 | “第二镜反馈太慢，压缩等待，保留接触动作，其他镜头沿用当前版本。” |

完整复刻任务锁定源片顺序、切点、画幅、字幕/HUD 时机与原音轨；
目标时长误差不超过一帧。源片中的可识别真人或疑似真人段按当前制作规则直接复用，
不送入人物参考或生成链路。不同变体从同一母片独立派生。

“高节奏”落实为压缩移动与等待、提高有效反馈频率，动作的接触与因果仍要成立。
代表段可以验证方案，整片成功必须有完整时间轴和终审证据。

## 快速开始

需要 **Python 3.10–3.13**，推荐 3.12；支持 macOS / Linux，Windows 建议使用 WSL2。
模型请求需要火山方舟 API Key，以及所选模型的访问权限。

```bash
git clone https://github.com/chanlyccc/VibeFilming.git
cd VibeFilming
bash setup.sh
```

安装脚本会创建 `.venv`、安装依赖，并生成 `vibefilming.config.json`。
打开配置填入 `ark.api_key`，保留模板中的模型字段，然后启动：

```bash
.venv/bin/python agentmain.py --open-studio
```

默认 Studio：**http://127.0.0.1:8764/**。
上传素材、选择执行模式与视频模型，再输入需求即可。画布服务默认使用端口 8765；
实际地址以终端输出为准。

| 启动方式 | 命令 |
|---|---|
| 终端 + Studio | `.venv/bin/python agentmain.py` |
| 自动打开网页 | `.venv/bin/python agentmain.py --open-studio` |
| 仅终端 | `.venv/bin/python agentmain.py --no-studio` |
| 修改 Studio 端口 | `.venv/bin/python agentmain.py --studio-port 8770` |

安装排障、远程监听与完整参数见 [SETUP.md](./SETUP.md)。

### 模型与配置

| 能力 | 配置 | 用途 |
|---|---|---|
| 文本推理 | `ark.models.text` | 理解需求、编剧、规划与调度 |
| 多模态理解 | `ark.models.vlm` | 视频拆镜、参考理解与视觉审查 |
| Seedream | `ark.models.image` | 角色、场景、产品与故事板参考 |
| Seedance | `video_2_0` / `video_2_5` | 视频生成、多模态参考及受支持的视频编辑策略 |
| BigMusic，可选 | `volc.ak` / `volc.sk` | 按计划生成 BGM |

模板已配置 Seedance 2.0 与 2.5，`ark.models.video` 指定默认模型。
只配置一个视频模型时使用该模型；同时配置时可在 Studio 按项目选择。
具体模型 ID、访问权限和能力以当前配置及提供方接口为准。

本地查看与交付无需 TOS。方舟 Files 可用于模型参考传输：
Seedance 视频输入需要有效 URL 或 `asset://` 引用，本地路径不能直接当 `video_url`；
执行器可发布私有参考并保存 sidecar。API 调用费用由模型提供方收取。

### 两种推进方式

| 模式 | 适合谁 | 行为 |
|---|---|---|
| `human_gated`，默认 | 希望先确认方向 | 拆镜完成和剧本定稿后等待确认 |
| `autonomous` | 希望自动全流程推进 | 机器校验通过后继续；遇到真实阻塞则交付现有证据 |

模式可以在 Studio 切换。两种模式采用相同的制作与验收标准。
世界观、资源名、画风、固定 UI 和禁止修改项可以写进项目规范，随项目持久保存。

## 一支可扩展的 AI 导演团队

```mermaid
flowchart LR
    U["上传素材 + 自然语言需求"] --> S["Studio / 终端"]
    S --> A["Agent：目标、状态、调度"]
    A --> K["动态 Skills：按需读取专业规则"]
    A --> T["Film 工具：自动注册 schema"]
    K --> A
    T --> M["文本 / 视觉 / 图像 / 视频模型"]
    T --> F["FFmpeg：裁切、合成、音轨、证据帧"]
    M --> P["本地项目：计划、版本、审查与产物"]
    F --> P
    P --> S
```

系统提示词维护入口、变更边界和运行原则；专业经验分散到独立 Skill；
执行工具负责参数校验、模型请求与文件落盘。任务可以因审片反馈回到某个受影响环节，
已确认的素材和镜头继续复用。

| Skill | 职责 |
|---|---|
| [拆镜](./skills/skill_breakdown/SKILL.md) | 理解母片、记录时间轴与观察事实 |
| [制作总控](./skills/skill_movie/SKILL.md) | 阶段编排、执行模式、恢复与交付 |
| [剧本](./skills/skill_script/SKILL.md) | 正式剧情、动作因果与声音内容 |
| [编导](./skills/skill_director/SKILL.md) | 镜头职责、节拍、参考与逐镜选型 |
| [音乐编导](./skills/skill_music_direction/SKILL.md) | 叙事 MV、鼓点与动作对齐、锁片逐词歌词复核、前后对比 |
| [音乐接镜](./skills/vf2-match-cut/SKILL.md) | 原生光阑和方向接镜、反射层、重音回弹与逐帧验收 |
| [街景歌词](./skills/vf2-street-lyrics/SKILL.md) · [共振排字](./skills/vf2-kinetic-type/SKILL.md) | 当前歌曲的招牌、俯冲、穿字与短高潮字影 |
| [逐词复核](./skills/vf2-locked-lyrics/SKILL.md) · [重音动作](./skills/vf2-pulse-motion/SKILL.md) | 锁片补词、动作对点、鼓击回弹 |
| [版本融合](./skills/vf2-reference-fusion/SKILL.md) · [打击垫](./skills/vf2-rhythm-pads/SKILL.md) | 参考拆解、跨版插镜、乐句循环与同帧 A/B |
| [动作故事板](./skills/skill_storyboard/SKILL.md) | 简笔画、运动箭头与关键状态 |
| [提示词工程](./skills/skill_prompt_engineering/SKILL.md) | 把计划转换为可执行的模型要求 |
| [制作审查](./skills/skill_review/SKILL.md) | 判断缺陷、定位根因与最小修复 |
| [广告](./skills/skill_ad/SKILL.md) | 产品卖点、证据与广告表达 |
| [小红书美食视频](./skills/skill_xhs_food_video/SKILL.md) | 对应内容场景的专业创作规则 |

### 新增能力，只从自己的 Skill 开始

新建 `skills/my_feature/SKILL.md`：

```markdown
---
name: my-feature
description: 当用户需要这项新能力时使用。负责输出明确的独立产物。
---

# 我的新能力

写清输入、判断规则、产物合同与验收标准。
```

下一次任务自动发现，无需改系统提示词或现有 Skill。
Skill 不互相点名调用，通过中立产物合同协作；较长的经验放在 `references/` 按需读取。
独立脚本还可声明包内 `entrypoint` 和 `requirements`，路径会经过校验。

新增原生 Film 工具使用 `@film_tool`，自动生成 schema 并挂载到 Agent。
详细规范见 [SKILLS_ARCHITECTURE.md](./SKILLS_ARCHITECTURE.md)
与 [添加工具](./film/ADDING_TOOLS.md)。

## 成片与证据，都留在项目里

```text
projects/<project_id>/
├── manifest.json         项目规范、模型、阶段、素材与预算
├── script.md             正式剧本
├── director_plan.json    编导计划与所选版本
├── materials/            用户素材、拆镜表与来源观察稿
├── entities/             角色、场景、产品与道具参考
├── shots/                故事板、关键帧与生成视频段
├── audios/               音频素材
├── composed/             合成版本与时间轴
├── reviews/              审查结论、联系表与接缝证据
└── logs/                 工具调用、模型任务与资产引用
```

根目录可通过 `VIBEFILMING_PROJECTS_ROOT` 设置，文件名以实际计划和工具返回为准。
完整母片复刻还要求保存 `full_timeline.json`、`generation_units.json`、
`review_final.json` 和 `delivery_manifest.json`，记录复用/生成范围、故事板绑定、
模型任务、所选成片与残留问题。

**可播放性、制作合同、业务验收和投放效果分别报告。**
只有完整证据支持时才标为 `passed`，受阻或未完成如实标为 `blocked` / `partial`。
项目名称里的“爆款”描述应用场景，实际转化效果需要投放数据验证。

## 验证与常见问题

### 音乐驱动混合卡点原型

支持音乐节拍分析、按帧剪辑视频素材，以及由同一音乐时钟驱动的代码动效，无需模型 API：

```bash
uv sync --extra rhythm
.venv/bin/python -m film.beat_sync --audio music.wav --clips clips.json --output outputs/edit.mp4
```

素材区间格式、手动校正节拍、动作锚点、混合样片与局限见 [音乐卡点说明](./docs/BEAT_SYNC.md)。当前是可运行原型，自动音乐结构理解和自然动作检测尚未实现。

开发时可以运行本轮采用的离线回归，涵盖软件流程与媒体约束：

```bash
.venv/bin/python -m pip install "pillow>=9.0"
.venv/bin/python -m unittest \
  smoke_tests.test_21_studio_and_skill_routing \
  smoke_tests.test_26_execution_modes \
  smoke_tests.test_27_fission_regressions \
  smoke_tests.test_30_transition_seams \
  smoke_tests.test_31_seedance_multimodal_limits \
  smoke_tests.test_32_remake_spec \
  smoke_tests.test_33_seedance_model_routing \
  smoke_tests.test_34_storage_snapshot_atomicity
```

其他模型 smoke tests 可能调用真实 API 并产生费用，运行前检查配置与测试内容。

<details>
<summary><b>视频生成很久没有返回，怎么办？</b></summary>

使用原 task ID 查询并收取结果。轮询超时只表示这次等待结束，不代表提交失败；
不要为恢复下载重复提交。未知提交结果由生成单元状态门禁阻止盲目重试。

</details>

<details>
<summary><b>换人、换景，能保证每帧完全不变吗？</b></summary>

制作合同锁定未授权的内容，并通过参考、计划与审查约束模型结果。
生成模型仍可能产生漂移，出现缺陷会如实记录。严格运动继承需要对应原片
真实参与视频参考；仅有静态图时不能承诺原运动逐帧复现。

</details>

<details>
<summary><b>能在服务器运行吗？</b></summary>

可以。Studio 和 Canvas 默认只监听 `127.0.0.1`。远程部署的监听、
代理与显式开关见 [SETUP.md](./SETUP.md)，公开访问需自行建立身份边界。

</details>

<details>
<summary><b>这个仓库和 MA 版是什么关系？</b></summary>

本仓库维护 Git 本地版，使用本地 Agent、Studio 与项目文件。
MA 版采用托管沙箱和 Session Files，并独立维护部署入口。
两版沿用同类业务 Skills 与产物合同，本仓库不携带 MA 部署包或会话路径依赖。

</details>

## 文档与贡献

- [导演使用手册](./DIRECTOR_GUIDE.md)：如何表达需求、复刻和改片。
- [启动与配置](./SETUP.md)：安装、模型、执行模式与服务器参数。
- [Skills 架构](./SKILLS_ARCHITECTURE.md)：动态发现、独立扩展与产物合同。
- [飞书机器人](./docs/SETUP_FEISHU.md)：可选的对话入口。
- [制作示例](./demo.md)：从需求到成片的记录。

欢迎带着具体问题提 [Issue](https://github.com/chanlyccc/VibeFilming/issues)，
或通过 PR 贡献独立 Skill、工具、失败案例与修复。
描述问题时提供修改目标、受影响时间段、实际偏差与必要日志；提交前移除 API Key、
私有参考链接和未经授权公开的素材。


## Music Studio：音乐优先工作台

```bash
uv sync --extra rhythm
./ga music --port 8770
```

打开 http://127.0.0.1:8770/ 进入音乐剪辑工作台。早期规则剪辑界面在 `/index.html`，可载入示例试听、生成计划与渲染。
面试展示页可在 `/case.html` 打开。离线演示时直接打开 `outputs/interview_showcase/index.html`，或解压同名 ZIP 后打开其中的 `index.html`。
也可双击 `start_music_studio.command` 启动。

支持新建项目、音乐/视频上传、节拍分析、BPM/起拍校正、四段式规则导演草案、JSON 导出、横竖屏本地渲染、MP4 下载。项目保存在 `outputs/music_studio/`，浏览器刷新可恢复最近项目。当前为单机原型，曲式识别、语义创作和自动动作定位尚未接入。

完整改造与验证记录见 [音乐工作台说明](docs/MUSIC_STUDIO.md)。
