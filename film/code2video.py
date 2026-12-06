"""Built-in Code2Video renderer for structured scenes and final-film layers."""
from __future__ import annotations

import math
import os
import re
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path

from .film_sdk import FFMPEG

BACKEND = "vf2-local-code2video"
CANVAS_BACKEND = "vf2-local-canvas-code2video"
RENDERER_BACKENDS = {
    "blender": "vf2-local-blender",
    "canvas": CANVAS_BACKEND,
    "threejs": "vf2-local-threejs",
    "webgl": "vf2-local-webgl",
}
DEFAULT_PALETTE = ["#102629", "#d2ff85", "#f1f5ea"]


def validate_scene(root, scene):
    from .vf2_plan import asset_ref, required_text, seconds

    kind = scene.get("kind", "title")
    if kind not in ("title", "chart", "pulse", "canvas", "blender"):
        raise ValueError("代码镜头支持 title、chart、pulse、canvas 和 blender")
    palette = scene.get("palette", DEFAULT_PALETTE)
    if not isinstance(palette, list) or len(palette) != 3 or not all(
        isinstance(color, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", color) for color in palette
    ):
        raise ValueError("palette 须含三个 #RRGGBB 颜色")
    bars = [{"label": required_text(row.get("label"), "图表标签"),
             "value": seconds(row.get("value"))} for row in scene.get("bars", [])]
    if kind == "chart" and (not bars or not max(row["value"] for row in bars)):
        raise ValueError("图表镜头需要非零数据")
    prepared = {
        "kind": kind, "title": required_text(scene.get("title"), "代码镜头标题"),
        "subtitle": str(scene.get("subtitle", "")), "palette": palette, "bars": bars,
        "image": asset_ref(root, scene["image"]) if scene.get("image") else None,
    }
    if kind == "canvas":
        scene_path = asset_ref(root, scene.get("scene"))
        if Path(scene_path).suffix.lower() != ".html":
            raise ValueError("Canvas 场景需要项目内的独立 HTML 文件")
        variant = required_text(scene.get("variant"), "Canvas 场景变体")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,48}", variant):
            raise ValueError("Canvas 变体只使用英文字母、数字、连字符及下划线")
        prepared.update(scene=scene_path, variant=variant)
        renderer = scene.get("renderer")
        if renderer is not None:
            if renderer not in ("canvas", "webgl", "threejs"):
                raise ValueError("浏览器渲染器须为 canvas、webgl 或 threejs")
            prepared["renderer"] = renderer
    elif kind == "blender":
        scene_path = asset_ref(root, scene.get("scene"))
        if Path(scene_path).suffix.lower() != ".blend":
            raise ValueError("Blender 场景须为项目内的 .blend 文件")
        engine = scene.get("engine", "workbench")
        resolution = scene.get("resolution_percent", 75)
        samples = scene.get("samples", 8)
        if engine not in ("workbench", "eevee", "cycles_cpu", "cycles_metal"):
            raise ValueError("Blender 引擎须为 workbench、eevee、cycles_cpu 或 cycles_metal")
        if type(resolution) is not int or not 25 <= resolution <= 100:
            raise ValueError("Blender 渲染比例须为 25–100 的整数")
        if type(samples) is not int or not 1 <= samples <= 64:
            raise ValueError("Blender 采样数须为 1–64 的整数")
        prepared.update(scene=scene_path, renderer="blender", engine=engine,
                        resolution_percent=resolution, samples=samples)
    return prepared


def shot_backend(code):
    if code.get("renderer"):
        return RENDERER_BACKENDS[code["renderer"]]
    return CANVAS_BACKEND if code["kind"] == "canvas" else BACKEND


@lru_cache(maxsize=80)
def _font(size, cjk):
    from PIL import ImageFont

    custom = os.environ.get("VIBEFILMING_CODE_FONT")
    candidates = [custom] if custom else []
    if cjk:
        candidates.extend([
            "/System/Library/Fonts/STHeiti Medium.ttc",
            "/System/Library/Fonts/PingFang.ttc",
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
            "C:/Windows/Fonts/msyh.ttc",
        ])
    else:
        candidates.extend([
            "/System/Library/Fonts/Supplemental/Arial.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "C:/Windows/Fonts/arial.ttf",
        ])
    for name in candidates:
        if Path(name).is_file():
            return ImageFont.truetype(name, size)
    if cjk:
        raise RuntimeError("找不到中文字体，请用 VIBEFILMING_CODE_FONT 指定字体文件")
    return ImageFont.load_default(size=size)


def _fit(draw, text, width, initial, max_lines=3):
    cjk = any("\u2e80" <= char <= "\uffef" for char in text)
    for size in range(initial, 7, -1):
        font = _font(size, cjk)
        lines = []
        for paragraph in text.splitlines():
            line = ""
            for char in paragraph:
                if line and draw.textlength(line + char, font=font) > width:
                    lines.append(line.rstrip())
                    line = char.lstrip()
                else:
                    line += char
            lines.append(line.rstrip())
        if len(lines) <= max_lines and all(draw.textlength(line, font=font) <= width for line in lines):
            return "\n".join(lines), font
    raise ValueError("文字在当前画幅放不下，请缩短内容或调整画幅")


def _pipe(args, images):
    with tempfile.TemporaryFile() as errors:
        worker = subprocess.Popen([FFMPEG, "-v", "error", "-y", *map(str, args)],
                                  stdin=subprocess.PIPE, stderr=errors)
        try:
            try:
                for frame in images:
                    worker.stdin.write(frame)
                worker.stdin.close()
            except BrokenPipeError:
                pass
            if worker.wait(timeout=180):
                errors.seek(0)
                raise RuntimeError(errors.read().decode(errors="replace")[-1500:])
        finally:
            if worker.poll() is None:
                worker.kill()
                worker.wait()
            if not worker.stdin.closed:
                worker.stdin.close()


def render_shot(root, plan, shot, cues, target):
    if shot["code"]["kind"] == "canvas":
        from .canvas_video import render
        return render(root, plan, shot, cues, target)
    if shot["code"]["kind"] == "blender":
        from .blender_video import render
        return render(root, plan, shot, target)

    from PIL import Image, ImageDraw, ImageOps

    w, h, fps = plan["width"], plan["height"], plan["fps"]
    count = shot["end_frame"] - shot["start_frame"]
    scene = shot["code"]
    bg, accent, ink = scene["palette"]
    margin = max(8, round(w * .09))
    base = Image.new("RGB", (w, h), bg)
    has_image = bool(scene.get("image"))
    if has_image:
        from .vf2_plan import project_file
        with Image.open(project_file(root, scene["image"])) as source:
            photo = ImageOps.fit(source.convert("RGB"), (w, h))
        base = Image.blend(photo, base, .62)
    draw = ImageDraw.Draw(base)
    draw.line((margin, round(h * .16), w - margin, round(h * .16)), fill=accent, width=max(1, h // 230))
    is_chart = scene["kind"] == "chart"
    title, title_font = _fit(draw, scene["title"], w - 2 * margin,
                            max(12, round(h * (.115 if is_chart else .15))))
    draw.multiline_text((margin, round(h * .23)), title, font=title_font, fill=ink, spacing=3)
    if scene["subtitle"] and not is_chart:
        subtitle, subtitle_font = _fit(draw, scene["subtitle"], w - 2 * margin,
                                      max(10, round(h * .055)))
        bottom = draw.multiline_textbbox((0, 0), subtitle, font=subtitle_font, spacing=2)[3]
        draw.multiline_text((margin, round(h * .84) - bottom), subtitle, font=subtitle_font, fill=accent, spacing=2)

    graph_top = max(round(h * .48), draw.multiline_textbbox(
        (margin, round(h * .23)), title, font=title_font, spacing=3)[3] + 6)

    def frames():
        latest = -fps
        for index in range(count):
            if shot["start_frame"] + index in cues:
                latest = index
            progress = min(1., index / max(1, fps * .7))
            pulse = math.exp(-max(0, index - latest) / (fps * .13))
            plate = base.copy()
            pen = ImageDraw.Draw(plate)
            if is_chart:
                bars = scene["bars"]
                maximum = max(bar["value"] for bar in bars)
                step = (round(h * .91) - graph_top) / len(bars)
                if step < 12:
                    raise ValueError("图表内容过密，请减少数据项或增大画幅")
                for i, bar in enumerate(bars):
                    y = graph_top + round(i * step)
                    label, label_font = _fit(pen, bar["label"], w // 4,
                                             max(8, round(min(step * .65, h * .05))), 1)
                    pen.text((margin, y), label, font=label_font, fill=ink)
                    x = margin + w // 4 + 6
                    length = round((w - margin - x) * (bar["value"] / maximum) * progress)
                    pen.rectangle((x, y + 1, x + length, y + max(2, round(step * .54))), fill=accent)
            else:
                size = max(3, round(h * ((.026 + .034 * pulse) if scene["kind"] == "pulse" else .024)))
                x = round(w * .87)
                y = round(h * .70)
                pen.ellipse((x - size, y - size, x + size, y + size), outline=accent, width=max(1, h // 170))
                pen.line((margin, round(h * .92), margin + round((w - 2 * margin) * progress), round(h * .92)),
                         fill=accent, width=max(1, h // 180))
            yield plate.tobytes()

    quality = ["-crf", plan["encoding_crf"]] if "encoding_crf" in plan else []
    _pipe(["-f", "rawvideo", "-pixel_format", "rgb24", "-video_size", f"{w}x{h}",
           "-framerate", fps, "-i", "-", "-an", "-c:v", "libx264", "-preset", "fast",
           *quality, "-pix_fmt", "yuv420p", "-frames:v", count, target], frames())


def _caption_word_positions(row):
    text = row["text"]
    words = row.get("words", [])
    cursor = 0
    result = []
    for word in words:
        start = word.get("text_start", text.find(word["text"], cursor))
        if start >= cursor:
            cursor = start + len(word["text"])
            result.append((word, start, cursor))
    return result


def render_layer(picture, plan, target, *, verify_highlights=False):
    """Render captions and transition accents from absolute, half-open frame intervals."""
    from PIL import Image, ImageDraw

    w, h, fps = plan["width"], plan["height"], plan["fps"]
    captions = plan["captions"]
    style = plan.get("caption_style", "boxed")
    film_style = style in ("film", "karaoke")
    timed_words = [_caption_word_positions(row) for row in captions] if style == "karaoke" else []
    dips = [(row["start_frame"], row["transition_in"]["frames"])
            for row in plan["shots"] if row.get("transition_in", {}).get("kind") == "dip"]
    if not captions and not dips:
        return None

    blank = Image.new("RGBA", (w, h))
    blank_bytes = blank.tobytes()
    rendered_words = set()

    def draw_caption(row, word_span):
        layer = blank.copy()
        draw = ImageDraw.Draw(layer)
        width = round(w * .77)
        size = max(11, round(h * (.046 if film_style else .061)))
        try:
            text, font = _fit(draw, row["text"], width, size, 1 if style == "karaoke" and row.get("words") else 3)
        except ValueError:
            text, font = _fit(draw, row["text"], width, size, 3)
            word_span = None
        box = draw.multiline_textbbox((0, 0), text, font=font, spacing=3, align="center")
        bw, bh = box[2] - box[0], box[3] - box[1]
        x, y = (w - bw) // 2, round(h * .92) - bh
        if not film_style:
            pad = max(5, round(h * .013))
            draw.rounded_rectangle((x - pad * 2, y - pad, x + bw + pad * 2, y + bh + pad),
                                   radius=pad, fill=(11, 18, 16, 230))
        origin = (x - box[0], y - box[1])
        stroke = max(1, round(h * .003)) if film_style else 0
        draw.multiline_text(origin, text, font=font,
                            fill=(250, 245, 234, 255) if film_style else (255, 255, 255, 255),
                            spacing=3, align="center", stroke_width=stroke, stroke_fill=(11, 12, 15, 215))
        if word_span:
            first, last = word_span
            left = round(origin[0] + draw.textlength(text[:first], font=font))
            right = round(origin[0] + draw.textlength(text[:last], font=font))
            accent = blank.copy()
            pen = ImageDraw.Draw(accent)
            pen.text(origin, text, font=font, fill=(255, 189, 115, 255),
                     stroke_width=stroke, stroke_fill=(21, 13, 11, 245))
            region = (left, max(0, y - stroke), right, min(h, y + bh + stroke + 1))
            if region[0] < region[2]:
                painted = accent.crop(region)
                layer.paste(painted, region[:2])
                return layer, painted.getbbox() is not None
        return layer, False

    def frames():
        index = 0
        cache_index, cache_image, cache_bytes = None, None, None
        for frame in range(plan["frames"]):
            while index < len(captions) and frame >= captions[index]["end_frame"]:
                index += 1
            current = index if index < len(captions) and frame >= captions[index]["start_frame"] else None
            span = None
            if current is not None and timed_words:
                span = next(((a, b) for word, a, b in timed_words[current]
                             if word["start_frame"] <= frame < word["end_frame"]), None)
            key = (current, span)
            if key != cache_index:
                cache_index = key
                cache_image = None
                if current is not None:
                    cache_image, painted = draw_caption(captions[current], span)
                    if verify_highlights and painted:
                        rendered_words.add((current + 1, span[0]))
                cache_bytes = cache_image.tobytes() if cache_image is not None else None
            alpha = max((round(255 * max(0., 1 - abs(frame - cut) / radius))
                         for cut, radius in dips if abs(frame - cut) < radius), default=0)
            if alpha:
                layer = Image.new("RGBA", (w, h), (0, 0, 0, alpha))
                if cache_image is not None:
                    layer = Image.alpha_composite(layer, cache_image)
                yield layer.tobytes()
            elif current is None:
                yield blank_bytes
            else:
                yield cache_bytes

    quality = ["-crf", plan["encoding_crf"]] if "encoding_crf" in plan else []
    _pipe(["-i", picture, "-f", "rawvideo", "-pixel_format", "rgba", "-video_size", f"{w}x{h}",
           "-framerate", fps, "-i", "-", "-filter_complex", "[0:v][1:v]overlay=shortest=1[v]",
           "-map", "[v]", "-an", "-r", fps, "-frames:v", plan["frames"], "-c:v", "libx264", "-preset", "fast",
           *quality, "-pix_fmt", "yuv420p", target], frames())
    notes = {"backend": BACKEND, "caption_intervals": captions, "transition_frames": [cut for cut, _ in dips]}
    if film_style:
        notes["caption_style"] = style
    if verify_highlights:
        notes["rendered_highlights"] = [list(word) for word in sorted(rendered_words)]
    return notes
