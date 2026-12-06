"""Compare a visible source action with the frame that reached the VF 2.0 cut."""
from __future__ import annotations

from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile

from . import code2video, vf2_execution, vf2_lyric_review, vf2_plan, workspace as ws
from .beat_sync import _run
from .music_agent import save


def _frames(path, frames, filters):
    import numpy as np

    condition = "+".join(f"eq(n\\,{frame})" for frame in frames)
    raw = _run(["-i", path, "-an", "-vf", f"{filters}select={condition},scale=256:128",
                "-fps_mode", "passthrough", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"])
    samples = np.frombuffer(raw, np.uint8)
    if samples.size != len(frames) * 128 * 256 * 3:
        raise ValueError(f"{path.name} 无法解码出指定的动作帧")
    return samples.reshape(len(frames), 128, 256, 3)


def _approved_soundtrack(root, pid, plan):
    if plan["soundtrack"]:
        analysis = vf2_plan.current_analysis(pid, root)
        return next(row for row in analysis["audio"]["tracks"]
                    if row["source_sha256"] == plan["soundtrack"]["sha256"])
    return {}


def _image(path, matches):
    from PIL import Image, ImageDraw

    sheet = Image.new("RGB", (788, 168 * len(matches)), "#111324")
    draw = ImageDraw.Draw(sheet)
    font = code2video._font(15, False)
    for index, (row, reference, center, closest) in enumerate(matches):
        for left, title, frame in ((4, f"{row['shot']}  /  Source {row['source_frame']}", reference),
                                   (266, f"Cut target {row['target_frame']}", center),
                                   (528, f"Closest frame {row['closest_frame']}", closest)):
            top = index * 168
            draw.text((left + 3, top + 7), title, font=font, fill="#edeaf4")
            sheet.paste(Image.fromarray(frame), (left, top + 29))
    encoded = BytesIO()
    sheet.save(encoded, format="JPEG", quality=90)
    path.write_bytes(encoded.getvalue())


def verify(pid, args):
    import numpy as np

    root = ws.project_dir(pid)
    with ws.project_operation_lock(pid, "vf2"):
        plan = vf2_plan.load_current(pid, root)
        delivery_path = root / "delivery_manifest.json"
        delivery = vf2_execution._read(delivery_path)
        video, _, timeline = vf2_lyric_review.load_timeline(root, args.get("id") or delivery.get("vf2_timeline"))
        if timeline.get("revision") != plan["revision"]:
            raise ValueError("动作对点复核需要当前导演计划对应的成片")
        shots = {row["id"]: row for row in timeline["shots"]}
        rows = args.get("observations") or [
            {"shot": row["id"], **row["action"]} for row in shots.values() if row.get("action")]
        if not rows:
            raise ValueError("先编译 action 锚点，或传入逐帧观察 observations")
        track = _approved_soundtrack(root, pid, plan)
        events = {row["id"]: row for row in track.get("events", [])}
        fps, width, height = plan["fps"], plan["width"], plan["height"]
        montage, checks = [], []
        source_scale = (f"fps={fps},scale={width}:{height}:force_original_aspect_ratio=decrease,"
                        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,")
        for row in rows:
            shot = shots.get(row.get("shot"))
            first, target = row.get("source_frame"), row.get("target_frame")
            if (shot is None or type(first) is not int or type(target) is not int or first < 0
                    or not shot["start_frame"] <= target < shot["end_frame"]):
                raise ValueError("观察须包含已合成镜头、源帧以及该镜头内的成片目标帧")
            source = vf2_plan.project_file(root, shot["actual_asset"])
            if vf2_plan.file_digest(source) != shot["sha256"]:
                raise ValueError(f"{shot['id']} 的已采用镜头文件已变更")
            event_id = row.get("event")
            if event_id and event_id not in events:
                raise ValueError(f"找不到原曲锚点 {event_id}")
            event = events.get(event_id)
            event_frame = vf2_plan._track_frame(event["source_time_s"], plan["soundtrack"], fps) if event else None
            candidates = list(range(max(shot["start_frame"], target - 3), min(shot["end_frame"], target + 4)))
            reference = _frames(source, [first], source_scale)[0]
            observed = _frames(video, candidates, "")
            # Use the upper region for comparison. Apply the planned dip to the reference if present.
            expected = reference[:84].astype(np.float32)
            dips = [(other["start_frame"], other["transition_in"]["frames"])
                    for other in shots.values() if other.get("transition_in")]
            factors = [1 - max((round(255 * max(0., 1 - abs(frame - cut) / radius)) / 255
                                for cut, radius in dips), default=0.) for frame in candidates]
            references = expected * np.asarray(factors)[:, None, None, None]
            distances = np.abs(observed[:, :84] - references).mean(axis=(1, 2, 3))
            target_index = candidates.index(target)
            best_index = min(range(len(candidates)), key=lambda index: (distances[index], abs(index - target_index)))
            result = {"shot": shot["id"], "source_frame": first, "target_frame": target,
                      "source_frame_at_target": shot["source_in_frame"] + target - shot["start_frame"],
                      "event": event, "event_frame": event_frame,
                      "closest_frame": candidates[best_index],
                      "target_mean_rgb_delta": round(float(distances[target_index]), 4),
                      "closest_mean_rgb_delta": round(float(distances[best_index]), 4),
                      "event_delta_frames": target - event_frame if event is not None else None}
            if row.get("observation"):
                result["observation"] = row["observation"]
            checks.append(result)
            montage.append((result, reference, observed[target_index], observed[best_index]))

        identity = vf2_plan.fingerprint(["vf2-action-review-v1", timeline["id"], rows])[:16]
        path = root / "reviews" / f"vf2-actions-{identity}.json"
        image = path.with_suffix(".jpg")
        # Write the complete JSON last so the delivery never points to a partial image.
        with NamedTemporaryFile(dir=path.parent, suffix=".jpg", delete=False) as tmp:
            temp = Path(tmp.name)
        try:
            _image(temp, montage)
            temp.replace(image)
        finally:
            temp.unlink(missing_ok=True)
        result = {"contract": "vibefilming.action-review/v1", "timeline_id": timeline["id"],
                  "fps": fps, "checks": checks, "preview": image.relative_to(root).as_posix()}
        save(path, result)
        if timeline["id"] == delivery.get("vf2_timeline"):
            delivery["files"].update(action_evidence=path.relative_to(root).as_posix(),
                                     action_preview=image.relative_to(root).as_posix())
            save(delivery_path, delivery)
        return {"path": path.relative_to(root).as_posix(), **result}
