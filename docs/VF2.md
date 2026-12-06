# 镜律 CineTakt 2.0

从原有的 Studio 工作台上传素材，用同一次对话完成制作。可以上传纯音乐、带歌词的音乐、画面素材或它们的组合。现有母片复刻、锁定原音轨和项目执行模式沿用 1.0 的流程。 [查看整体架构](vf-2-architecture.html)

## 使用

1. 启动原入口 `python agentmain.py`，在 Studio 上传素材并说明目标。需要本地音频分析和代码渲染时，安装项目的 `rhythm` 依赖。
2. 在需求里说明音乐的用途。它可以只是情绪参考，也可以指定为成片音轨并选择区间。需要歌词字幕时，提供校对过的文字或时间码；自动转写出来的字幕会保留候选身份，交付前需要核对。
3. Studio 的「剪辑」工作区同时显示素材库、成片预览、检查器和时间轴。时间轴的画面、字幕与解码音频对齐。可拖动标尺定位、逐帧复核、缩放时间轴，或查看 Director Plan 的选型、分镜和源片段。「流程」页保留所有阶段与回执，「导演对话」可发起制作和修改。
4. 用「导出」下载 MP4、SRT 或离线 HTML ZIP。解压后直接打开 `index.html`，可离线播放并查阅镜头、剧本、计划和审查记录。 `delivery_manifest.json` 指向实际交付片和审查记录。

普通视频继续使用项目现有的 Seedance 配置、任务 ID、预算和查询入口。VF 2.0 自带本地 Code2Video 渲染器，使用导演生成的结构化场景描述渲染标题、图表、节拍动效和图片层，并在整片合成时渲染字幕和切点动效。发布包采用本地实现，SenseNova 权重和服务未打包。中文渲染可用 `VIBEFILMING_CODE_FONT` 指定本机字体。

歌词转写用可选的 `faster-whisper` 和本地模型，可通过 `VIBEFILMING_WHISPER_MODEL` 指向已安装的 CTranslate2 模型目录。只有用户提供歌词或已配置本地转写时才会产出词句；节拍和段落分析仍可独立运行。

## 混合渲染与导演选型

编导先调用 `vf2_renderer_inventory`。项目缺少实渲预检时，传 `verify_local=true` 生成可绑定的 `renderer_catalog`。每镜的 `tool_choice` 记录工具、建模任务和选型依据，对应 `production.shots` 的实际执行路线。计划可绑定已有分镜图片。在 `vf2_render_shot` 中确认独立 MP4，镜头通过后再交给 `vf2_compose` 统一铺音、加歌词和剪辑。

| 导演选择 | 执行输入 |
|---|---|
| Blender | `code.kind=blender`，项目内 `.blend`，可选 `workbench`、`eevee`、`cycles_cpu` 或 `cycles_metal`。后两项使用 Cycles，Metal 需要支持的设备。设定渲染比例和采样。 |
| Three.js | `code.kind=canvas`、`code.renderer=threejs`，项目 HTML 实现 `vf2Init` 和 `vf2RenderFrame`，离线注入本地 Three.js |
| Canvas 2D | `code.kind=canvas`、`code.renderer=canvas`，按同一帧约定制作信号、屏幕及平面图形 |
| 原生 WebGL | `code.kind=canvas`、`code.renderer=webgl`，同一帧约定，自定义着色器 |
| Seedance | `route=video`，按项目确认的模型和镜头参数提交，记录原任务 ID |
| Code2Video 合成 | 同一时间轴上的片名、歌词、其他文字及切点效果 |

Blender 可从 PATH、`VIBEFILMING_BLENDER_BIN` 或项目内便携版发现。仓库自带 Three.js 独立构建；也可使用 `VIBEFILMING_THREE_JS` 指定的独立浏览器构建，也可放在 `outputs/vf2-renderer-tools/three/three.min.js`。浏览器分支需要本机 Playwright Chromium。执行 `PYTHONPATH=. python scripts/verify_vf2_renderers.py 项目内能力清单路径.json` 可实测 Blender、Three.js、Canvas、WebGL 与混合合成。内存有限时先验证输出尺寸，按镜头顺序逐个渲染，保留选定的帧缓冲与分辨率参数。EEVEE 与 Cycles 使用 PNG 中间帧。需要保留更多编码细节时，可在导演制片计划填入 `encoding_crf`（12–30），本地场景、合成和字幕输出采用同一质量设置。

### 镜头内音乐驱动

1. 在 `analyze_project_inputs` 的音频条目中选择 `role: "soundtrack"`。给 `lyrics` 填入原词并启用 `align_lyrics` 后，本地 faster-whisper 可为文本与演唱一致且位置唯一的句子补候选词级时间。既有歌词和已给定的时间码照用，难以定位的句子留待核对。可通过每行的 `words` 传入校对过的 `text`、`start_s`、`end_s`。
2. 所有时间使用原曲秒数。`beats_s` 与 `downbeats_s` 接收校对过的节拍和小节首拍，也可用 `meter` 的 `beats_per_bar` 和 `first_downbeat_s` 从节拍网格推导强拍候选。`stems.drums`、`stems.vocals` 可引用已登记的鼓和人声分轨，每轨的 `offset_s` 表示该分轨第 0 秒在原曲上的有符号时间。只有混音时，鼓类事件按瞬态频带给出候选，人声事件可使用歌词词头。事件自带来源，方便审片时核对。
3. 在 `vf2_plan` 给 Canvas、Three.js 或 WebGL 镜头设 `music_reactive: true`。`music_actions` 把角色动作或效果名称绑定到 `analysis.json` 中的事件，如 `{"id":"信号归位","event":"lyric-word-0010"}`。镜头结束用 `end_event` 时，可加 `end_snap: "beat"` 或 `"downbeat"`，将切点移到不晚于锚点的最近拍点。Studio 检查器可查看实际切点事件并点击音乐动作定位。
4. 场景实现 `vf2RenderFrame(localFrame, music)`。`music.frame` 是成片绝对帧，`music.sourceTime` 是当前原曲秒数。`beat`、`downbeat`、`onset`、`kick`、`snare`、`hat` 和 `vocal` 各含 `hit`、衰减 `pulse` 和可用时的 `phase`。`lyric` 含当前歌词行及各词的 `active` 和 `progress`，`actions` 按名称提供 `hit` 和 `elapsedFrames`。`vf2Init(spec)` 的 `spec.music` 可读取编译数据。用传入帧计算画面，逐帧复核时可直接跳到任意帧。
5. 可将[示例场景](../assets/vf2_music_scene.html)复制到项目，从镜头的 `code.scene` 引用，并指定 `code.kind: "canvas"` 与 `code.variant: "signal"`。用 `vf2_render_shot` 渲染镜头并检查动作前后，再走 `vf2_compose`。成片可用 `lyrics_captions` 和 `caption_style: "karaoke"`，让复用画面也带逐词高亮。无词级时间的部分采用同一行的普通文字，SRT 保留逐句时间。

### 节奏重剪与动作验收

- 现成镜头的动作，用 `vf2_plan` 的 `action.event` 和 `action.observed_source_s` 对齐。剪完用 `vf2_verify_actions` 输出源动作帧、成片帧、最近画面和音乐锚点偏差。对照图可从 Studio 交付页和离线包查看。
- 用 `vf2_compare` 对照两个成片 ID。重剪在项目分支时通过 `previous_project` 指明原工程，`ranges` 选择同一时间段。对照用新版音轨。加上 `seams: []` 可按新版的原生接镜生成逐帧验收记录；旧片可直接传入 `{ "start_frame": 987, "pivot_frame": 998, "end_frame": 1012 }` 这类窗口。需要保留原曲和字幕时加 `locked_audio: true`、`locked_lyrics: true`。报告可从 Studio 的「成片交付」打开。

### 音乐接镜与回弹

在 `vf2_plan` 的前镜用 `end_event` 选当前成片音轨中的重音事件，后镜加 `transition_in`。`before_s` 和 `after_s` 定义切点两边的过渡长度，`match` 记录共用的画面线索，`center` 是归一化的画面坐标。`aperture` 从该点扩开窗口，`directional` 按 `direction` 扫过画面。可用 `tint` 指定边光，或用 `reflection` 引用项目内的已授权视频，用作过渡中心附近的第三图层。

```json
{
  "kind": "aperture",
  "before_s": 0.45,
  "after_s": 0.58,
  "match": "电车行向一致，城市天际线从同一个窗口展开",
  "center": [0.55, 0.53],
  "tint": "#6DC7C8"
}
```

制片计划的 `impacts` 可写 `[{"event":"snare-0091","kind":"scan","strength":0.85}]`。`rebound` 提供短促位移和推近，`scan` 还在窄带加入 RGB 位移。每个动效约三分之一秒，只作用于画面。合成先读取相邻源素材可用的额外帧，缺少余量时在该侧沿用边缘帧。实际余量、接镜窗和动效帧记在成片的 `picture_fx`，Studio 的时间轴及镜头检查器可以定位。编辑使用的切点、总帧数和字幕时序走原有时间轴。完整的选法和《STAY》案例见 [音乐接镜 Skill](../skills/vf2-match-cut/SKILL.md)。

### 保留画面与原曲，修订逐词高亮

`vf2_lyric_review` 的 `prepare` 列出当前成片的待复核字位，`scan` 生成局部识别候选。用 `apply` 按行号与字符位置提交已核对的决定，生成独立成片、并排对比及复核记录。母片的媒体、镜头回执和原曲音轨作为锁定输入。技术校验完成后用 `vf2_review` 记录审片结果。Studio 与离线导出的 SRT 读取对应交付版本的实际字幕行。

本地识别和分轨可按任务安装。Whisper 需要 `faster-whisper` 及上文模型目录。SenseVoice 需要 `sherpa-onnx` 和包含 `model.int8.onnx`、`tokens.txt` 的模型目录，默认查找 `outputs/local_models/sensevoice`，可用 `VIBEFILMING_SENSEVOICE_MODEL` 覆盖。`stems` 需要 `onnxruntime`、`scipy`、`librosa` 和 UVR MDX Vocals FT，默认查找 `outputs/local_models/mdx-vocals-ft.onnx`，可用 `VIBEFILMING_MDX_VOCALS_MODEL` 覆盖。模型和证据处理均可在本地完成，应用发布包不带权重。

具体参数与判断方法见 [逐词复核与锁片修订](../skills/skill_music_direction/references/lyric-review.md)。

## 项目产物

工作台从同一项目读取七个制作阶段，素材和音频完成并行分析后汇入剧本。Director Plan 的三条镜头路线汇入统一剪辑与字幕时间轴。UI 在交付上一版时标明版本变化。

从一首歌制作多源叙事 MV 时，编导可使用 [多源叙事 MV 方法](../skills/skill_music_direction/references/narrative-mv.md)。本地完整工程中的 `outputs/flammable-spark-vf2/workflow.html`保留了实际逐镜选型、原片入出点、切点和回剪后的成片，可按播放时间复核。

| 产物 | 谁使用 |
|---|---|
| `analysis.json` | 剧本和导演规划读取素材事实、音乐段落、歌词与原曲事件 |
| `script.md` | 保留既有剧本入口 |
| `director_plan.json` 的 `production` | 记录统一时间轴、每镜路线和字幕起止 |
| `shots/vf2/<镜头 ID>/job.json` | 存储片段来源、实际媒体信息和可恢复任务身份 |
| `composed/vf2-*.timeline.json` | 记录实际合成帧数、切点、字幕、音轨和片段来源 |
| `delivery_manifest.json` | 对应实际导出和审查状态 |

音频候选事件使用原曲时间。选定音轨后，导演计划把它们转换到成片的绝对帧。现有项目如有配乐、对白和环境音，是否保留由相应镜头的声音设计决定。有画面或声音变更时，旧审查状态会失效，需要重新审查受影响的版本。

## 发布验收

| 用例 | 已验证 |
|---|---|
| 纯音乐混剪 | 真实 Seedance 2.0 纸船镜头接本地 Code2Video 标题，配原曲和指定字幕。144 帧，切点在第 69 帧，字幕覆盖第 69 至 131 帧。 [成片](examples/mixed-instrumental.mp4) |
| 带歌词 | 本地转写产生两句歌词字幕，Code2Video 在第 111 帧做压暗转场。216 帧，第二句在第 112 帧出现。 [成片](examples/lyrics.mp4) |
| 无配乐 | 复用有原声的视频，再接代码结束卡。72 帧，切点在第 36 帧，保留原声。 本地文件 `outputs/vf2-release/native-audio.mp4` |
| 《火种》叙事 MV | 三部授权动态素材，配合 Blender、Three.js 和 Canvas 实渲，混剪 17 镜、1429 帧和 23 条歌词字幕。 |
| Studio 对话 | 从素材分析、定稿剧本接续到两段代码镜头和成片字幕，共 96 帧，字幕从第 48 帧出现。 本地文件 `outputs/vf2-release/studio-chat.mp4` |

各样片都在 24 fps 下独立解码核对。前三个样片与源音对照的波形偏移均测得 0 ms。新功能和现有流程的 87 项自动化回归全部通过。 完整包中的 `outputs/vf2-release/verification.json`

纯音乐为 Kevin MacLeod 的《Carefree》选段，按 CC BY 4.0 使用。歌词用例使用 Derrick Coetzee 录制的《Twinkle Twinkle Little Star》清唱选段，录音以 CC0 提供。 [Carefree 曲目](https://www.incompetech.com/music/royalty-free/index.html?isrc=USUAN1400037) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) · [清唱录音与许可](https://commons.wikimedia.org/wiki/File:Twinkle_Twinkle_Little_Star_-_sung_with_full_lyrics.ogg)

## 导演架构与人工反馈

工作台的「导演总览」与项目画布里的「导演架构」按 L0–L5 展开当前记录，原有剪辑、流程和节点画布仍可分别打开。音乐 Skills 可以把 [美术统筹](../skills/vf2-mv-art-direction/SKILL.md)、[反馈改片](../skills/vf2-mv-revision/SKILL.md)、[场内合成](../skills/vf2-scene-compositing/SKILL.md) 连同参考文档交给编导。
