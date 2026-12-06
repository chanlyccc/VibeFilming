"""Render match cuts and selected music hits on the picture before subtitles."""
from __future__ import annotations

from contextlib import ExitStack, closing, contextmanager
from math import cos, exp, pi, sin
from subprocess import PIPE, Popen
from tempfile import TemporaryFile

from . import code2video
from .film_sdk import FFMPEG
from .vf2_plan import project_file

MATCH_KINDS = ("aperture", "directional")
IMPACT_KINDS = ("rebound", "scan")


def picture_filter(plan, first, last):
    w, h = plan["width"], plan["height"]
    return (f"fps={plan['fps']},trim=start_frame={first}:end_frame={last},setpts=PTS-STARTPTS,"
            f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1")


@contextmanager
def _rgb_frames(path, w, h, count, filters=None):
    size = w * h * 3
    args = ["-vf", filters] if filters else []
    with TemporaryFile() as errors, Popen([
        FFMPEG, "-nostdin", "-v", "error", "-threads", "1", "-filter_threads", "1", "-i", str(path),
        "-map", "0:v:0", "-an", *args, "-frames:v", str(count), "-fps_mode", "passthrough",
        "-threads", "1", "-pix_fmt", "rgb24", "-f", "rawvideo", "-",
    ], stdout=PIPE, stderr=errors) as process:
        def read():
            for _ in range(count):
                raw = process.stdout.read(size)
                if not raw:
                    break
                if len(raw) != size:
                    raise RuntimeError(f"不完整的接镜视频帧：{path.name}")
                yield raw
            if process.wait(timeout=30):
                errors.seek(0)
                raise RuntimeError(f"无法解码 {path.name}：{errors.read().decode(errors='replace')[-1200:]}")

        try:
            yield read()
        finally:
            if process.poll() is None:
                process.kill()


def _span(frames, first, last, path):
    """Read available handles and hold a valid boundary frame when a handle is absent."""
    previous = next(frames, None)
    if previous is None:
        raise ValueError(f"接镜区间没有可用画面：{path.name}")
    for index in range(first, last):
        raw = next(frames, None) if index > max(0, first) else previous
        if raw is not None:
            previous = raw
        yield previous, raw is not None and index >= 0
    next(frames, None)  # Check the decoder status on a fully consumed span.


def _smooth(value):
    return value * value * (3 - 2 * value)


def _progress(frame, start, hit, end):
    if frame == end - 1:
        return 1.
    if frame <= hit:
        return .60 * _smooth((frame - start) / (hit - start))
    return .60 + .40 * _smooth((frame - hit) / (end - 1 - hit))


def _match_frames(root, plan, transition, left, right, left_path, right_path, receipt):
    import numpy as np
    from PIL import ImageColor

    w, h = plan["width"], plan["height"]
    start, hit, end = (transition[key] for key in ("start_frame", "pivot_frame", "end_frame"))
    cx, cy = transition["center"]
    x = (np.arange(w, dtype=np.float32)[None, :] + .5) / w - cx
    y = (np.arange(h, dtype=np.float32)[:, None] + .5) / h - cy
    radius = np.hypot(x / .70, y / .64)
    if transition["kind"] == "aperture":
        distance = radius / radius.max()
    else:
        dx, dy = transition["direction"]
        axis = dx * x + dy * y
        distance = (axis - axis.min()) / (axis.max() - axis.min())
    tint = np.array(ImageColor.getrgb(transition["tint"]), np.float32) if "tint" in transition else None
    reflection = transition.get("reflection")
    handles = receipt["source_handles"] = {"incoming_before": 0, "outgoing_after": 0}
    with ExitStack() as stack:
        sources = []
        for shot, path in ((left, left_path), (right, right_path)):
            first = shot["source_in_frame"] + start - shot["start_frame"]
            last = first + end - start
            decoder = stack.enter_context(_rgb_frames(path, w, h, last - max(0, first),
                                                     picture_filter(plan, max(0, first), last)))
            sources.append(_span(decoder, first, last, path))
        overlay = None
        if reflection:
            path = project_file(root, reflection["source"])
            first = reflection["source_in_frame"]
            overlay = stack.enter_context(_rgb_frames(path, w, h, end - start,
                                                      picture_filter(plan, first, first + end - start)))
            local = (1 - _smooth(((radius - .14) / .30).clip(0, 1)))[..., None] * reflection["opacity"]

        for frame, (a, in_left), (b, in_right) in zip(range(start, end), *sources, strict=True):
            handles["incoming_before"] += int(frame < hit and in_right)
            handles["outgoing_after"] += int(frame >= hit and in_left)
            layer = next(overlay, None) if overlay is not None else None
            if overlay is not None and layer is None:
                raise ValueError(f"反射素材可用画面不足 {end - start} 帧：{reflection['source']}")
            t = _progress(frame, start, hit, end)
            if t == 0 or t == 1:
                yield a if t == 0 else b
                continue
            # A soft spatial boundary carries the eye across the shared shape or motion.
            front = t * 1.27 - .06
            matte = _smooth(((front - distance) / .20).clip(0, 1))[..., None]
            weight = .9 * matte + .1 * t
            values = np.frombuffer(a, np.uint8).reshape(h, w, 3).astype(np.float32)
            incoming = np.frombuffer(b, np.uint8).reshape(h, w, 3)
            values += (incoming - values) * weight
            energy = sin(pi * t) ** 2
            if tint is not None:
                glow = .2 * energy * 4 * matte * (1 - matte)
                values += (tint - values) * glow
            if layer is not None:
                reflected = np.frombuffer(layer, np.uint8).reshape(h, w, 3)
                values += (reflected - values) * (local * energy)
            yield np.rint(values).clip(0, 255).astype(np.uint8).tobytes()
        if overlay is not None:
            next(overlay, None)


def _impact_cues(impacts, fps):
    positions = {}
    for cue in impacts:
        hit = cue["frame"]
        for frame in range(hit, cue["end_frame"]):
            age = (frame - hit) * 24 / fps
            positions.setdefault(frame, []).append((cue, age))
    return positions


def _rebound(raw, size, cues):
    from PIL import Image, ImageChops, ImageDraw, ImageFilter

    w, h = size
    x = y = zoom = scan = 0.
    for cue, age in cues:
        sign = 1 if (cue["frame"] * 37 + 11) % 10 < 5 else -1
        strength = cue["strength"]
        x += sign * strength * exp(-age * .46) * cos(age * 2.02)
        y += strength * exp(-age * .61) * cos(age * 2.64)
        zoom += .07 * strength * exp(-age * .52)
        if cue["kind"] == "scan":
            scan += sign * strength * exp(-age * .8)
    x, y = x * w * .024, y * h * .020
    scale = 1 + max(min(zoom, .14), 2.05 * abs(x) / w, 2.05 * abs(y) / h)
    image = Image.frombytes("RGB", size, raw).transform(
        size, Image.Transform.AFFINE, (1 / scale, 0, w/2 - (w/2 + x)/scale,
                                      0, 1 / scale, h/2 - (h/2 + y)/scale), Image.Resampling.BICUBIC)
    shift = round(max(-.02, min(.02, scan * .013)) * w)
    if abs(shift) >= 2:
        pad = max(abs(shift) + 1, round(w * .045))
        for center, direction in ((.36, 1), (.63, -1)):
            top = round(h * center)
            band = image.crop((0, top, w, top + max(5, round(h * .06))))
            red, green, blue = band.split()
            band = Image.merge("RGB", (ImageChops.offset(red, shift * direction, 0), green,
                                      ImageChops.offset(blue, -shift * direction, 0)))
            mask = Image.new("L", band.size)
            ImageDraw.Draw(mask).rectangle((pad, 1, w - pad, band.height - 2), fill=180)
            image.paste(band, (0, top), mask.filter(ImageFilter.GaussianBlur(1)))
    return image.tobytes()


def render(root, plan, jobs, picture, target):
    shots = plan["shots"]
    transitions = [(i, row["transition_in"]) for i, row in enumerate(shots)
                   if row.get("transition_in", {}).get("kind") in MATCH_KINDS]
    impacts = plan.get("impacts", [])
    if not transitions and not impacts:
        return None
    w, h, fps, total = (plan[key] for key in ("width", "height", "fps", "frames"))
    cues = _impact_cues(impacts, fps)
    records = [{**row, "from_shot": shots[i-1]["id"], "to_shot": shots[i]["id"]} for i, row in transitions]
    starts = {row["start_frame"]: (i, row, record) for (i, row), record in zip(transitions, records, strict=True)}

    def frames():
        with _rgb_frames(picture, w, h, total) as base, ExitStack() as active:
            match = None
            for frame, raw in enumerate(base):
                if window := starts.get(frame):
                    index, row, record = window
                    left, right = (project_file(root, jobs[i]["path"]) for i in (index-1, index))
                    match = active.enter_context(closing(_match_frames(
                        root, plan, row, shots[index-1], shots[index], left, right, record)))
                    end = row["end_frame"]
                if match is not None:
                    raw = next(match)
                    if frame == end - 1:
                        next(match, None)
                        active.close()
                        match = None
                yield _rebound(raw, (w, h), cues[frame]) if frame in cues else raw

    quality = ["-crf", plan["encoding_crf"]] if "encoding_crf" in plan else []
    with closing(frames()) as images:
        code2video._pipe(["-f", "rawvideo", "-pix_fmt", "rgb24", "-video_size", f"{w}x{h}",
                          "-framerate", fps, "-i", "-", "-an", "-r", fps, "-frames:v", total,
                          "-c:v", "libx264", "-preset", "fast", *quality, "-pix_fmt", "yuv420p", target], images)
    return {"transitions": records, "impacts": impacts}
