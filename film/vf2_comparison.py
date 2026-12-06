"""Render matched frame windows from two VF 2.0 cuts for visual review."""
from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory

from .beat_sync import _run


def render(before, after, ranges, fps, output, work, *, audio):
    from PIL import Image, ImageDraw

    from . import code2video, vf2_execution
    from .film_sdk import probe_media

    info = probe_media(str(after))
    width = min(info["width"], 960) // 2 * 2
    height = round(width * info["height"] / info["width"] / 2) * 2
    header_height = 40
    banner = Image.new("RGB", (width * 2, header_height), "#111324")
    draw = ImageDraw.Draw(banner)
    font = code2video._font(20, False)
    draw.text((14, 8), "Before", fill="#efedf9", font=font)
    draw.text((width + 14, 8), "After", fill="#a8efff", font=font)
    draw.line((width, 0, width, header_height), fill="#69697d")
    header = work / "comparison-labels.png"
    banner.save(header)

    videos = []
    for index, (start, end) in enumerate(ranges):
        clip = work / f"comparison-part-{index:03}.mp4"
        window = (f"trim=start_frame={start}:end_frame={end},setpts=PTS-STARTPTS,"
                  f"scale={width}:{height}:force_original_aspect_ratio=decrease:force_divisible_by=2,"
                  f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1")
        layout = (f"[0:v]{window}[before];[1:v]{window}[after];"
                  "[before][after]hstack=shortest=1[row];[2:v]setsar=1[label];"
                  "[label][row]vstack=shortest=1[out]")
        _run(["-i", before, "-i", after, "-loop", 1, "-framerate", fps, "-i", header,
              "-filter_complex_threads", 1, "-filter_complex", layout, "-map", "[out]", "-an",
              "-frames:v", end - start, "-c:v", "libx264", "-preset", "fast", "-crf", 19,
              "-pix_fmt", "yuv420p", clip])
        videos.append(clip)
    listing = work / "comparison-clips.txt"
    listing.write_text("".join(f"file '{clip.name}'\n" for clip in videos), encoding="utf-8")
    args = ["-f", "concat", "-safe", 0, "-i", listing]
    if audio:
        args.extend(["-i", after])
    args.extend(["-map", "0:v:0", "-c:v", "copy"])
    if audio:
        names = [f"a{index}" for index in range(len(ranges))]
        filters = [f"[1:a]atrim=start={start / fps:.9f}:end={end / fps:.9f},asetpts=PTS-STARTPTS[{name}]"
                   for name, (start, end) in zip(names, ranges, strict=True)]
        filters.append("".join(f"[{name}]" for name in names) + f"concat=n={len(names)}:v=0:a=1[audio]")
        args.extend(["-filter_complex", ";".join(filters), "-map", "[audio]", "-c:a", "aac", "-b:a", "192k"])
    _run([*args, "-movflags", "+faststart", output])
    if vf2_execution._count_frames(output) != sum(end - start for start, end in ranges):
        raise RuntimeError("前后对比的帧数与选段不符")


def compare(pid, args):
    """Provide an A/B preview across two stored versions, including an explicit project fork."""
    from . import vf2_lyric_review, vf2_plan, vf2_seam_review, workspace as ws
    from .vf2_execution import _read
    from .music_agent import save

    root = ws.project_dir(pid)
    prior_root = ws.project_dir(args.get("previous_project") or pid)
    with ws.project_operation_lock(pid, "vf2"):
        before, _, previous = vf2_lyric_review.load_timeline(prior_root, args["before"])
        after, _, current = vf2_lyric_review.load_timeline(root, args["after"])
        if previous["fps"] != current["fps"]:
            raise ValueError("逐帧对照要求两版有相同帧率")
        total = min(previous["frames"], current["frames"])
        windows, measurement = [], {}
        if "seams" in args or args.get("locked_audio") or args.get("locked_lyrics") or "ignore_bottom" in args:
            rows = args.get("seams") or (current.get("picture_fx") or {}).get("transitions", [])
            windows = vf2_seam_review.seam_windows(rows, total)
            measurement = {"ignore_bottom": args.get("ignore_bottom", .2), "locked_audio": bool(args.get("locked_audio")),
                           "locked_lyrics": bool(args.get("locked_lyrics"))}
        preview = args.get("ranges") or ([{"start_frame": max(0, start - 1), "end_frame": min(total, end + 1)}
                                          for start, _, end in windows] if windows else [
                                              {"start_frame": 0, "end_frame": total}])
        ranges = vf2_lyric_review._merge_ranges(
            vf2_lyric_review._bounds(row, {"frames": total, "fps": current["fps"],
                                          "soundtrack": current["soundtrack"]})
            for row in preview)
        payload = ["vf2-compare-v1", previous["media_sha256"], current["media_sha256"], ranges]
        if windows:
            payload.extend(["seams-v1", prior_root.name, previous["id"], current["id"], windows, measurement])
        identity = vf2_plan.fingerprint(payload)[:16]
        destination = root / "composed" / f"compare-{identity}.mp4"
        receipt = destination.with_suffix(".json")
        result = _read(receipt)
        if not (destination.is_file() and result.get("media_sha256") == vf2_plan.file_digest(destination)):
            metrics = (vf2_seam_review.measure(before, after, previous, current, windows, **measurement)
                       if windows else None)
            with TemporaryDirectory(dir=destination.parent, prefix=".vf2-compare-") as temp:
                work = Path(temp)
                output = work / "preview.mp4"
                render(before, after, ranges, current["fps"], output, work, audio=current["has_audio"])
                result = {"comparison": destination.relative_to(root).as_posix(), "before": previous["id"],
                          "after": current["id"], "previous_project": prior_root.name, "fps": current["fps"],
                          "ranges": ranges, "audio": "after" if current["has_audio"] else "none",
                          "media_sha256": vf2_plan.file_digest(output)}
                if metrics:
                    result["seam_metrics"] = metrics
                output.replace(destination)
                save(receipt, result)
        delivery_path = root / "delivery_manifest.json"
        delivery = _read(delivery_path)
        if delivery.get("vf2_timeline") == current["id"]:
            evidence = receipt.relative_to(root).as_posix()
            files = delivery["files"]
            additions = ({"comparison": result["comparison"], "comparison_evidence": evidence}
                         if not current.get("lyric_review") else {})
            if result.get("seam_metrics"):
                additions["seam_evidence"] = evidence
            if any(files.get(key) != value for key, value in additions.items()):
                files.update(additions)
                save(delivery_path, delivery)
        return result
