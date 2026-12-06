"""Measure actual adjacent frames on a shared VF2 timeline."""
from __future__ import annotations

from . import film_sdk, vf2_lyric_review
from .vf2_picture_fx import _rgb_frames


def _jumps(video, windows, width, height, keep_rows):
    import numpy as np

    condition = "+".join(f"between(n\\,{first}\\,{last - 1})" for first, last in windows)
    filters = f"select={condition},scale={width}:{height},format=rgb24,crop={width}:{keep_rows}:0:0"
    jumps = {}
    count = sum(last - first for first, last in windows)
    selected = ((frame, first) for first, last in windows for frame in range(first, last))
    with _rgb_frames(video, width, keep_rows, count, filters) as images:
        for (frame, first), raw in zip(selected, images, strict=True):
            pixel = np.frombuffer(raw, dtype=np.uint8).astype(np.int16)
            if frame > first:
                jumps[frame] = round(float(np.abs(pixel - previous).mean()), 3)
            previous = pixel
    return jumps


def seam_windows(rows, total):
    windows = []
    for row in rows:
        first, pivot, last = (row.get(key) for key in ("start_frame", "pivot_frame", "end_frame"))
        if (any(type(n) is not int for n in (first, pivot, last))
                or not 0 <= first <= pivot < last <= total or pivot == 0):
            raise ValueError(f"接镜窗须满足 0 ≤ 起始帧 ≤ 重音帧 < 结束帧 ≤ {total}，重音帧至少为 1")
        windows.append((first, pivot, last))
    if not windows:
        raise ValueError("请提供接镜帧窗，或采用带原生匹配接镜的新版成片")
    return windows


def _caption_timing(timeline):
    fields = ("text", "start_frame", "end_frame")
    rows = (timeline.get("code2video") or {}).get("caption_intervals", [])
    return [(tuple(row[key] for key in fields),
             [tuple(word.get(key) for key in (*fields, "text_start")) for word in row.get("words", [])])
            for row in rows]


def measure(before, after, previous, current, windows, *, ignore_bottom=.2, locked_audio=False, locked_lyrics=False):
    if previous["fps"] != current["fps"] or previous["frames"] != current["frames"]:
        raise ValueError("逐帧测量需要两版有同一帧率和总帧数")
    if type(ignore_bottom) not in (int, float) or not 0 <= ignore_bottom < 1:
        raise ValueError("略去的底部画面比例须满足 0 ≤ 比例 < 1")

    verified = {}
    if locked_audio:
        verified["audio"] = vf2_lyric_review._compare_audio(before, after, previous["has_audio"])
    if locked_lyrics:
        if _caption_timing(previous) != _caption_timing(current):
            raise ValueError("两版的烧录字幕或逐词区间发生变化")
        verified["caption_intervals_equal"] = True

    physical_before, physical_after = (film_sdk.probe_media(str(path)) for path in (before, after))
    w, h = physical_after["width"], physical_after["height"]
    if physical_before["width"] * h != physical_before["height"] * w:
        raise ValueError("逐帧测量需要两版有同一画幅比例")
    ratio = 320 / max(w, h)
    width, height = max(2, round(w * ratio / 2) * 2), max(2, round(h * ratio / 2) * 2)
    keep_rows = max(1, round(height * (1 - ignore_bottom)))
    total = current["frames"]
    decode_windows = vf2_lyric_review._merge_ranges((max(0, first - 1), min(total, last + 1))
                                                   for first, _, last in windows)
    old, new = (_jumps(video, decode_windows, width, height, keep_rows) for video in (before, after))
    results = []
    for first, pivot, last in windows:
        pairs = range(max(1, first), min(total - 1, last) + 1)
        results.append({"frames": [first, pivot, last], "pivot_s": round(pivot / current["fps"], 6),
                        "pivot_jump": {"before": old[pivot], "after": new[pivot]},
                        "peak_window_jump": {"before": max(old[frame] for frame in pairs),
                                             "after": max(new[frame] for frame in pairs)}})
    return {"before_timeline": previous["id"], "after_timeline": current["id"], "fps": current["fps"],
            "soundtrack_mapping_equal": (
                {k: v for k, v in (previous.get("soundtrack") or {}).items() if k != "path"}
                == {k: v for k, v in (current.get("soundtrack") or {}).items() if k != "path"}),
            "sample_size": [width, keep_rows], "ignore_bottom": ignore_bottom,
            "metric": "adjacent-frame RGB mean absolute difference (0–255)", "locked": verified, "seams": results}
