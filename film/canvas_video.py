"""Render a project-authored Canvas scene on the VF 2.0 frame clock."""

from __future__ import annotations

import base64
from contextlib import contextmanager
from pathlib import Path

from .code2video import _pipe
from .film_sdk import FFMPEG
from .vf2_plan import project_file

CSP = """<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:">"""
MUSIC_RUNTIME = Path(__file__).with_name("vf2_scene_music.js")


@contextmanager
def canvas_page(scene, width, height, renderer=None, *, music=False):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError("Canvas 视频渲染需要本地 Playwright 与 Chromium") from exc

    with sync_playwright() as playwright:
        executable = playwright.chromium.executable_path
        if not Path(executable).is_file():
            raise RuntimeError("找不到本地 Chromium，请先运行 playwright install chromium")
        browser = playwright.chromium.launch(
            executable_path=executable, chromium_sandbox=True,
            args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"],
        )
        try:
            page = browser.new_page(viewport={"width": width, "height": height}, offline=True)
            page.route("**/*", lambda route: route.abort())
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            prefix = CSP
            if renderer == "threejs":
                from .renderer_tools import three_runtime
                runtime = three_runtime().read_text(encoding="utf-8").replace("</script", "<\\/script")
                prefix += "<script>" + runtime + "</script>"
            if music:
                prefix += "<script>" + MUSIC_RUNTIME.read_text(encoding="utf-8") + "</script>"
            page.set_content(prefix + scene.read_text(encoding="utf-8"), wait_until="load")
            if errors:
                raise RuntimeError(f"Canvas 场景加载失败：{errors[0]}")
            if not page.evaluate("typeof window.vf2Init === 'function' && typeof window.vf2RenderFrame === 'function'"):
                raise RuntimeError("Canvas 场景须定义 vf2Init 和 vf2RenderFrame")
            yield page
        finally:
            browser.close()


def init_frame_plan(page, shot, plan, cues):
    spec = {
        "variant": shot["code"]["variant"], "title": shot["code"]["title"],
        "subtitle": shot["code"]["subtitle"], "palette": shot["code"]["palette"],
        "width": plan["width"], "height": plan["height"], "fps": plan["fps"],
        "start": shot["start_frame"], "frames": shot["end_frame"] - shot["start_frame"],
        "cues": sorted(cues),
    }
    if "music" in shot:
        spec["music"] = shot["music"]
        page.evaluate("""spec => {
            const musicAt = window.vf2CreateMusicClock(spec.music, spec.start, spec.fps);
            window.vf2Init(spec);
            const render = window.vf2RenderFrame.bind(window);
            window.vf2RenderFrame = frame => render(frame, musicAt(frame));
        }""", spec)
    else:
        page.evaluate("spec => window.vf2Init(spec)", spec)


def encode_frame(page, frame, mime="image/jpeg"):
    value = page.evaluate(
        "({frame,mime}) => window.vf2RenderFrame(frame).toDataURL(mime, .96)", {"frame": frame, "mime": mime})
    prefix = f"data:{mime};base64,"
    if not value.startswith(prefix):
        raise ValueError(f"Canvas 视频镜头第 {frame} 帧未产生 {mime}")
    return base64.b64decode(value[len(prefix):], validate=True)


def render(root, plan, shot, cues, target):
    scene = project_file(root, shot["code"]["scene"])
    music = "music" in shot
    codec, mime = ("png", "image/png") if music else ("mjpeg", "image/jpeg")
    with canvas_page(scene, plan["width"], plan["height"], shot["code"].get("renderer"),
                     music=music) as page:
        init_frame_plan(page, shot, plan, cues)
        duration_frames = shot["end_frame"] - shot["start_frame"]
        _pipe(["-f", "image2pipe", "-vcodec", codec, "-r", plan["fps"], "-i", "-",
               "-an", "-r", plan["fps"], "-frames:v", duration_frames, "-c:v", "libx264",
               "-preset", "fast", "-crf", plan.get("encoding_crf", 17), "-pix_fmt", "yuv420p", target],
              (encode_frame(page, index, mime) for index in range(duration_frames)))
