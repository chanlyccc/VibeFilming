# VibeFilming 2.0 · AI Music Video Director

[Open Studio demo](https://chanlyccc.github.io/VibeFilming/) · [中文](README.md) · [Screening room and credits](docs/examples/README.md) · [API and credentials](docs/API.md)

**The singer asks someone to stay twice. What should change on the second word?** In *Nightline*, the lyric lives on a station sign. The letters go dark for two frames before the second vocal accent, then punch forward with the camera.

[![The VibeFilming 2.0 editor paused on frame 541 of STAY, with the lyric, picture and audio waveform aligned under the playhead](docs/examples/studio-editor.jpg)](https://chanlyccc.github.io/VibeFilming/?frame=541)

**Click the screenshot to open the same frame in Studio.** Press ← twice to see the unlit sign, then → twice to bring the letters back. To judge the timing by ear, start at 20.5 seconds and press Space. Each arrow-key step moves one frame at 24 fps. [Listen to both vocal accents](https://chanlyccc.github.io/VibeFilming/?frame=492) · [Play the 60-second film from the CRT opening](https://chanlyccc.github.io/VibeFilming/)

### Two frames across a vocal accent

| Frame 539 · the letters go dark | Frame 541 · the second STAY hits |
| --- | --- |
| [![Studio monitor at frame 539 with the words extinguished](docs/examples/stay-frame-539.jpg)](https://chanlyccc.github.io/VibeFilming/?frame=539) | [![Studio monitor at frame 541 with STAY filling the sign](docs/examples/stay-frame-541.jpg)](https://chanlyccc.github.io/VibeFilming/?frame=541) |

The 14-shot Halo cut features the Adt Remix of *STAY* by The Kid LAROI and Justin Bieber, with finished lyric captions. Click any shot on the timeline to inspect its production route. Around 37 seconds a passing window pillar carries the train into a pixel city. [Director canvas](https://chanlyccc.github.io/VibeFilming/stay/project/direction.html) · [Offline screening ZIP](https://github.com/chanlyccc/VibeFilming/releases/download/showcase-v1/STAY-Halo-offline.zip)

![A train pulls into a rain-soaked neon station in Nightline](docs/examples/nightline-arrival.gif)

The station shot combines Seedance footage with a Canvas sign overlay. The same Director Plan takes the train through a pixel city and onto a chrome rail loop. [Shot list and cue frames](docs/examples/nightline-cues.json) · [Frame-matched revision comparison](docs/examples/stay-word-ab.mp4) · [Silent picture cut](https://github.com/chanlyccc/VibeFilming/releases/download/showcase-v1/nightline-picture-cut.mp4)

## Two cuts to watch with sound

- **PHASE / 01.** An original 128 BPM score drives a fictional sound system. The tunnel collapses to a line just before the second drop at 45 seconds. As the bass returns, the components burst apart and the light turns warm. All 17 shots share one programmable scene. [Watch the drop](docs/examples/phase-01-excerpt.mp4) · [Full film](https://github.com/chanlyccc/VibeFilming/releases/download/showcase-v1/phase-01.mp4) · [WebGL scene source](docs/examples/phase-scene.html)
- **SIGNAL / EARTH.** A light trace travels along Earth's horizon. Four-beat opening shots give way to single-beat cuts and kinetic type over NASA orbital photography. The finished edit contains 27 cuts in 25.7 seconds. [Watch with sound](docs/examples/signal-earth-excerpt.mp4) · [Full film](https://github.com/chanlyccc/VibeFilming/releases/download/showcase-v1/signal-earth.mp4)

## Direct a song of your own

VibeFilming analyzes your music and footage in parallel, writes a script, then selects a production route for each shot. Use generated video for a performance, Blender or Three.js for a camera move, and Canvas or WebGL for a graphic that needs to land on an exact frame. Inspect the plan, compare revisions and export MP4, SRT or an offline viewing package.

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
