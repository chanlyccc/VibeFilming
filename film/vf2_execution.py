"""Route individual generation units and complete one revision of a VF 2.0 film."""
from __future__ import annotations

import json
import math
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory

from . import artifact_contracts, code2video, film_sdk as sdk, vf2_picture_fx, vf2_plan, workspace as ws
from .beat_sync import _run
from .music_agent import save

TERMINAL_ERRORS = {"failed", "cancelled", "expired", "rejected"}
ACTIVE_PROVIDER = {"submitting", "submitted", "queued", "pending", "running", "unknown", "download_pending"}


def _read(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def _count_frames(video):
    result = _run(["-i", video, "-map", "0:v:0", "-an",
                   "-progress", "pipe:1", "-nostats", "-f", "null", "-"]).decode()
    counts = [int(line.removeprefix("frame=").strip())
              for line in result.splitlines() if line.startswith("frame=")]
    if not counts or counts[-1] < 1:
        raise RuntimeError(f"视频无法解码出画面：{Path(video).name}")
    return counts[-1]


def _beat_frames(root, plan):
    if not plan["soundtrack"]:
        return set()
    soundtrack = plan["soundtrack"]
    analysis = _read(root / "analysis.json")
    track = next(track for track in analysis["audio"]["tracks"] if track["source_sha256"] == soundtrack["sha256"])
    return {vf2_plan._track_frame(event["source_time_s"], soundtrack, plan["fps"])
            for event in track["events"] if event["kind"] == "beat"
            and soundtrack["start_s"] <= event["source_time_s"] < soundtrack["end_s"]}


def _provider_request(handler, root, plan, shot):
    from . import tools

    fps = plan["fps"]
    profile = tools._video_profile(handler)
    need = math.ceil((shot["source_in_frame"] + shot["end_frame"] - shot["start_frame"]) / fps)
    options = dict(shot.get("video", {}))
    allowed = {"ratio", "resolution", "duration", "generate_audio",
               "reference_images", "reference_video_urls", "reference_audio_urls",
               "first_frame", "last_frame", "omni_reference_task_type", "output_format"}
    if set(options) - allowed:
        raise ValueError("该普通视频参数不在现有生成入口的支持范围内")
    aspect = str(Fraction(plan["width"], plan["height"])).replace("/", ":")
    if aspect == "1":
        aspect = "1:1"
    if "ratio" not in options:
        options["ratio"] = ("adaptive" if options.get("first_frame")
                            or options.get("omni_reference_task_type") in {"edit", "extend"}
                            else aspect if aspect in profile.ratios else "adaptive")
    options.setdefault("duration", max(need, profile.min_output_duration))
    if options["duration"] != -1 and options["duration"] < need:
        raise ValueError("普通视频请求时长小于计划采用长度")
    options.setdefault("generate_audio", shot["keep_audio"])
    refs = {}
    for field in ("reference_images", "reference_video_urls", "reference_audio_urls", "first_frame", "last_frame"):
        values = options.get(field) or []
        values = [values] if isinstance(values, str) else values
        for ref in values:
            if ref.startswith(("https://", "http://", "asset://")):
                refs[ref] = None
            else:
                path = tools._resolve_project_media_reference(handler, ref)
                refs[ref] = vf2_plan.file_digest(vf2_plan.project_file(root, path))
    data = {"prompt": shot["prompt"], "unit_id": shot["id"], **options}
    return data, vf2_plan.fingerprint({"payload": data, "profile": profile.model_id, "refs": refs})


def _code_request(root, plan, shot, cues):
    image = shot["code"]["image"]
    image_hash = vf2_plan.file_digest(vf2_plan.project_file(root, image)) if image else None
    scene = shot["code"].get("scene")
    request = [shot["code"], image_hash, sorted(cues), shot["start_frame"],
               shot["end_frame"], plan["width"], plan["height"], plan["fps"]]
    if scene:
        request.insert(2, vf2_plan.file_digest(vf2_plan.project_file(root, scene)))
    if shot["code"].get("renderer") == "threejs":
        from .renderer_tools import runtime_digest, three_runtime
        request.insert(3, runtime_digest(three_runtime()))
    if "music" in shot:
        from .canvas_video import MUSIC_RUNTIME
        request.append({"music": shot["music"], "runtime": vf2_plan.file_digest(MUSIC_RUNTIME)})
    if "encoding_crf" in plan:
        request.append(plan["encoding_crf"])
    return vf2_plan.fingerprint(request)


def _shot_cues(root, plan, shot):
    return {frame for frame in _beat_frames(root, plan)
            if shot["start_frame"] <= frame < shot["end_frame"]}


def _reuse_request(shot, source):
    return vf2_plan.fingerprint([shot["route"], shot["source"], vf2_plan.file_digest(source)])


def _shot_request(handler, root, plan, shot):
    if shot["route"] == "video":
        return _provider_request(handler, root, plan, shot)[1]
    if shot["route"] == "reuse":
        return _reuse_request(shot, vf2_plan.project_file(root, shot["source"]))
    return _code_request(root, plan, shot, _shot_cues(root, plan, shot))


def _update_progress(pid, root, plan):
    ids = [row["id"] for row in plan["shots"]]
    done = sum(_read(root / "shots" / "vf2" / sid / "job.json").get("status") == "ready" for sid in ids)
    ws.update_phase(pid, "animate", status="done" if done == len(ids) else "in_progress",
                    shots_done=done, shots_total=len(ids), artifact=str(root / "shots" / "vf2"))


def _bind_source(root, receipt, file):
    metadata = sdk.probe_media(str(file), accurate_duration=True)
    receipt.update(status="ready", path=file.relative_to(root).as_posix(),
                   duration_s=metadata["duration"], observed_frames=metadata["estimated_frames"],
                   actual_fps=metadata["fps"], has_audio=metadata["has_audio"],
                   sha256=vf2_plan.file_digest(file))


def _execute_provider(handler, pid, root, shot, plan, job_path, retry):
    from . import tools

    data, key = _provider_request(handler, root, plan, shot)
    previous = _read(job_path)
    job = previous if previous.get("request") == key else {}
    if not job:
        if previous and not retry:
            raise ValueError("该镜头已有不同参数的提交或结果，请确认采用新参数并传 retry=true")
        if previous.get("status") in ACTIVE_PROVIDER:
            raise ValueError("旧普通视频任务仍待确认，请恢复原参数查询后再修改镜头")
        job = {"id": shot["id"], "route": "video", "request": key, "status": "planned"}
        save(job_path, job)

    if job.get("status") == "ready":
        file = root / job["path"]
        if file.is_file() and vf2_plan.file_digest(file) == job["sha256"]:
            return job
    state = tools.seedance_submission_status(pid, shot["id"])
    if job.get("status") in ("submitting", "unknown"):
        new_tasks = set(state["task_ids"]) - set(job.get("earlier_tasks", []))
        if len(new_tasks) != 1 or state["submission_unknown"]:
            raise RuntimeError("普通视频提交结果未知，请核查现有任务，避免重复提交")
        job.update(status="submitted", task_id=new_tasks.pop())
        save(job_path, job)
    if not job.get("task_id") or job.get("status") in TERMINAL_ERRORS:
        if job.get("status") in TERMINAL_ERRORS and not retry:
            return job
        if state["submission_unknown"]:
            raise RuntimeError("普通视频提交状态未知，需沿用原任务核查，避免重复提交")
        if not job.get("task_id") and state["task_ids"] and not previous.get("task_id"):
            raise ValueError("该镜头 ID 已有其他生成记录，请使用独立的镜头 ID")
        output_name = f"vf2-{shot['id']}-{key[:10]}-{state['attempts_used'] + 1}"
        job.pop("task_id", None)
        job.update(status="submitting", output_name=output_name, earlier_tasks=state["task_ids"])
        save(job_path, job)
        try:
            result = tools._gen_video_t2v(handler, {**data, "name": output_name})
        except ValueError:
            job["status"] = "planned"
            save(job_path, job)
            raise
        except sdk.VideoSubmissionError as exc:
            job["status"] = "rejected" if sdk.is_confirmed_video_rejection(str(exc)) else "unknown"
            save(job_path, job)
            raise
        job.update(status="submitted", task_id=result["task_id"],
                   output_format=result["output_format"], model=result["model"])
        save(job_path, job)
        return job
    query = tools._query_video_task(handler, {
        "task_id": job["task_id"], "wait": False,
        "save_name": job["output_name"],
        **({"output_format": job["output_format"]} if job.get("output_format") else {}),
    })
    job["status"] = query["status"]
    if query.get("path"):
        _bind_source(root, job, vf2_plan.project_file(root, query["path"]))
    elif query["status"] == "succeeded":
        job["status"] = "download_pending"
        job["error"] = query.get("download_error", "云端完成，视频待下载")
    elif query.get("error"):
        job["error"] = query["error"]
    save(job_path, job)
    return job


def run_shot(handler, args):
    from . import tools

    pid = tools._active_pid(handler)
    root = ws.project_dir(pid)
    with ws.project_operation_lock(pid, "vf2"):
        plan = vf2_plan.load_current(pid, root)
        shot = next((row for row in plan["shots"] if row["id"] == args["id"]), None)
        if shot is None:
            raise ValueError("导演计划中没有该镜头")
        directory = root / "shots" / "vf2" / shot["id"]
        directory.mkdir(parents=True, exist_ok=True)
        job_path = directory / "job.json"
        if shot["route"] == "video":
            result = _execute_provider(handler, pid, root, shot, plan, job_path, args.get("retry", False))
        else:
            before = _read(job_path)
            if before.get("route") == "video" and before.get("status") in ACTIVE_PROVIDER:
                raise ValueError("该镜头仍有待核查的普通视频任务，请先恢复原路线完成查询")
            if shot["route"] == "reuse":
                source = vf2_plan.project_file(root, shot["source"])
                key = _reuse_request(shot, source)
            else:
                cues = _shot_cues(root, plan, shot)
                key = _code_request(root, plan, shot, cues)
                source = directory / f"{key[:16]}.mp4"
                if not source.is_file():
                    with TemporaryDirectory(dir=directory) as temp:
                        preview = Path(temp) / "shot.mp4"
                        code2video.render_shot(root, plan, shot, cues, preview)
                        if _count_frames(preview) != shot["end_frame"] - shot["start_frame"]:
                            raise ValueError("代码镜头实际帧数与导演计划不符")
                        preview.replace(source)
            result = {"id": shot["id"], "route": shot["route"], "request": key}
            if shot["route"] == "code2video":
                result["backend"] = code2video.shot_backend(shot["code"])
            if before.get("request") == key and before.get("status") == "ready":
                result = before
            else:
                _bind_source(root, result, source)
                save(job_path, result)
        if result.get("plan_revision") != plan["revision"]:
            result["plan_revision"] = plan["revision"]
            save(job_path, result)
        _update_progress(pid, root, plan)
        return result


def _audio_samples(frame, fps):
    return round(frame * 48000 / fps)


def _normalize_shot(plan, shot, source, input_has_audio, work, *, include_audio=True):
    fps = plan["fps"]
    first = shot["source_in_frame"]
    frames = shot["end_frame"] - shot["start_frame"]
    video = work / f"{shot['id']}.mp4"
    filters = vf2_picture_fx.picture_filter(plan, first, first + frames)
    quality = ["-crf", plan["encoding_crf"]] if "encoding_crf" in plan else []
    # Declare the encoder cadence explicitly so the MP4 edit list retains the final trimmed frame.
    _run(["-i", source, "-map", "0:v:0", "-an", "-vf", filters, "-r", fps, "-frames:v", frames,
          "-c:v", "libx264", "-preset", "fast", *quality, "-pix_fmt", "yuv420p", video])
    if _count_frames(video) != frames:
        raise ValueError(f"{shot['id']} 的可用画面不足 {frames} 帧，请调整入点或重新生成")

    if not include_audio:
        return video, None
    audio = work / f"{shot['id']}.wav"
    samples = (_audio_samples(shot["end_frame"], fps) - _audio_samples(shot["start_frame"], fps))
    if input_has_audio and shot["keep_audio"]:
        offset = _audio_samples(first, fps)
        args = ["-i", source, "-map", "0:a:0", "-af",
                f"aresample=48000,atrim=start_sample={offset},asetpts=PTS-STARTPTS,apad,atrim=end_sample={samples}"]
    else:
        args = ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-af", f"atrim=end_sample={samples}"]
    _run([*args, "-ac", 2, "-ar", 48000, "-c:a", "pcm_s16le", audio])
    return video, audio


def _job_inputs(handler, root, plan):
    jobs = []
    for shot in plan["shots"]:
        job = _read(root / "shots" / "vf2" / shot["id"] / "job.json")
        if job.get("status") != "ready" or job.get("route") != shot["route"]:
            raise ValueError(f"{shot['id']} 还没有已完成的片段，请先运行 vf2_render_shot")
        source = vf2_plan.project_file(root, job["path"])
        if job.get("request") != _shot_request(handler, root, plan, shot):
            raise ValueError(f"{shot['id']} 的镜头参数已变更，请更新该片段")
        if vf2_plan.file_digest(source) != job["sha256"]:
            raise ValueError(f"{shot['id']} 文件已变化，请重新登记已采用片段")
        jobs.append(job)
    return jobs


def _assemble_picture(root, plan, jobs, work, *, include_audio=True):
    clips = [_normalize_shot(plan, shot, vf2_plan.project_file(root, job["path"]),
                             job["has_audio"], work, include_audio=include_audio)
             for shot, job in zip(plan["shots"], jobs, strict=True)]
    picture = work / "picture.mp4"
    encoding = {"crf": plan["encoding_crf"], "preset": "fast"} if "encoding_crf" in plan else {}
    assembly = sdk.video_concat([str(path) for path, _ in clips], picture, crossfade=0, fps=plan["fps"],
                                transitions=[{"type": "cut"} for _ in clips[1:]], **encoding)
    cuts = [round(row["start"] * plan["fps"]) for row in assembly["timeline"][1:]]
    if cuts != [row["start_frame"] for row in plan["shots"][1:]]:
        raise RuntimeError("FFmpeg 拼接切点与计划帧不一致")
    enhanced = work / "picture-fx.mp4"
    effects = vf2_picture_fx.render(root, plan, jobs, picture, enhanced)
    return enhanced if effects else picture, [audio for _, audio in clips], cuts, effects


def _mux(root, plan, picture, native_paths, keep_native, destination, work):
    total = _audio_samples(plan["frames"], plan["fps"])
    inputs = ["-i", picture]
    filters = []
    audio_streams = []
    if keep_native:
        listing = work / "native_audio.txt"
        listing.write_text("".join(f"file '{path.name}'\n" for path in native_paths), encoding="utf-8")
        inputs.extend(["-f", "concat", "-safe", "0", "-i", listing])
        filters.append(f"[1:a]apad,atrim=end_sample={total}[native]")
        audio_streams.append("[native]")
    sound = plan.get("soundtrack")
    if sound:
        file = vf2_plan.project_file(root, sound["path"])
        if sound["sha256"] != vf2_plan.file_digest(file):
            raise ValueError("最终音轨与分析结果来源不一致")
        stream = 2 if keep_native else 1
        start = round(sound["start_s"] * 48000)
        end = round(sound["end_s"] * 48000)
        offset = _audio_samples(sound["offset_frame"], plan["fps"])
        inputs.extend(["-i", file])
        filters.append(f"[{stream}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
                       f"atrim=start_sample={start}:end_sample={end},asetpts=PTS-STARTPTS,"
                       f"volume={sound['gain']},adelay={offset}S:all=1,apad,atrim=end_sample={total}[music]")
        audio_streams.append("[music]")
    if len(audio_streams) > 1:
        filters.append("".join(audio_streams) + "amix=inputs=2:normalize=0,alimiter=limit=0.98:latency=1[audio]")
        audio_streams = ["[audio]"]
    audio = (["-filter_complex", ";".join(filters), "-map", audio_streams[0], "-c:a", "aac", "-b:a", "192k"]
             if audio_streams else ["-an"])
    _run([*inputs, "-map", "0:v:0", "-c:v", "copy", *audio, "-movflags", "+faststart", destination])


def compose(handler):
    from . import tools

    pid = tools._active_pid(handler)
    root = ws.project_dir(pid)
    with ws.project_operation_lock(pid, "vf2"):
        plan = vf2_plan.load_current(pid, root)
        jobs = _job_inputs(handler, root, plan)
        from . import vf2_art_direction
        vf2_art_direction.require_reviews(root, plan, jobs)
        timeline_id = vf2_plan.fingerprint([plan["revision"], [job["sha256"] for job in jobs]])[:16]
        delivery = _read(root / "delivery_manifest.json")
        if delivery.get("revision") == plan["revision"] and delivery.get("lyrics_base") == timeline_id:
            from . import vf2_lyric_review
            output, receipt, saved = vf2_lyric_review.load_timeline(root, delivery["vf2_timeline"])
            if not vf2_lyric_review._evidence_files_valid(root, saved):
                raise ValueError("当前歌词修订的交付证据已变化，请用原复核决定重新 apply")
            return _publish_compose(pid, root, output, receipt, saved)
        output = root / "composed" / f"vf2-{timeline_id}.mp4"
        receipt = output.with_suffix(".timeline.json")
        revision = plan["revision"]
        if output.is_file() and receipt.is_file():
            saved = _read(receipt)
            if saved.get("media_sha256") == vf2_plan.file_digest(output):
                return _publish_compose(pid, root, output, receipt, saved)
        ws.update_phase(pid, "compose", status="in_progress")
        with TemporaryDirectory(dir=root / "composed", prefix=".vf2-") as temp:
            work = Path(temp)
            picture, audio, actual_cuts, effects = _assemble_picture(root, plan, jobs, work)
            texted = work / "with_layers.mp4"
            layer = code2video.render_layer(picture, plan, texted)
            native = any(shot["keep_audio"] and job["has_audio"] for shot, job in zip(plan["shots"], jobs))
            final = work / "final.mp4"
            _mux(root, plan, texted if layer else picture, audio, native, final, work)
            frames = _count_frames(final)
            metadata = sdk.probe_media(str(final))
            expected_audio = bool(native or plan["soundtrack"])
            if (frames != plan["frames"] or metadata["has_audio"] != expected_audio
                    or (metadata["width"], metadata["height"]) != (plan["width"], plan["height"])):
                raise RuntimeError("成片帧数、画幅或音轨与导演计划不一致")
            final.replace(output)
        record = {
            "contract": artifact_contracts.TIMELINE, "id": timeline_id, "revision": revision,
            "path": output.relative_to(root).as_posix(), "frames": frames, "fps": plan["fps"],
            "duration": frames / plan["fps"], "cut_frames": actual_cuts, "has_audio": expected_audio,
            "soundtrack": plan["soundtrack"], "code2video": layer,
            "media_sha256": vf2_plan.file_digest(output), "structural_checks_passed": True,
            "shots": [{**shot, "actual_asset": job["path"], "sha256": job["sha256"],
                       "model": job.get("model"), "backend": job.get("backend")}
                      for shot, job in zip(plan["shots"], jobs)],
        }
        if effects:
            record["picture_fx"] = effects
        save(receipt, record)
        return _publish_compose(pid, root, output, receipt, record)


def _publish_compose(pid, root, output, receipt, record):
    progress = ws.read_manifest(pid).get("phases", {})
    if progress.get("compose", {}).get("artifact") != str(output):
        ws.update_phase(pid, "review", status="pending",
                        note="成片可解码，待确认实际画面、字幕和听感")
    ws.update_phase(pid, "compose", status="done", artifact=str(output))
    delivery = root / "delivery_manifest.json"
    existing = _read(delivery)
    if existing.get("vf2_timeline") != record["id"]:
        if existing.get("vf2_timeline"):
            archive = root / "composed" / f"vf2-{existing['vf2_timeline']}.delivery.json"
            if not archive.is_file():
                save(archive, existing)
        files = {"video": record["path"], "timeline": receipt.relative_to(root).as_posix()}
        manifest = {
            "contract": artifact_contracts.DELIVERY_MANIFEST, "status": "partial",
            "vf2_timeline": record["id"], "revision": record["revision"],
            "files": files,
            "remaining": ["成片审查"],
        }
        if lyric_review := record.get("lyric_review"):
            files.update(lyric_review["files"])
            manifest["lyrics_base"] = lyric_review["base_compose"]
        save(delivery, manifest)
    return {**record, "status": "ready", "video": str(output), "timeline": str(receipt),
            "delivery": str(delivery)}


def review(pid, args):
    root = ws.project_dir(pid)
    with ws.project_operation_lock(pid, "vf2"):
        plan = vf2_plan.load_current(pid, root)
        delivery_path = root / "delivery_manifest.json"
        delivery = _read(delivery_path)
        if delivery.get("vf2_timeline") != args["id"] or delivery.get("revision") != plan["revision"]:
            raise ValueError("审查必须对应当前导演计划生成的成片")
        video = vf2_plan.project_file(root, delivery["files"]["video"])
        timeline = _read(vf2_plan.project_file(root, delivery["files"]["timeline"]))
        if vf2_plan.file_digest(video) != timeline["media_sha256"]:
            raise ValueError("导出视频已变化，请重新生成和审查")
        findings = vf2_plan.required_text(args.get("findings"), "实际审查观察")
        passed = args.get("passed") is True
        record = {"contract": artifact_contracts.REVIEW_FINAL, "passed": passed,
                  "timeline_id": args["id"], "video": delivery["files"]["video"], "findings": findings}
        artifact = root / "reviews" / f"vf2-review-{timeline['id']}.json"
        save(artifact, record)
        delivery["status"] = "passed" if passed else "partial"
        delivery["files"]["review"] = artifact.relative_to(root).as_posix()
        delivery["remaining"] = [] if passed else [findings]
        save(delivery_path, delivery)
        ws.update_phase(pid, "review", status="done" if passed else "blocked", artifact=str(artifact))
        return {**record, "delivery": str(delivery_path)}
