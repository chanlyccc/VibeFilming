# VibeFilming 2.0 · AI Music Video Director

Turn a song into a beat-synced music video. VibeFilming analyzes the audio and visual material before writing the script. Its Director Plan chooses how to make each shot, then cuts the shots and lyric captions on the same frame timeline.

给 VF2.0 一首歌，可以用真实素材讲故事，用 Seedance 生成表演镜头，再用 Blender、Three.js、Canvas 或 WebGL 做镜头与叠层。你可以在导演画布查看每个切点，指定几秒重剪，然后对照前后版本。

![A paper boat generated with Seedance cuts to a code-rendered title on the music cue](docs/examples/paper-boat.gif)

**Watch with sound** · [Paper boat, 6 seconds](docs/examples/mixed-instrumental.mp4) · [Lyric captions, 9 seconds](docs/examples/lyrics.mp4) · [Shot timing and music credits](docs/examples/README.md)

## How a song becomes a cut

| Stage | What you can inspect |
|---|---|
| Inputs | Parallel analysis of audio and footage. Inspect beat candidates, energy, sections and available lyric timings in `analysis.json`. Instrumentals use the music events directly. |
| Director Plan | A script, shot lengths, camera moves, renderer choices and intended cut points. The art direction records palette, lighting and key art or reference constraints. |
| Shot production | Generate video with Seedance, reuse supplied footage, or render code-driven shots. Blender handles 3D scenes. Three.js, Canvas and WebGL handle programmable motion. Code2Video can also overlay a generated shot. |
| Review and export | Compare revisions, inspect shot receipts and adjust a time range. FFmpeg assembles the original soundtrack, picture and timed subtitles. Studio provides MP4, SRT and an offline HTML viewing package for a completed timeline. |

## Run locally

Use a source checkout with Python 3.10–3.13. Python 3.12 is the version used for the release check.

```sh
git clone https://github.com/chanlyccc/VibeFilming.git
cd VibeFilming
bash setup.sh
```

Open the generated `vibefilming.config.json` and set **`ark.api_key`** to your Volcengine Ark API key. The director, visual review, Seedream images and Seedance video use this credential. Your Ark account needs access to the model IDs in `ark.models`.

```sh
.venv/bin/python agentmain.py --open-studio
```

Studio prints its local URL and defaults to `http://127.0.0.1:8764/`. Upload an audio file and describe the desired cut. For example, “做一段 15 秒 MV。前四拍保留长镜头，副歌第一拍切入三维场景，保留原曲，并给我看逐镜时间线。”

**Try the pipeline without a cloud key.** After setup, this test generates a local source clip, renders a code title and captions, composes the movie and verifies that changing a subtitle reuses the existing shots.

```sh
.venv/bin/python -m unittest smoke_tests.test_39_vf2_production.VF2ProductionTests.test_renders_mixed_routes_and_reuses_shots_when_caption_changes
```

Browser-rendered shots require Playwright and its Chromium browser. The compatible Three.js runtime is included. Install Blender for Blender shots. Timed lyrics can be supplied directly or produced with the optional local transcription setup. [Setup and service credentials](SETUP.md) · [Renderer setup and workflow](docs/VF2.md)

## Explore the project

| If you want to… | Start here |
|---|---|
| Follow the workflow in Chinese | [VF2.0 使用说明](docs/VF2.md) · [导演工作流](DIRECTOR_WORKFLOW.md) |
| Check which services use the project key | [API and credential map](docs/API.md) |
| Trace a cut from audio analysis to delivery | [Input analysis](film/input_analysis.py) · [Plan](film/vf2_plan.py) · [Execution](film/vf2_execution.py) |
| Teach the director a new visual technique | [Skills architecture](SKILLS_ARCHITECTURE.md) · [Art direction](skills/vf2-mv-art-direction/SKILL.md) · [Scene compositing](skills/vf2-scene-compositing/SKILL.md) |
| Turn timecoded feedback into a revision | [Revision skill](skills/vf2-mv-revision/SKILL.md) · [Local production tests](smoke_tests/test_39_vf2_production.py) |
| Navigate the repository from an AI coding agent | [Plain-text project index](llms.txt) |

## Credits and license

VF2.0 extends the reference-video direction workflow of [wangzai-double-milk/Vibefilming](https://github.com/wangzai-double-milk/Vibefilming). The code is distributed under the [MIT license](LICENSE). The example recordings have their own [credits and terms](docs/examples/README.md). The bundled Three.js build includes its [license](assets/vendor/three/LICENSE).
