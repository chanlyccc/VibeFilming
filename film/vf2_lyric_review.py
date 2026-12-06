"""Review missing karaoke words and publish a locked-cut subtitle revision."""
from __future__ import annotations

from copy import deepcopy
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from . import artifact_contracts, code2video, vf2_execution, vf2_plan, workspace as ws
from .beat_sync import _run
from .music_agent import save


def load_timeline(root, timeline_id):
    if not isinstance(timeline_id, str) or not re.fullmatch(r"[a-f0-9]{16}", timeline_id):
        raise ValueError("需要有效的 VF 2.0 成片 ID")
    receipt = vf2_plan.project_file(root, f"composed/vf2-{timeline_id}.timeline.json")
    record = vf2_execution._read(receipt)
    video = vf2_plan.project_file(root, f"composed/vf2-{timeline_id}.mp4")
    if (record.get("contract") != artifact_contracts.TIMELINE or record.get("id") != timeline_id
            or record.get("path") != video.relative_to(root).as_posix()
            or record.get("media_sha256") != vf2_plan.file_digest(video)
            or not record.get("structural_checks_passed")):
        raise ValueError("成片的时间轴或媒体校验已失效")
    return video, receipt, record


def _captions(record):
    layer = record.get("code2video") or {}
    if layer.get("caption_style") != "karaoke" or not layer.get("caption_intervals"):
        raise ValueError("逐词复核需要已合成且使用 karaoke 样式的歌词字幕")
    return layer["caption_intervals"]


def _original_interval(first, last, plan):
    sound = plan.get("soundtrack")
    if not sound:
        return {}
    fps = plan["fps"]
    return {key: round(sound["start_s"] + (frame - sound["offset_frame"]) / fps, 6)
            for key, frame in (("source_in_s", first), ("source_out_s", last))}


def _words(caption):
    return code2video._caption_word_positions(caption)


def _missing(caption):
    # Use character offsets for repeated Latin words and for lines without word spaces.
    text = caption["text"]
    covered = [(start, end) for _, start, end in _words(caption)]
    for match in re.finditer(r"[\u3400-\u9fff]|[^\W_\u3400-\u9fff]+(?:['’\-][^\W_\u3400-\u9fff]+)*",
                             text, flags=re.UNICODE):
        start, end = match.span()
        if not any(start < right and end > left for left, right in covered):
            yield {"text_start": start, "text": match.group()}


def prepare(record, plan):
    lines = []
    for index, caption in enumerate(_captions(record), 1):
        words = _words(caption)
        missing = list(_missing(caption))
        lines.append({"line": index, "text": caption["text"], "start_frame": caption["start_frame"],
                      "end_frame": caption["end_frame"],
                      **_original_interval(caption["start_frame"], caption["end_frame"], plan),
                      "highlighted": [{**word, "text_start": first} for word, first, _ in words],
                      "missing": missing})
    return {"base_id": record["id"], "fps": record["fps"], "soundtrack": plan["soundtrack"],
            "highlighted": sum(len(row["highlighted"]) for row in lines),
            "unhighlighted_suggestions": sum(len(row["missing"]) for row in lines), "lines": lines}


def _line_number(row, captions):
    number = row.get("line")
    if type(number) is not int or not 1 <= number <= len(captions):
        raise ValueError("字幕行号从 1 开始并须对应母片字幕")
    return number


def _bounds(row, plan):
    sound, fps = plan["soundtrack"], plan["fps"]
    if "source_in_s" in row or "source_out_s" in row:
        if "start_frame" in row or "end_frame" in row or not sound:
            raise ValueError("每段时间只使用原曲秒数或成片帧")
        start, end = (vf2_plan.seconds(row.get(key)) for key in ("source_in_s", "source_out_s"))
        first, last = [vf2_plan._track_frame(t, sound, fps) for t in (start, end)]
    else:
        first, last = row.get("start_frame"), row.get("end_frame")
    if type(first) is not int or type(last) is not int or not 0 <= first < last <= plan["frames"]:
        raise ValueError("时间范围必须覆盖成片中的至少一帧")
    return first, last


def _patch(record, plan, args):
    captions = deepcopy(_captions(record))
    bounds, adjustments, decisions = [], [], []
    seen = set()
    for row in args.get("line_updates", []):
        line = _line_number(row, captions)
        if line in seen:
            raise ValueError("字幕行出入点重复")
        seen.add(line)
        evidence = vf2_plan.required_text(row.get("evidence"), "字幕出入点调整依据")
        start, end = _bounds(row, plan)
        caption = captions[line - 1]
        bounds.append({"line": line, "old_frames": [caption["start_frame"], caption["end_frame"]],
                       "new_frames": [start, end], "evidence": evidence})
        caption.update(start_frame=start, end_frame=end)

    seen.clear()
    for row in args.get("decisions", []):
        line = _line_number(row, captions)
        caption = captions[line - 1]
        text = vf2_plan.required_text(row.get("text"), "母片里的词")
        position, decision = row.get("text_start"), row.get("decision")
        if (decision not in ("plain", "add", "retime") or type(position) is not int or position < 0
                or caption["text"][position:position + len(text)] != text
                or (line, position) in seen):
            raise ValueError(f"第 {line} 行的词字位或复核决定无效或重复")
        seen.add((line, position))
        evidence = vf2_plan.required_text(row.get("evidence"), "这一个词的声音证据")
        matches = [(word, first, end) for word, first, end in _words(caption)
                   if position < end and position + len(text) > first]
        item = {"line": line, "text_start": position, "text": text, "decision": decision, "evidence": evidence}
        if decision != "plain":
            start, end = _bounds(row, plan)
            item.update(start_frame=start, end_frame=end, **_original_interval(start, end, plan))
        if decision == "retime":
            if len(matches) != 1 or matches[0][1:] != (position, position + len(text)):
                raise ValueError("retime 必须精确对应已有逐词高亮")
            word = matches[0][0]
            item["old_frames"] = [word["start_frame"], word["end_frame"]]
            word.update(start_frame=start, end_frame=end)
            adjustments.append(item)
        elif matches:
            raise ValueError(f"第 {line} 行第 {position} 字处已有高亮")
        elif decision == "add":
            # A stable highlight needs two video frames, except for already accepted base timings.
            if end - start < 2:
                raise ValueError(f"新增的 {text} 需要至少两帧可辨的区间")
            if not plan["soundtrack"]:
                raise ValueError("新增歌词逐词高亮需要成片原曲")
            sound = plan["soundtrack"]
            if not sound["offset_frame"] <= start < end <= vf2_plan._track_frame(sound["end_s"], sound, plan["fps"]):
                raise ValueError("新增逐词高亮须处于原曲采用区间")
            words = _words(caption)
            for word, first, _ in words:
                word["text_start"] = first
            words = caption.setdefault("words", [])
            words.append({"text": text, "text_start": position, "start_frame": start, "end_frame": end,
                          "status": "cross_checked"})
            words.sort(key=lambda word: word["text_start"])
        decisions.append(item)

    additions = [row for row in decisions if row["decision"] == "add"]
    if not decisions:
        raise ValueError("请提交至少一个逐词复核决定")
    if not additions and (bounds or adjustments):
        raise ValueError("没有确认的新高亮时，仅保存 plain 复核决定")
    for caption in captions:
        words = caption.get("words", [])
        spans = _words(caption)
        if len(spans) != len(words) or any(caption["text"][start:end] != row["text"]
                                           for row, start, end in spans):
            raise ValueError("字幕字位无法唯一映射至现有高亮")
        if any(not caption["start_frame"] <= word["start_frame"] < word["end_frame"] <= caption["end_frame"]
               for word in words) or any(a["end_frame"] > b["start_frame"] for a, b in zip(words, words[1:])):
            raise ValueError("逐词高亮须依字幕顺序落在行内且互不重叠")
    if any(a["end_frame"] > b["start_frame"] for a, b in zip(captions, captions[1:])):
        raise ValueError("字幕行出入点重叠")
    return captions, {"decisions": sorted(decisions, key=lambda row: (row["line"], row["text_start"])),
                      "line_updates": sorted(bounds, key=lambda row: row["line"]),
                      "retimed": len(adjustments), "added": len(additions),
                      "previous_highlights": sum(len(row.get("words", [])) for row in _captions(record)),
                      "total_highlights": sum(len(row.get("words", [])) for row in captions),
                      "unhighlighted_suggestions": sum(len(list(_missing(row))) for row in captions)}


def _evidence_files_valid(root, record):
    review = record["lyric_review"]
    try:
        paths = [vf2_plan.project_file(root, path) for path in review["files"].values()]
    except ValueError:
        return False
    return all(review["artifact_sha256"].get(path.name) == vf2_plan.file_digest(path) for path in paths)


def _merge_ranges(ranges):
    out = []
    for first, last in sorted(ranges):
        if out and first <= out[-1][1]:
            out[-1][1] = max(last, out[-1][1])
        else:
            out.append([first, last])
    return out


def _comparison_ranges(plan, evidence, requested):
    additions = [row for row in evidence["decisions"] if row["decision"] == "add"]
    if requested:
        return _merge_ranges(_bounds(row, plan) for row in requested)
    padding = round(1.2 * plan["fps"])
    return _merge_ranges((max(0, row["start_frame"] - padding),
                          min(plan["frames"], row["end_frame"] + padding)) for row in additions)


def _audio_hash(path, *, packets):
    codec = ["-c:a", "copy"] if packets else ["-c:a", "pcm_s16le"]
    return _run(["-i", path, "-map", "0:a:0", *codec, "-f", "hash", "-hash", "sha256", "-"]).decode().strip()


def _compare_audio(before, after, expected):
    if any(vf2_execution.sdk.probe_media(str(path))["has_audio"] != expected for path in (before, after)):
        raise RuntimeError("新版的音轨状态与基准不一致")
    if not expected:
        return {"has_audio": False}
    old_packets, old_pcm = (_audio_hash(before, packets=value) for value in (True, False))
    if (old_packets != _audio_hash(after, packets=True) or old_pcm != _audio_hash(after, packets=False)):
        raise RuntimeError("新版的压缩音频或解码采样与基准不一致")
    return {"has_audio": True, "packets_equal": True, "pcm_equal": True, "packets": old_packets, "pcm": old_pcm}


def _verify_picture(before, after, plan, evidence):
    import numpy as np

    fps, frames = plan["fps"], plan["frames"]
    points = {0, frames - 1}
    for shot in plan["shots"]:
        first, last = shot["start_frame"], shot["end_frame"]
        points.update((first, last - 1, (first + last) // 2))
    points.update((row["start_frame"] + row["end_frame"] - 1) // 2
                  for row in evidence["decisions"] if row["decision"] == "add")
    # Compare the region above the subtitle band in the decoded picture at edit and cue anchors.
    def samples(path, selected, region, size):
        condition = "+".join(f"eq(n\\,{frame})" for frame in selected)
        out = _run(["-i", path, "-an", "-vf", f"select={condition},{region}",
                    "-fps_mode", "passthrough", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"])
        return np.frombuffer(out, np.uint8).reshape((len(selected), *size, 3))

    maximum = 0.
    ordered = sorted(points)
    for first in range(0, len(ordered), 96):
        batch = ordered[first:first + 96]
        region = "crop=iw:trunc(ih*0.66/2)*2:0:0,scale=192:96"
        a, b = (samples(path, batch, region, (96, 192)) for path in (before, after))
        maximum = max(maximum, float(np.abs(a.astype(np.int16) - b).mean(axis=(1, 2, 3)).max()))
    if maximum > 2.0:
        raise RuntimeError(f"字幕区域以外的采样画面有可见差异（RGB 平均差 {maximum:.3f}）")
    return {"sample_frames": len(points), "worst_mean_rgb_delta": round(maximum, 4), "fps": fps}


def _publish_revised(handler, pid, root, plan, base_path, base, args):
    execution = vf2_execution
    captions, evidence = _patch(base, plan, args)
    candidate_path = args.get("evidence_path")
    if candidate_path:
        path = vf2_plan.project_file(root, candidate_path)
        candidates = execution._read(path)
        if (candidates.get("contract") != "vibefilming.lyric-candidates/v1"
                or candidates.get("base_id") != base["id"]):
            raise ValueError("候选识别证据必须由同一母片的 scan 生成")
        evidence["candidate_artifact"] = path.relative_to(root).as_posix()
        evidence["candidate_sha256"] = vf2_plan.file_digest(path)

    current = execution._read(root / "delivery_manifest.json")
    if not evidence["added"]:
        if current.get("vf2_timeline") != base["id"]:
            raise ValueError("当前交付已更新，请先对当前成片重新 prepare")
        identity = vf2_plan.fingerprint(["lyric-review-v1", base["id"], evidence])[:16]
        report = root / "production" / "lyric_review" / f"{identity}.review.json"
        relative = report.relative_to(root).as_posix()
        result = {"contract": "vibefilming.lyric-review/v1", "status": "no_change",
                  "base_id": base["id"], "timeline_id": base["id"], "report": relative, **evidence}
        save(report, result)
        current["files"]["plain_review"] = relative
        save(root / "delivery_manifest.json", current)
        return result

    ranges = _comparison_ranges(plan, evidence, args.get("preview_ranges"))
    new_plan = {**plan, "captions": captions}
    jobs = execution._job_inputs(handler, root, plan)
    current_cut = vf2_plan.fingerprint([plan["revision"], [job["sha256"] for job in jobs]])[:16]
    locked_frames = (base["frames"], base["fps"], base["soundtrack"], base["cut_frames"])
    expected = (plan["frames"], plan["fps"], plan["soundtrack"],
                [shot["start_frame"] for shot in plan["shots"][1:]])
    if (base.get("lyric_review", {}).get("base_compose", base["id"]) != current_cut
            or locked_frames != expected
            or [row["sha256"] for row in base["shots"]] != [job["sha256"] for job in jobs]):
        raise ValueError("母片、原曲或镜头回执已变化，请重新合成后复核")
    identity = vf2_plan.fingerprint(["lyric-review-v1", base["id"], captions, evidence, ranges])[:16]
    if current.get("vf2_timeline") not in (base["id"], identity):
        raise ValueError("当前交付已更新，请先对当前成片重新 prepare")
    output = root / "composed" / f"vf2-{identity}.mp4"
    receipt = output.with_suffix(".timeline.json")
    report = output.with_suffix(".lyrics.json")
    comparison = output.with_suffix(".comparison.mp4")
    if all(path.is_file() for path in (output, receipt, report, comparison)):
        try:
            _, _, saved = load_timeline(root, identity)
        except (OSError, ValueError):
            saved = None
        if saved and _evidence_files_valid(root, saved):
            return execution._publish_compose(pid, root, output, receipt, saved)

    with TemporaryDirectory(dir=output.parent, prefix=".vf2-lyrics-") as temp:
        from . import vf2_comparison

        work = Path(temp)
        picture, _, cuts, effects = execution._assemble_picture(root, plan, jobs, work, include_audio=False)
        burned, final = work / "burned.mp4", work / "final.mp4"
        layer = code2video.render_layer(picture, new_plan, burned, verify_highlights=True)
        if (layer["caption_intervals"] != captions or cuts != base["cut_frames"]
                or effects != base.get("picture_fx")):
            raise RuntimeError("字幕渲染回执、接镜或切点与锁定计划不符")
        rendered = {tuple(slot) for slot in layer["rendered_highlights"]}
        missing = [row["text"] for row in evidence["decisions"]
                   if row["decision"] == "add" and (row["line"], row["text_start"]) not in rendered]
        if missing:
            raise ValueError("以下新高亮在当前字号及画幅中无法绘制：" + "、".join(missing))
        _run(["-i", burned, "-i", base_path, "-map", "0:v:0", "-map", "1:a:0?", "-c", "copy",
              "-movflags", "+faststart", final])
        if execution._count_frames(final) != plan["frames"]:
            raise RuntimeError("字幕修订改变了成片帧数")
        audio = _compare_audio(base_path, final, base["has_audio"])
        picture_proof = _verify_picture(base_path, final, plan, evidence)
        preview = work / "comparison.mp4"
        vf2_comparison.render(base_path, final, ranges, plan["fps"], preview, work, audio=base["has_audio"])
        files = {"lyric_evidence": report.relative_to(root).as_posix(),
                 "comparison": comparison.relative_to(root).as_posix()}
        if candidate_path:
            files["lyric_candidates"] = evidence["candidate_artifact"]
        save(work / report.name,
             {"contract": "vibefilming.lyric-review/v1", "base_id": base["id"], "timeline_id": identity,
              "fps": plan["fps"], "frames": plan["frames"], "cut_frames": cuts,
              "audio": audio, "picture": picture_proof, "comparison_frames": ranges,
              "rendered_highlights": layer["rendered_highlights"],
              **evidence, "caption_intervals": captions})
        hashes = {report.name: vf2_plan.file_digest(work / report.name),
                  comparison.name: vf2_plan.file_digest(preview)}
        if candidate_path:
            hashes[Path(candidate_path).name] = evidence["candidate_sha256"]
        record = {**base, "id": identity, "path": output.relative_to(root).as_posix(),
                  "media_sha256": vf2_plan.file_digest(final), "code2video": layer,
                  "lyric_review": {"base_id": base["id"], "base_compose": current_cut,
                                   "files": files, "artifact_sha256": hashes,
                                   "added": evidence["added"], "total": evidence["total_highlights"],
                                   "unhighlighted_suggestions": evidence["unhighlighted_suggestions"]}}
        final.replace(output)
        preview.replace(comparison)
        (work / report.name).replace(report)
        save(receipt, record)
    return execution._publish_compose(pid, root, output, receipt, record)


def run(handler, pid, args):
    root = ws.project_dir(pid)
    action = args["action"]
    with ws.project_operation_lock(pid, "vf2"):
        if action == "stems":
            from . import vf2_lyric_audio
            return vf2_lyric_audio.separate(root, args)
        plan = vf2_plan.load_current(pid, root)
        current = vf2_execution._read(root / "delivery_manifest.json")
        base_path, _, record = load_timeline(root, args.get("base_id") or current.get("vf2_timeline"))
        if record["revision"] != plan["revision"]:
            raise ValueError("母片不属于当前导演计划，请先合成当前版本")
        if action == "prepare":
            return prepare(record, plan)
        if action == "scan":
            from . import vf2_lyric_audio
            if "vocals" not in args and plan["soundtrack"]:
                analysis = vf2_plan.current_analysis(pid, root)
                track = next(row for row in analysis["audio"]["tracks"]
                             if row["source_sha256"] == plan["soundtrack"]["sha256"])
                if vocals := track.get("options", {}).get("stems", {}).get("vocals"):
                    args = {**args, "vocals": vocals}
            return vf2_lyric_audio.scan(root, plan, prepare(record, plan), args)
        if action == "apply":
            if not args.get("base_id"):
                raise ValueError("应用逐词决定需要明确指定 prepare 返回的 base_id")
            return _publish_revised(handler, pid, root, plan, base_path, record, args)
    raise ValueError("逐词复核支持 stems、prepare、scan 或 apply")
