# 镜律 CineTakt 放映室 · 看成片，也看镜头怎么做

[在线剪辑工作台](https://chanlyccc.github.io/VibeFilming/) · [返回首页](../../README.md) · [下载三支完整展示片](https://github.com/chanlyccc/VibeFilming/releases/tag/showcase-v1)

## 在导演画布上看《STAY · 末班信号》

[![《STAY》回响版的导演画布，可展开各节点查看输入、镜头计划、制作工具与验收记录](studio-direction.jpg)](https://chanlyccc.github.io/VibeFilming/stay/project/direction.html)

打开工作台，从电视机开场听 60 秒 Adt Remix 和画面里的定稿歌词。展开「路由生成」，可以查到 Blender 电视机、Seedance 雨夜站台和 Canvas 字牌分别用在哪一镜。[进入《STAY》时间线](https://chanlyccc.github.io/VibeFilming/) · [回响版离线放映包](https://github.com/chanlyccc/VibeFilming/releases/download/showcase-v1/STAY-Halo-offline.zip)

## 末班信号

一列夜班车从模拟电视的荧光屏出发，经过雨夜站台、像素河岸和液态铬轨道。这个 **60 秒无声画面版** 按定稿时间线从 14 个镜头的制作素材重新导出，保留片中站牌字效，先于最终歌词字幕、配乐及时间线叠层。可对照逐镜表查看每段的起止帧和制作工具。[下载画面版](https://github.com/chanlyccc/VibeFilming/releases/download/showcase-v1/nightline-picture-cut.mp4) · [逐镜 JSON](nightline-cues.json)

| 雨夜站台 · 全片基调 | 液态铬 · 副歌变奏 |
| --- | --- |
| [![青蓝列车、品红灯箱和湿站台，乘客站在画面右侧](nightline-rain.jpg)](nightline-rain.jpg) | [![列车和轨道化成同一种反光金属](nightline-chrome.jpg)](nightline-chrome.jpg) |
| 用列车的青光照湿地面，灯箱从侧面勾出乘客轮廓。 | 同样的青色、品红和琥珀灯进入金属反射，副歌换材质还能认出这列车。 |

两张图都是本项目用 Seedream 5.0 Pro 生成的 Key Art。它们先确定构图、打光和材质，再供动态镜头与代码叠层对照。

| 在 24 fps 时间线上看 | 镜头做了什么 |
| --- | --- |
| 0.00–11.63 秒 | Blender 制作拨盘和显像管镜头，让观众从老电视进入这座城市。 |
| 11.63–19.46 秒 | Seedance 给出人物和列车的运动，Canvas 将站台信息嵌进灯箱。[到站动图](nightline-arrival.gif) |
| 20.50–23.00 秒 | 对照左侧上一版与右侧定稿。第 514 和 541 帧前各抽掉两帧字光，词头触发放大与回弹。[同帧 A/B · MP4](stay-word-ab.mp4) |
| 36.58–43.50 秒 | 窗柱扫过后，像素列车沿原方向驶出。第 963 帧一颗光点升起，第 991 帧几张沿途的画面翻开。 |
| 43.50–52.50 秒 | 车身换成液态铬，灯光保持同一组颜色。Seedance、Canvas 与后段加入的 Three.js 一起完成这段材质变化。 |
| 52.50–57.00 秒 | Three.js 摄影机从楼顶俯冲进拱廊，近处的拱石先越出画框，远处还能追到列车。 |

![雨窗从画面上划过，另一侧继续运动的像素电车填满画面](window-to-pixels.gif)

## PHASE / 01

[打开这支产品片的独立 Studio 时间线](https://chanlyccc.github.io/VibeFilming/phase-01.html)

[![虚构空间音响在暖色照明中拆解](phase-01.jpg)](phase-01-excerpt.mp4)

一支虚构音响的 60 秒产品片。配乐由本项目以 128 BPM 合成，画面由同一份 WebGL 场景加 Canvas 排版渲染。试着连续听两处重拍。15 秒时组件闭合，第一次完整亮相。45 秒时同样的环形结构向外爆开，留出暖色余光。随附片段取自 41.25–48.75 秒。[有声片段](phase-01-excerpt.mp4) · [60 秒原版 MP4](https://github.com/chanlyccc/VibeFilming/releases/download/showcase-v1/phase-01.mp4) · [实际场景源码](phase-scene.html)

场景为 VF2 的逐帧渲染器提供 `vf2Init(config)` 和 `vf2RenderFrame(frame)`。源码中的 `flight` 和 `run` 控制两次穿过管道的摄影机，`impact` 控制第二次重拍时的碎片和声波。[渲染器实现](../../film/canvas_video.py)

## SIGNAL / EARTH

[![国际空间站视角下的地球夜景与片头排字](signal-earth.jpg)](signal-earth-excerpt.mp4)

VF2 从凯文·麦克劳德的《Cipher》中选取约 64 拍，把 NASA 的轨道摄影重新剪成 771 帧。开场每四拍才换景，后半段由两拍收紧到一拍。看有声片段时，注意四个英文动词怎样轮流占据画面；鼓点变密后，字让开，地球影像接着快切。[有声片段](signal-earth-excerpt.mp4) · [25.7 秒原版 MP4](https://github.com/chanlyccc/VibeFilming/releases/download/showcase-v1/signal-earth.mp4) · [剪辑与排字代码](../../scripts/render_cipher_cut.py)

影像作品 *Earth Illuminated* 出自 NASA’s Goddard Space Flight Center。视频及图片由 NASA/JSC/Image Science and Analysis Laboratory/The Gateway to Astronaut Photography of Earth 提供。VF2 对其重新裁切、调色和排字。音乐 *Cipher* 由 Kevin MacLeod 创作，VF2 截取片段并对结尾淡出。[NASA 影像与完整署名](https://svs.gsfc.nasa.gov/11474/) · [录音来源](https://commons.wikimedia.org/wiki/File:Cipher_(ISRC_USUAN1100844).mp3) · [音乐许可 CC BY 3.0](https://creativecommons.org/licenses/by/3.0/)

## 两个短例子

| 样片 | 看哪一刻 |
| --- | --- |
| [纸船 · 6 秒有声 MP4](mixed-instrumental.mp4) · [动图](paper-boat.gif) | 144 帧。第 69 帧从 Seedance 纸船切到 Code2Video 标题，可以听着音乐核对切点。 |
| [童谣 · 9 秒有声 MP4](lyrics.mp4) | 216 帧。第 111 帧压暗，第 112 帧第二句字幕接上歌声。 |

纸船使用 Kevin MacLeod 的 *Carefree* 选段，经过截取并与画面同步。[曲目原始出处](https://incompetech.com/music/royalty-free/index.html?isrc=USUAN1400037) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

童谣使用 Derrick Coetzee 演唱的 *Twinkle Twinkle Little Star* 清唱片段，VF2 为其添加定时字幕。该录音以 CC0 提供。[录音与许可](https://commons.wikimedia.org/wiki/File:Twinkle_Twinkle_Little_Star_-_sung_with_full_lyrics.ogg)
