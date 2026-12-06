"""Measure actual adjacent frames at VF2 edit seams on a shared frame clock."""
from __future__ import annotations

import argparse
import json

from film import vf2_lyric_review, vf2_seam_review, workspace


def seam(value):
    try:
        first, pivot, last = map(int, value.split(":"))
    except ValueError:
        raise argparse.ArgumentTypeError("接镜格式为 起始帧:重音帧:结束帧") from None
    if not 0 <= first <= pivot < last or pivot == 0:
        raise argparse.ArgumentTypeError("须满足 0 ≤ 起始帧 ≤ 重音帧 < 结束帧，重音帧至少为 1")
    return first, pivot, last


def report(args):
    before_root = workspace.project_dir(args.before_project or args.project)
    after_root = workspace.project_dir(args.project)
    before, _, previous = vf2_lyric_review.load_timeline(before_root, args.before)
    after, _, current = vf2_lyric_review.load_timeline(after_root, args.after)
    keys = ("start_frame", "pivot_frame", "end_frame")
    windows = vf2_seam_review.seam_windows(
        (dict(zip(keys, window, strict=True)) for window in args.seam),
        min(previous["frames"], current["frames"]))
    return vf2_seam_review.measure(before, after, previous, current, windows,
                                  ignore_bottom=args.ignore_bottom, locked_audio=args.locked_audio,
                                  locked_lyrics=args.locked_lyrics)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True, help="新版的 VF2 项目 ID")
    parser.add_argument("--before-project", help="母片属于另一个项目时传入项目 ID")
    parser.add_argument("--before", required=True, help="母片时间轴 ID")
    parser.add_argument("--after", required=True, help="新版时间轴 ID")
    parser.add_argument("--seam", type=seam, action="append", required=True, help="起始帧:重音帧:结束帧，可重复")
    parser.add_argument("--ignore-bottom", type=float, default=.2, help="略去的底部画面比例，默认 0.2")
    parser.add_argument("--locked-audio", action="store_true", help="校验压缩音频和解码采样")
    parser.add_argument("--locked-lyrics", action="store_true", help="校验烧录字幕与逐词区间")
    try:
        result = report(parser.parse_args())
    except (ValueError, RuntimeError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
