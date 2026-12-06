"""Compile the director's VF 2.0 edit into one frame clock."""
from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path

from . import artifact_contracts, input_analysis, workspace as ws
from .music_events import SCENE_SIGNALS

CONTRACT = "vibefilming.production/v2"
PLAN_FILE = "director_plan.json"


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     allow_nan=False).encode()).hexdigest()


def file_digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest() if hasattr(hashlib, "file_digest") else _stream_hash(f)


def _stream_hash(file):
    sha = hashlib.sha256()
    for chunk in iter(lambda: file.read(1024 * 1024), b""):
        sha.update(chunk)
    return sha.hexdigest()


def project_file(root, name):
    if not isinstance(name, str) or not name.strip():
        raise ValueError("需要项目内的素材路径")
    path = (root / name).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError(f"素材不存在或不在当前项目中：{name}")
    return path


def seconds(value):
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
        raise ValueError("时刻必须是非负有限秒数")
    return float(value)


def required_text(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"需要{label}")
    return value.strip()


def asset_ref(root, name):
    return project_file(root, name).relative_to(root).as_posix()


def read_plan(root):
    path = root / PLAN_FILE
    record = json.loads(path.read_text(encoding="utf-8"))
    artifact_contracts.validate(path, record)
    return record


def current_analysis(pid, root):
    manifest = ws.read_manifest(pid)
    analysis = input_analysis._read(root)
    if (analysis.get("status") != "ready" or analysis.get("project_id") != pid
            or analysis.get("inputs") != input_analysis._snapshot(root, manifest)):
        raise ValueError("素材分析缺失或已过期，请先运行 analyze_project_inputs")
    return analysis


def _soundtrack(root, spec, analysis, fps):
    tracks = analysis["audio"]["tracks"]
    chosen = spec.get("soundtrack")
    if chosen is None:
        declared = [track for track in tracks if track["role"] == "soundtrack"]
        if len(declared) > 1:
            raise ValueError("有多条成片音轨候选，请指定要使用的一条")
        if not declared:
            return None, {}
        chosen = {"path": declared[0]["source"]["path"]}
    if not chosen:
        return None, {}

    source = asset_ref(root, chosen["path"])
    track = next((row for row in tracks if asset_ref(root, row["source"]["path"]) == source), None)
    if track is None:
        raise ValueError("成片音轨必须来自当前 analysis.json")
    start, end = track["selected_range_s"]
    start = seconds(chosen.get("start_s", start))
    end = seconds(chosen.get("end_s", end))
    offset_frame = round(seconds(chosen.get("offset_s", 0)) * fps)
    gain = seconds(chosen.get("gain", .8))
    if gain > 1 or not start < end <= track["duration_s"] + .001:
        raise ValueError("音轨选段越界或增益须在 0–1")
    return {
        "path": source, "sha256": track["source_sha256"], "start_s": start,
        "end_s": end, "offset_frame": offset_frame, "gain": gain,
    }, {**track, "events": {event["id"]: event for event in track["events"]}}


def _cue_frame(event_id, track, sound, fps):
    event = track.get("events", {}).get(event_id)
    if event is None:
        raise ValueError(f"当前成片音轨没有音乐事件 {event_id!r}")
    time = event["source_time_s"]
    if not sound["start_s"] <= time < sound["end_s"]:
        raise ValueError(f"音乐事件 {event_id} 在音轨选段之外")
    return _track_frame(time, sound, fps)


def _track_frame(source_s, sound, fps):
    return sound["offset_frame"] + round((source_s - sound["start_s"]) * fps)


def _position(row, key, track, sound, fps):
    event = row.get(f"{key}_event")
    if event is not None:
        return _cue_frame(event, track, sound, fps)
    return round(seconds(row.get(f"{key}_s")) * fps)


def _scene_music(row, shot, track, sound, fps):
    if shot.get("code", {}).get("kind") != "canvas" or not sound:
        raise ValueError("镜头内音乐驱动需要浏览器代码镜头和成片音轨")
    start, end = shot["start_frame"], shot["end_frame"]
    audio_start = sound["offset_frame"]
    audio_end = _track_frame(sound["end_s"], sound, fps)
    actions = {}
    for action in row.get("music_actions", []):
        name = required_text(action.get("id"), "音乐动作名称")
        event_id = required_text(action.get("event"), "音乐动作的事件 ID")
        frame = _cue_frame(event_id, track, sound, fps)
        if name in actions or not start <= frame < min(end, audio_end):
            raise ValueError(f"{shot['id']} 的音乐动作须有唯一名称且落在镜头内：{name}")
        event = track["events"][event_id]
        actions[name] = {"id": name, "frame": frame, "event": event_id,
                         "status": event.get("status", "candidate")}

    signals = {kind: [] for kind in SCENE_SIGNALS}
    for event in track["events"].values():
        kind, time = event["kind"], event["source_time_s"]
        if kind in signals and sound["start_s"] <= time < sound["end_s"]:
            frame = _track_frame(time, sound, fps)
            if frame < audio_end:
                signals[kind].append({"frame": frame, "id": event["id"],
                                      "status": event.get("status", "candidate"),
                                      **{key: event[key] for key in ("source", "strength") if key in event}})
    for kind, events in signals.items():
        events.sort(key=lambda event: event["frame"])
        before = [event for event in events if event["frame"] < start]
        during = [event for event in events if start <= event["frame"] < end]
        after = [event for event in events if event["frame"] >= end]
        signals[kind] = before[-1:] + during + after[:1]

    def span(item):
        first = _track_frame(item["start_s"], sound, fps)
        last = _track_frame(item["end_s"], sound, fps)
        return {"text": item["text"], "start_frame": first, "end_frame": max(first + 1, last)}

    lyrics = []
    for line in track.get("lyrics", {}).get("lines", []):
        if line["timing"] not in ("provided", "candidate"):
            continue
        entry = span(line)
        if max(start, audio_start, entry["start_frame"]) < min(end, audio_end, entry["end_frame"]):
            word_status = line.get("word_timing", line["timing"])
            lyrics.append({**entry, "status": line["timing"],
                           "words": [{**span(word), "status": word_status} for word in line.get("words", [])]})

    return {"audio_start_frame": audio_start, "audio_end_frame": audio_end,
            "source_start_s": sound["start_s"], "signals": signals,
            "lyrics": sorted(lyrics, key=lambda line: line["start_frame"]), "actions": list(actions.values())}


def _shot(root, row, cursor, track, sound, fps):
    uid = required_text(row.get("id"), "镜头 ID")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", uid):
        raise ValueError("镜头 ID 只使用英文字母、数字、下划线或连字符")
    end = _position(row, "end", track, sound, fps)
    snap = row.get("end_snap")
    snap_event = None
    if snap is not None:
        if snap not in ("beat", "downbeat") or not row.get("end_event"):
            raise ValueError("镜头贴拍需指定 end_event 和 beat 或 downbeat")
        anchor_time = track["events"][row["end_event"]]["source_time_s"]
        grid = [event for event in track["events"].values() if event["kind"] == snap
                and sound["start_s"] <= event["source_time_s"] <= anchor_time]
        if not grid:
            raise ValueError(f"{uid} 的切点锚点之前没有可用的 {snap}")
        snap_event = max(grid, key=lambda event: event["source_time_s"])
        end = _track_frame(snap_event["source_time_s"], sound, fps)
    if end <= cursor:
        raise ValueError(f"{uid} 的结束帧须晚于开始帧")
    route = row.get("route", "auto")
    if route == "auto":
        if row.get("source"):
            route = "reuse"
        elif row.get("visual_kind") == "graphic":
            route = "code2video"
        elif row.get("visual_kind") == "natural":
            route = "video"
    if route not in ("reuse", "code2video", "video"):
        raise ValueError(f"{uid} 须选择 route 或标明 natural/graphic")
    out = {
        "id": uid, "route": route, "start_frame": cursor, "end_frame": end,
        "end_event": row.get("end_event"), "source_in_frame": round(seconds(row.get("source_in_s", 0)) * fps),
        "reason": required_text(row.get("reason"), "镜头选择依据"),
        "keep_audio": bool(row.get("keep_audio", route != "code2video")),
    }
    if snap_event:
        out["end_snap"] = {"kind": snap, "event": snap_event["id"],
                           "status": snap_event.get("status", "candidate")}
    if row.get("title"):
        out["title"] = required_text(row["title"], "镜头标题")
    if row.get("storyboard"):
        storyboard = asset_ref(root, row["storyboard"])
        if Path(storyboard).suffix.lower() not in (".jpg", ".jpeg", ".png", ".webp"):
            raise ValueError("分镜预览需要项目内的 JPG、PNG 或 WebP")
        out["storyboard"] = storyboard
    if route == "reuse":
        out["source"] = asset_ref(root, row["source"])
    elif route == "video":
        out["prompt"] = required_text(row.get("prompt"), "普通视频提示词")
        out["video"] = row.get("video", {})
    else:
        from .code2video import validate_scene
        out["code"] = validate_scene(root, row["code"])
        if out["source_in_frame"]:
            raise ValueError("代码镜头以其起始帧渲染，不需要源入点")
    if row.get("music_reactive") or row.get("music_actions"):
        out["music"] = _scene_music(row, out, track, sound, fps)
    choice = row.get("tool_choice")
    if choice is not None:
        expected = {"reuse": "reuse", "video": "seedance"}.get(route)
        if route == "code2video":
            expected = out["code"].get("renderer", "code2video")
        if not isinstance(choice, dict) or choice.get("renderer") != expected:
            raise ValueError(f"{uid} 的导演工具选择须与实际执行路线一致")
        out["tool_choice"] = {
            "renderer": expected, "build": required_text(choice.get("build"), "建模或素材工作"),
            "selection_reason": required_text(choice.get("selection_reason"), "导演选型依据"),
        }
    if row.get("action"):
        action = row["action"]
        target = _cue_frame(action["event"], track, sound, fps)
        source_frame = round(seconds(action["observed_source_s"]) * fps)
        in_frame = source_frame - (target - cursor)
        if not cursor <= target < end or in_frame < 0 or route == "code2video":
            raise ValueError(f"{uid} 的动作锚点与镜头可用区间不匹配")
        out["source_in_frame"] = in_frame
        out["action"] = {"source_frame": source_frame, "target_frame": target, "event": action["event"]}
    return out


def _music_anchor(event_id, track, sound, fps):
    frame = _cue_frame(event_id, track, sound, fps)
    event = track["events"][event_id]
    return {"id": event_id, "frame": frame, "kind": event["kind"],
            "source_time_s": event["source_time_s"], "status": event.get("status", "candidate")}


def _pair(values, minimum, label):
    if not isinstance(values, (list, tuple)) or len(values) != 2 or any(
        type(n) not in (int, float) or not minimum <= n <= 1 for n in values
    ):
        raise ValueError(f"{label}须是两个 {minimum}–1 之间的数值")
    return list(values)


def _transition(root, row, previous, shot, track, sound, fps):
    from .vf2_picture_fx import MATCH_KINDS

    cut = shot["start_frame"]
    kind = row.get("kind")
    if not previous or kind not in (*MATCH_KINDS, "dip"):
        raise ValueError("转场须位于相邻两镜间，支持 dip、aperture 或 directional")
    if kind == "dip":
        before = after = round(seconds(row.get("duration_s", 0)) * fps)
    else:
        before, after = (round(seconds(row.get(key)) * fps) for key in ("before_s", "after_s"))
        if before + after < 3 or max(before, after) > round(1.5 * fps):
            raise ValueError("匹配接镜总长至少 3 帧，切点前后各支持最多 1.5 秒")
    if not (1 <= before <= cut - previous["start_frame"]
            and 1 <= after <= shot["end_frame"] - cut):
        raise ValueError(f"{shot['id']} 的转场须在相邻两镜的可用区间内")
    if kind == "dip":
        return {"kind": "dip", "frames": before}

    center = _pair(row.get("center", [.5, .5]), 0, "接镜中心")
    direction = _pair(row.get("direction", [1, 0]), -1, "接镜方向")
    if not any(direction):
        raise ValueError("接镜方向不能为零向量")
    result = {"kind": kind, "start_frame": cut - before, "pivot_frame": cut, "end_frame": cut + after,
              "match": required_text(row.get("match"), "两镜共有的画面元素"),
              "center": center, "direction": direction}
    event_id = row.get("event") or (previous.get("end_snap") or {}).get("event") or previous["end_event"]
    if event_id:
        anchor = _music_anchor(event_id, track, sound, fps)
        if anchor["frame"] != cut:
            raise ValueError(f"{shot['id']} 的转场事件与切点帧不同，请对齐前镜 end_event")
        result["anchor"] = anchor
    if "tint" in row:
        tint = required_text(row["tint"], "接镜边光色值")
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", tint):
            raise ValueError("接镜边光须为 #RRGGBB")
        result["tint"] = tint.lower()
    if reflection := row.get("reflection"):
        path = asset_ref(root, reflection.get("source"))
        opacity = seconds(reflection.get("opacity", .6))
        if not 0 < opacity <= .8:
            raise ValueError("反射层不透明度须大于 0 且不超过 0.8")
        result["reflection"] = {"source": path, "sha256": file_digest(root / path), "opacity": opacity,
                                "source_in_frame": round(seconds(reflection.get("source_in_s", 0)) * fps)}
    return result


def _check_transition_windows(shots):
    last = 0
    previous_kind = None
    for shot in shots:
        transition = shot.get("transition_in")
        if not transition:
            continue
        kind = transition["kind"]
        start, end = ((shot["start_frame"] - transition["frames"], shot["start_frame"] + transition["frames"])
                      if kind == "dip" else (transition["start_frame"], transition["end_frame"]))
        if start < last and (kind != "dip" or previous_kind != "dip"):
            raise ValueError(f"{shot['id']} 的匹配接镜时间窗与前一转场重叠")
        if end > last:
            last, previous_kind = end, kind


def _impacts(rows, track, sound, fps, total):
    from .vf2_picture_fx import IMPACT_KINDS

    impacts = {}
    for row in rows:
        event_id = required_text(row.get("event"), "重音事件 ID")
        anchor = _music_anchor(event_id, track, sound, fps)
        frame = anchor["frame"]
        kind = row.get("kind", "rebound")
        strength = seconds(row.get("strength", .6))
        if (not 0 <= frame < total or frame in impacts or kind not in IMPACT_KINDS
                or anchor["kind"] not in ("kick", "snare", "onset", "beat", "downbeat", "vocal", "lyric_word")
                or not 0 < strength <= 1):
            raise ValueError(f"重音 {event_id} 须在成片内使用唯一帧、支持的音乐事件和 0–1 内的强度")
        impacts[frame] = {"kind": kind, "frame": frame, "anchor": anchor, "strength": strength,
                          "end_frame": min(total, frame + max(1, round(fps / 3)))}
    return [impacts[frame] for frame in sorted(impacts)]


def _shot_inputs(plan):
    return [{key: value for key, value in shot.items() if key != "transition_in"}
            for shot in plan.get("shots", [])]


def _captions(rows, choice, track, sound, fps, total, *, karaoke=False):
    output = []
    for row in rows:
        start = _position(row, "start", track, sound, fps)
        end = _position(row, "end", track, sound, fps)
        text = required_text(row.get("text"), "字幕文本")
        if not 0 <= start < end <= total:
            raise ValueError("字幕区间必须位于成片时间轴内")
        output.append({"start_frame": start, "end_frame": end, "text": text,
                       "source": "director", "start_event": row.get("start_event"),
                       "end_event": row.get("end_event")})
    if choice not in (None, "provided", "candidates"):
        raise ValueError("lyrics_captions 支持 provided 或 candidates")
    if choice and not sound:
        raise ValueError("生成歌词字幕需要指定成片音轨")
    for row in track.get("lyrics", {}).get("lines", []) if choice else []:
        if row.get("timing") not in (("provided", "candidate") if choice == "candidates" else ("provided",)):
            continue
        start = max(0, sound["offset_frame"], _track_frame(row["start_s"], sound, fps))
        end = min(total, _track_frame(sound["end_s"], sound, fps), _track_frame(row["end_s"], sound, fps))
        if start < end:
            caption = {"start_frame": start, "end_frame": end, "text": row["text"],
                       "source": f"lyrics_{row['timing']}"}
            if karaoke and row.get("words"):
                words = []
                for word in row["words"]:
                    first = max(start, _track_frame(word["start_s"], sound, fps))
                    last = min(end, _track_frame(word["end_s"], sound, fps))
                    if first < last:
                        words.append({"text": word["text"], "start_frame": first, "end_frame": last,
                                      "status": row.get("word_timing", row["timing"]),
                                      **({"text_start": word["text_start"]} if "text_start" in word else {})})
                caption["words"] = words
            output.append(caption)
    output.sort(key=lambda row: (row["start_frame"], row["end_frame"]))
    if any(a["end_frame"] > b["start_frame"] for a, b in zip(output, output[1:])):
        raise ValueError("字幕时间存在重叠，请先确定同一时刻的字幕文案")
    return output


def compile_plan(pid, spec):
    root = ws.project_dir(pid)
    with ws.project_operation_lock(pid, "vf2"):
        analysis = current_analysis(pid, root)
        script = project_file(root, "script.md")
        manifest = ws.read_manifest(pid)
        if (ws.execution_state_from_manifest(manifest)["mode"] == "human_gated"
                and not ws.execution_gate_approved(pid, "script_approval")):
            raise ValueError("正式剧本还在等待现有的 script_approval 确认")
        width, height, fps = spec.get("width", 1280), spec.get("height", 720), spec.get("fps", 30)
        if type(fps) is not int or not 1 <= fps <= 120:
            raise ValueError("fps 需要是 1–120 的整数")
        if any(type(n) is not int or n < 64 or n % 2 for n in (width, height)):
            raise ValueError("画幅宽高须为至少 64 的偶数")
        sound, track = _soundtrack(root, spec, analysis, fps)
        shots, cursor = [], 0
        for row in spec.get("shots", []):
            shot = _shot(root, row, cursor, track, sound, fps)
            if transition := row.get("transition_in"):
                shot["transition_in"] = _transition(root, transition, shots[-1] if shots else None,
                                                    shot, track, sound, fps)
            shots.append(shot)
            cursor = shot["end_frame"]
        if not shots or len({row["id"] for row in shots}) != len(shots):
            raise ValueError("需要镜头列表，每个镜头须有唯一 ID")
        if sound and sound["offset_frame"] >= cursor:
            raise ValueError("音轨起点必须位于成片内")
        _check_transition_windows(shots)
        caption_style = spec.get("caption_style", "boxed")
        if caption_style not in ("boxed", "film", "karaoke"):
            raise ValueError("字幕样式仅支持 boxed、film 或 karaoke")
        plan = {
            "contract": CONTRACT, "script_sha256": file_digest(script),
            "analysis_revision": fingerprint(analysis), "fps": fps, "width": width, "height": height,
            "frames": cursor, "soundtrack": sound, "shots": shots,
            "captions": _captions(spec.get("captions", []), spec.get("lyrics_captions"), track, sound, fps, cursor,
                                  karaoke=caption_style == "karaoke"),
        }
        if caption_style != "boxed":
            plan["caption_style"] = caption_style
        if impacts := spec.get("impacts"):
            plan["impacts"] = _impacts(impacts, track, sound, fps, cursor)
        encoding_crf = spec.get("encoding_crf")
        if encoding_crf is not None:
            if type(encoding_crf) is not int or not 12 <= encoding_crf <= 30:
                raise ValueError("H.264 编码质量须为 12–30 的整数")
            plan["encoding_crf"] = encoding_crf
        catalog = spec.get("renderer_catalog")
        if catalog:
            catalog_ref = asset_ref(root, catalog)
            catalog_path = project_file(root, catalog_ref)
            ready = json.loads(catalog_path.read_text(encoding="utf-8"))["renderers"]
            for shot in shots:
                renderer = shot.get("tool_choice", {}).get("renderer")
                if renderer in ("blender", "canvas", "threejs", "webgl") and ready.get(renderer, {}).get("verified") is not True:
                    raise ValueError(f"{shot['id']} 选择的 {renderer} 尚未通过镜头渲染预检")
            plan["renderer_catalog"] = {"path": catalog_ref, "sha256": file_digest(catalog_path)}
        if spec.get("art_direction"):
            from . import vf2_art_direction
            plan["art_direction"] = vf2_art_direction.bind(root, spec["art_direction"], shots)
        plan["revision"] = fingerprint(plan)
        path = root / PLAN_FILE
        director = read_plan(root) if path.is_file() else {
            "contract": artifact_contracts.DIRECTOR_PLAN,
            "project": manifest.get("brief"),
        }
        previous = director.get("production") or {}
        director["production"] = plan
        if not director.get("segments") or director.get("segments_generated_from") == CONTRACT:
            director["segments"] = [
                {"id": shot["id"], "duration": (shot["end_frame"] - shot["start_frame"]) / fps,
                 "scene": shot["reason"], "route": shot["route"]}
                for shot in shots
            ]
            director["segments_generated_from"] = CONTRACT
        artifact_contracts.validate(path, director)
        from .music_agent import save
        save(path, director)
        for phase, artifact in (("story", script), ("entity", path)):
            ws.update_phase(pid, phase, status="done", artifact=str(artifact))
        ws.update_phase(pid, "asset", status="done", artifact=str(path))
        if previous.get("revision") != plan["revision"]:
            ws.update_phase(pid, "compose", status="pending")
            ws.update_phase(pid, "review", status="pending")
            if (_shot_inputs(previous) != _shot_inputs(plan) or any(previous.get(key) != plan.get(key)
                    for key in ("soundtrack", "fps", "width", "height", "encoding_crf"))):
                ws.update_phase(pid, "animate", status="pending", shots_done=0, shots_total=len(shots))
            delivery_path = root / "delivery_manifest.json"
            if delivery_path.is_file():
                delivery = json.loads(delivery_path.read_text(encoding="utf-8"))
                if delivery.get("vf2_timeline"):
                    archive = root / "composed" / f"vf2-{delivery['vf2_timeline']}.delivery.json"
                    if not archive.is_file():
                        save(archive, delivery)
                    save(delivery_path, {**delivery, "status": "partial",
                                         "remaining": ["导演计划已更新，待重新合成和审查"]})
        return plan


def load_current(pid, root):
    plan = read_plan(root).get("production") or {}
    if plan.get("contract") != CONTRACT:
        raise ValueError("先保存 VF 2.0 导演计划")
    content = {k: v for k, v in plan.items() if k != "revision"}
    if plan.get("revision") != fingerprint(content):
        raise ValueError("导演计划被手动修改，请通过 vf2_plan 重新编译")
    catalog = plan.get("renderer_catalog")
    if catalog and file_digest(project_file(root, catalog["path"])) != catalog["sha256"]:
        raise ValueError("渲染器能力清单已修改，请重新编译导演计划")
    if art := plan.get("art_direction"):
        from . import vf2_art_direction
        if vf2_art_direction.bind(root, art["path"], plan["shots"]) != art:
            raise ValueError("镜头的审美依据已变化，请重新编译导演计划")
    for shot in plan["shots"]:
        reflection = shot.get("transition_in", {}).get("reflection")
        if reflection and file_digest(project_file(root, reflection["source"])) != reflection["sha256"]:
            raise ValueError("接镜反射素材已修改，请重新编译导演计划")
    if (plan["analysis_revision"] != fingerprint(current_analysis(pid, root))
            or plan["script_sha256"] != file_digest(project_file(root, "script.md"))):
        raise ValueError("分析或剧本已变更，请重新编译导演计划")
    return plan
