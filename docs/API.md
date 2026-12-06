# VF2.0 接口与凭据

从源码启动前运行 `bash setup.sh`，在仓库根目录生成的 `vibefilming.config.json` 填写一次 `ark.api_key`。账号需要有访问所选模型的权限。部署环境也可以在生成配置模板后将同一密钥放在 `ARK_API_KEY` 环境变量，环境变量优先。配置与模型 ID 修改后重启 Studio。

## 一把方舟 key 覆盖哪些调用

| 使用位置 | 请求 / 实现 | 凭据 |
|---|---|---|
| 主 Studio 编剧、编导 | Ark `POST /chat/completions` | 项目方舟 key，模型取 `ark.models.text` |
| 参考拆镜与视觉审片 | Ark `/chat/completions`，文件式理解使用 `/files` 和 `/responses` | 同一把 key，视觉模型取 `ark.models.vlm` |
| Seedream 图像与 Key Art | Ark `POST /images/generations` | 同一把 key，模型取 `ark.models.image` |
| Seedance 生成、查询、取消 | Ark `POST /contents/generations/tasks`，按任务 ID 发 GET / DELETE | 同一把 key，按项目选择模型 |
| 历史音乐工作台的「用项目方舟分析画面」 | 服务端向项目配置的方舟地址发送时间戳抽帧和音乐特征 | 同一把 key，按按钮时调用 |
| 音频分析、剪辑、代码渲染、字幕、导出 | 本机分析库、FFmpeg、所选渲染器 | 无模型密钥。转写或分轨按功能安装本地权重。 |

方舟的统一根地址在 `ark.api_base`。SDK 与导演使用同一套方舟密钥和地址解析规则。包内的示例占位符会被视为尚未配置。[模型调用](../film/film_sdk.py) · [导演会话](../llmcore.py) · [配置模板](../vibefilming.config.example.json)

## 独立集成

- 历史工作台也支持另一家兼容服务。其独立按钮和原有自动视觉步骤使用 `VF_DIRECTOR_API_KEY`、`VF_DIRECTOR_MODEL` 和可选的 `VF_DIRECTOR_BASE_URL`。可以导入已有分析 JSON 继续剪辑。
- BigMusic 生成配乐使用另行开通的火山服务与 AK/SK。仓库中的 VOD 冒烟脚本目前只检查 AK/SK 是否存在。TOS 备份使用对象存储自己的凭据与桶配置。上传已有歌曲、在本地合成、下载成片都可以跳过这些服务。
- 飞书机器人、CozeLoop 观测、可选 Qwen 视觉兜底分别读取各自服务的凭据。[安装与可选配置](../SETUP.md) · [TOS 配置实现](../film/storage.py)

## Studio 本机接口

启动主 Studio 后，在终端输出的地址上访问下列接口。项目 ID 由 Studio 建立项目时返回。工作台仅将当前项目允许访问的产物提供给浏览器。

| 路径 | 用途 |
|---|---|
| `GET /api/projects`、`GET /api/state` | 项目列表、活动项目、镜头与交付状态 |
| `GET /api/workflow-canvas/{project}/direction.html` | 六层导演总览 |
| `GET /api/workflow-canvas/{project}/workflow_graph.json` | 画布节点及依赖关系 |
| `GET /api/workbench/{project}/waveform.json` | 当前时间线的波形 |
| `GET /api/workbench/{project}/captions.srt` | 当前字幕 |
| `GET /api/workbench/{project}/offline.zip` | 打包当前可交付的时间线 |
| `GET /api/workbench/{project}/{media-path}` | 成片和镜头媒体，支持 HTTP Range 与拖动播放 |

2026-12-06 发布检查中，方舟模型目录的只读请求返回 HTTP 200，配置中的各档模型 ID 均出现在该次响应中。干净源码环境通过 136 项离线回归，另从主程序启动后实测了项目创建、状态读取、导演画布和历史音乐页。Blender、Three.js、Canvas 和 WebGL 各实渲 4 帧，按第 4、8、12 帧切换并叠字幕，合成的 16 帧通过解码检查。本轮付费生成接口采用模拟请求验证。

凭据路由和提供方隔离可离线复核。生成服务的实际访问权限、配额和计费由提供方决定。

```sh
.venv/bin/python -m unittest smoke_tests.test_42_ark_config
```
