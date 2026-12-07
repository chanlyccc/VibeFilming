# VibeFilming 2.0 · AI 音乐视频导演

[打开 Studio 在线演示](https://chanlyccc.github.io/VibeFilming/) · [English](README.en.md) · [作品放映室](docs/examples/README.md) · [本地安装](SETUP.md)

**同一句「STAY」唱了两遍，第二遍该怎么拍？** 在《末班信号》里，歌词写在站台的电子屏上。第二次唱到这个词之前，站牌先暗两帧。人声一进，四个字母和镜头一起向前冲，再各自回弹。

[![VibeFilming 2.0 剪辑工作台实屏。中央显示 STAY 字牌，下方是字幕、画面和音频波形，播放头停在第 541 帧。](docs/examples/studio-editor.jpg)](https://chanlyccc.github.io/VibeFilming/?frame=541)

**点上图，工作台就停在截图这一帧。** 按两下 ← 回到暗场，再按两下 → 看字牌亮起。想判断它和人声贴不贴，从 20.5 秒开始按空格试听。时间线是 24 fps，左右方向键每次移动一帧。[从 20.5 秒听两个词头](https://chanlyccc.github.io/VibeFilming/?frame=492) · [从电视机开场看 60 秒成片](https://chanlyccc.github.io/VibeFilming/)

### 相隔两帧，字牌发生了什么？

| 第 539 帧 · 字牌熄灯 | 第 541 帧 · 第二个 STAY 亮起 |
| --- | --- |
| [![第 539 帧的工作台监视器，屏幕留着边框，字光已经熄灭](docs/examples/stay-frame-539.jpg)](https://chanlyccc.github.io/VibeFilming/?frame=539) | [![第 541 帧的工作台监视器，四个字母撑满站牌](docs/examples/stay-frame-541.jpg)](https://chanlyccc.github.io/VibeFilming/?frame=541) |

《末班信号》有 14 个镜头，配乐采用 The Kid LAROI 与 Justin Bieber 的《STAY》（Adt Remix），保留定稿歌词字幕。点时间线上的任一镜头，就能查它的制作工具和导演选型。到 37 秒，留意车窗怎样把雨夜站台带进像素电车。[看导演画布](https://chanlyccc.github.io/VibeFilming/stay/project/direction.html) · [下载离线放映版](https://github.com/chanlyccc/VibeFilming/releases/download/showcase-v1/STAY-Halo-offline.zip)

![《末班信号》雨夜到站镜头，青蓝色列车从粉色灯箱旁驶过](docs/examples/nightline-arrival.gif)

上面是 Seedance 生成的到站镜头，站牌编号由 Canvas 叠入。后面的像素电车、液态铬轨道和三维拱廊也在同一张导演计划里。VibeFilming 把音乐、素材和剧本放进同一条制作流程，你可以听着歌指出要修改的那两秒，再按帧比较前后两版。[逐镜时间线与工具](docs/examples/nightline-cues.json) · [下载无声画面版](https://github.com/chanlyccc/VibeFilming/releases/download/showcase-v1/nightline-picture-cut.mp4)

## 戴上耳机，看两种完全不同的卡点

| PHASE / 01 · 原创电子乐 × WebGL 产品片 | SIGNAL / EARTH · 太空摄影 × 节拍剪辑 |
| --- | --- |
| [![音响组件在第二次重拍散开，冷色声场转暖](docs/examples/phase-01-drop.gif)](docs/examples/phase-01-excerpt.mp4) | [![极光与地平线交替，ORBIT 字样随乐句出现](docs/examples/signal-earth-orbit.gif)](docs/examples/signal-earth-excerpt.mp4) |
| **听 45 秒那一下。** 前一镜的隧道收成一线，低音落下，金属弧片从中心爆开，灯光切成暖色。17 个镜头由同一份 WebGL 场景绘制，配乐也是为这支片合成的。[7.5 秒有声片段](docs/examples/phase-01-excerpt.mp4) · [60 秒完整版](https://github.com/chanlyccc/VibeFilming/releases/download/showcase-v1/phase-01.mp4) | **看地球怎样越剪越快。** 开场给城市灯火留四拍；到极光段，切点收紧到一拍，四个动词依次占满画面。25.7 秒剪出 27 个切点，镜头全部来自已有的 NASA 太空摄影。[5.2 秒有声片段](docs/examples/signal-earth-excerpt.mp4) · [完整版](https://github.com/chanlyccc/VibeFilming/releases/download/showcase-v1/signal-earth.mp4) |

## 一句反馈能改到哪一帧？

「20～22 秒的 STAY 卡点不够有冲击力。」这是《末班信号》制作时的一条反馈。下面**左边是上一版，右边是定稿**。盯住第一个词头。左边的 STAY 已经亮着。右边先熄灯，再让四个字母撑满站牌。两边从同一帧起播，时间窗都是 20.50–23.00 秒。

![两版站牌同步播放，右侧在词头放大 STAY 后回弹](docs/examples/stay-word-ab.gif)

另一个难剪的地方在 **36.58 秒**。上一镜还是挂满雨滴的车窗，下一镜已经是像素电车。编导让窗柱先扫过镜头，像素街区从遮挡后露出来，列车沿同一方向接着走。这个转场可以逐帧看。[看车窗转像素电车](docs/examples/window-to-pixels.gif) · [下载原帧率 A/B](docs/examples/stay-word-ab.mp4) · [反馈改片 skill](skills/vf2-mv-revision/SKILL.md)

## 换一首自己的歌

支持纯音乐、带歌词的歌和已有的视频素材。在 macOS 或 Linux 上准备 Python 3.10–3.13，然后运行：

```sh
git clone https://github.com/chanlyccc/VibeFilming.git
cd VibeFilming
bash setup.sh
```

在生成的 `vibefilming.config.json` 里填一次 **`ark.api_key`**，即可供已开通的方舟文本、视觉、Seedream 和 Seedance 模型共用。运行 `.venv/bin/python agentmain.py --open-studio`，上传一首歌，试试这个 brief：

> 做一支 15 秒的夜班车 MV。前四拍留在车窗外，副歌第一拍穿过玻璃进到车厢。让歌词出现在车内电子屏上。先给我看分镜和预定切点。

Studio 会把音频和画面分析汇总到 `analysis.json`，再写剧本。Director Plan 为每镜选素材、视频模型或代码渲染器。你可以在画布里检查它为什么这么选，最后导出 MP4、SRT 和离线放映包。[制作流程](docs/VF2.md) · [接口与凭据](docs/API.md)

想先体验一次本地出片，安装后可以直接运行这个免云端 key 的例子。它生成测试素材、渲染标题、合成字幕，然后改一次字幕并核对镜头复用。

```sh
.venv/bin/python -m unittest smoke_tests.test_39_vf2_production.VF2ProductionTests.test_renders_mixed_routes_and_reuses_shots_when_caption_changes
```

## 接着看

- **做美术和镜头**　[雨夜与液态铬的 Key Art](docs/examples/README.md#末班信号) · [PHASE / 01 的 WebGL 场景源码](docs/examples/phase-scene.html) · [场内合成 skill](skills/vf2-scene-compositing/SKILL.md)
- **接入自己的工具**　[导演工作流](DIRECTOR_WORKFLOW.md) · [镜头计划](film/vf2_plan.py) · [执行器](film/vf2_execution.py) · [扩展 skills](SKILLS_ARCHITECTURE.md)
- **给另一个 agent**　[纯文本项目索引](llms.txt)

VF2.0 基于 [VibeFilming 上游项目](https://github.com/wangzai-double-milk/Vibefilming) 的参考片导演流程扩展。代码采用 [MIT 许可](LICENSE)。[样片音乐、影像来源与署名](docs/examples/README.md) · [Three.js 许可](assets/vendor/three/LICENSE)
