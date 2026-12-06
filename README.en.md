# CineTakt · AI Music Video Director

[Open Studio demo](https://chanlyccc.github.io/VibeFilming/) · [中文](README.md) · [Screening room and credits](docs/examples/README.md) · [API and credentials](docs/API.md)

A singer asks someone to stay twice. How do you give the second plea its own cut? In *Nightline*, the lyric lives on a station sign. The light drops out for two frames before the word lands. At frames 514 and 541, the letters and camera punch forward together, then settle at different speeds.

![A train pulls into a rain-soaked neon station in Nightline](docs/examples/nightline-arrival.gif)

**Nightline** follows one train through a rain-soaked station, a pixel city and a chrome rail loop. Its 14-shot Director Plan mixes Blender, Seedance and code-rendered scenes. [60-second silent picture cut](https://github.com/chanlyccc/VibeFilming/releases/download/showcase-v1/nightline-picture-cut.mp4) · [Frame-by-frame revision comparison](docs/examples/stay-word-ab.mp4) · [Shot list and cue frames](docs/examples/nightline-cues.json)

## Step inside the STAY edit

[![The station sign at the second vocal accent in STAY, with separate caption, shot and waveform tracks](docs/examples/studio-editor.jpg)](https://chanlyccc.github.io/VibeFilming/)

Play the **60-second Halo cut** from the CRT opening with its finished lyric captions and the Adt Remix of *STAY* by The Kid LAROI and Justin Bieber. Scrub to **20.5 seconds** to hear the two vocal accents land on frames 514 and 541. Around **37 seconds**, a passing window pillar carries the train into a pixel city. Select any of the 14 shots or use the arrow keys to step one frame at a time. [Director canvas](https://chanlyccc.github.io/VibeFilming/stay/project/direction.html) · [Offline screening ZIP](https://github.com/chanlyccc/VibeFilming/releases/download/showcase-v1/STAY-Halo-offline.zip)

## Two cuts to watch with sound

- **PHASE / 01.** An original 128 BPM score drives a fictional sound system. The tunnel collapses to a line just before the second drop at 45 seconds. As the bass returns, the components burst apart and the light turns warm. All 17 shots share one programmable scene. [Watch the drop](docs/examples/phase-01-excerpt.mp4) · [Full film](https://github.com/chanlyccc/VibeFilming/releases/download/showcase-v1/phase-01.mp4) · [WebGL scene source](docs/examples/phase-scene.html)
- **SIGNAL / EARTH.** A light trace travels along Earth's horizon. Four-beat opening shots give way to single-beat cuts and kinetic type over NASA orbital photography. The finished edit contains 27 cuts in 25.7 seconds. [Watch with sound](docs/examples/signal-earth-excerpt.mp4) · [Full film](https://github.com/chanlyccc/VibeFilming/releases/download/showcase-v1/signal-earth.mp4)

## Direct a song of your own

CineTakt (formerly VibeFilming 2.0) analyzes your music and footage in parallel, writes a script, then selects a production route for each shot. Use generated video for a performance, Blender or Three.js for a camera move, and Canvas or WebGL for a graphic that needs to land on an exact frame. Inspect the plan, compare revisions and export MP4, SRT or an offline viewing package.

From a source checkout with Python 3.10–3.13 on macOS or Linux:

```sh
git clone https://github.com/chanlyccc/VibeFilming.git
cd VibeFilming
bash setup.sh
```

Set `ark.api_key` once in the generated `vibefilming.config.json`. The director, visual review, Seedream and Seedance share the credential. Enable the selected model IDs on your Ark account. Start Studio and upload your song:

```sh
.venv/bin/python agentmain.py --open-studio
```

Try a first brief: “Make a 15-second night-train video. Hold outside the window for four beats. On the first chorus beat, move through the glass into the carriage. Put the lyric on the onboard display and show me the cut points.”

To run a local composition test without a cloud credential:

```sh
.venv/bin/python -m unittest smoke_tests.test_39_vf2_production.VF2ProductionTests.test_renders_mixed_routes_and_reuses_shots_when_caption_changes
```

[Installation](SETUP.md) · [Workflow](docs/VF2.md) · [Director Plan](film/vf2_plan.py) · [Renderer execution](film/vf2_execution.py) · [Skills](SKILLS_ARCHITECTURE.md) · [Project index for agents](llms.txt)

Based on [wangzai-double-milk/Vibefilming](https://github.com/wangzai-double-milk/Vibefilming). [Code license](LICENSE) · [Music and footage credits](docs/examples/README.md) · [Three.js license](assets/vendor/three/LICENSE)
