"""Read-only VF 2.0 Studio projection and portable exports."""
from __future__ import annotations

from array import array
from functools import lru_cache
from html import escape
import json
from math import ceil
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import quote
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

from . import input_analysis, vf2_plan, workspace as ws
from .film_sdk import FFMPEG

REPO = Path(__file__).resolve().parents[1]
STAGES = (
    ("input", "素材与音频"),
    ("story", "剧本"),
    ("director", "Director Plan"),
    ("assets", "参考与分镜"),
    ("shots", "逐镜制作"),
    ("compose", "剪辑与字幕"),
    ("review", "验收与交付"),
)
RENDERERS = {
    "reuse": "素材复用", "seedance": "Seedance", "blender": "Blender",
    "threejs": "Three.js", "webgl": "WebGL", "canvas": "Canvas", "code2video": "Code2Video",
}
MEDIA = {".mp4", ".mov", ".webm", ".m4v", ".wav", ".mp3", ".m4a", ".ogg", ".flac",
         ".png", ".jpg", ".jpeg", ".webp", ".json", ".md", ".srt"}
SKILL_FILES = (
    "skills/skill_music_direction/SKILL.md",
    "skills/skill_music_direction/references/narrative-mv.md",
    "skills/skill_music_direction/references/lyric-review.md",
    "skills/skill_music_direction/references/existing-music-project.md",
    "skills/skill_director/SKILL.md",
    "skills/skill_director/references/handbook.md",
)
_SAMPLE = "flammable-spark-vf2"


def _read(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def visible_file(root, relative, suffixes=MEDIA):
    if not isinstance(relative, str) or not relative:
        return None
    path = (root / relative).resolve()
    if path.is_relative_to(root) and path.suffix.lower() in suffixes and path.is_file():
        return path.relative_to(root).as_posix()
    return None


def _phase(manifest, key):
    return (manifest.get("phases", {}).get(key) or {}).get("status", "pending")


def _sample():
    try:
        root = ws.project_dir(_SAMPLE)
        manifest = _read(root / "delivery_manifest.json")
    except (ValueError, OSError):
        return None
    if manifest.get("status") == "passed":
        return {"id": _SAMPLE, "title": "I AM FLAMMABLE · 火种",
                "poster": visible_file(root, "storyboards/06-rail.jpg")}
    return None


def _track(root, row):
    lyric = row.get("lyrics") or {}
    path = row.get("source", {}).get("path", "")
    return {
        "title": Path(path).name,
        "path": visible_file(root, path),
        "role": row.get("role"),
        "kind": row.get("kind"),
        "range": row.get("selected_range_s"),
        "duration": row.get("duration_s"),
        "bpm": row.get("estimated_bpm"),
        "events": len(row.get("events", [])),
        "sections": row.get("sections", [])[:12],
        "lyrics": {"status": lyric.get("status"), "count": len(lyric.get("lines", []))},
    }


def _shot_row(root, shot, details, timeline_assets, revision, fps, rendered_transitions):
    uid = shot["id"]
    choice = shot.get("tool_choice") or {}
    route = shot["route"]
    renderer = choice.get("renderer") or {"video": "seedance", "reuse": "reuse"}.get(route, "code2video")
    if renderer == "code2video" and shot.get("code", {}).get("kind") == "canvas":
        renderer = "canvas"
    job_file = visible_file(root, f"shots/vf2/{uid}/job.json")
    job = _read(root / job_file) if job_file else {}
    adopted = timeline_assets.get(uid, {})
    current_job = job.get("route") == route and job.get("plan_revision") == revision and revision
    media = visible_file(root, adopted.get("actual_asset") or (
        job.get("path") if current_job and job.get("status") == "ready" else None))
    local_in = shot.get("source_in_frame", 0)
    board = details.get("storyboard") or shot.get("storyboard") or (shot.get("video") or {}).get("storyboard_path")
    return {
        "id": uid,
        "title": details.get("title") or shot.get("title") or shot.get("code", {}).get("title") or uid,
        "start": shot["start_frame"],
        "end": shot["end_frame"],
        "event": shot.get("end_event"),
        "end_snap": shot.get("end_snap"),
        "action": shot.get("action"),
        "transition": rendered_transitions.get(uid, shot.get("transition_in")),
        "music_actions": (shot.get("music") or {}).get("actions", []),
        "route": route,
        "renderer": renderer,
        "tool": RENDERERS.get(renderer, renderer),
        "source_title": details.get("artist_tool") if route == "reuse" else None,
        "source_range": [details.get("source_in_s"), details.get("source_out_s")],
        "preview_range": [local_in / fps, (local_in + shot["end_frame"] - shot["start_frame"]) / fps],
        "reason": choice.get("selection_reason") or shot.get("reason"),
        "build": choice.get("build"),
        "lyrics": details.get("lyrics_in_span") or [],
        "status": "done" if media else job.get("status", "pending") if current_job else "pending",
        "media": media,
        "board": visible_file(root, board, {".png", ".jpg", ".jpeg", ".webp"}),
        "receipt": job_file,
    }


def snapshot(project_id, *, sample=True):
    """Read project artifacts without making plans, changing state, or invoking a model."""
    sample_info = _sample() if sample else None
    if not project_id:
        return {"project": None, "sample": sample_info}
    try:
        root = ws.project_dir(project_id)
        manifest = ws.read_manifest(project_id)
    except (OSError, ValueError):
        return {"project": None, "sample": sample_info}
    analysis = input_analysis._read(root)
    inputs = input_analysis._snapshot(root, manifest)
    counts = {
        "audio": sum(item["media_kind"] == "audio" for item in inputs["assets"]),
        "visual": sum(item["media_kind"] != "audio" for item in inputs["assets"]),
    }
    audio = analysis.get("audio") or {}
    visual = analysis.get("visual") or {}
    current_inputs = bool(analysis and analysis.get("project_id") == project_id
                          and analysis.get("inputs") == inputs)
    input_status = analysis.get("status", "pending") if current_inputs else "stale" if analysis else "pending"
    tracks = [_track(root, row) for row in audio.get("tracks", [])]
    director = _read(root / vf2_plan.PLAN_FILE)
    plan = director.get("production") or {}
    if plan.get("contract") != vf2_plan.CONTRACT:
        plan = {}
    revision = plan.get("revision")
    valid = False
    plan_error = None
    if plan:
        try:
            vf2_plan.load_current(project_id, root)
            valid = True
        except (OSError, ValueError, KeyError, TypeError) as exc:
            plan_error = str(exc)
    locked = _read(root / "production/plan-lock.json")
    details = ({row["id"]: row for row in locked.get("decisions", [])}
               if revision and locked.get("revision") == revision else {})
    delivery = _read(root / "delivery_manifest.json")
    files = delivery.get("files") or {}
    video = visible_file(root, files.get("video"), {".mp4", ".webm", ".mov"})
    timeline_path = visible_file(root, files.get("timeline"), {".json"})
    timeline = _read(root / timeline_path) if timeline_path else {}
    is_current = bool(video and timeline and valid and revision == delivery.get("revision") == timeline.get("revision"))
    adopted = {row["id"]: row for row in timeline.get("shots", [])} if is_current else {}
    rendered_transitions = {row["to_shot"]: row for row in (timeline.get("picture_fx") or {}).get("transitions", [])}
    fps = plan.get("fps") or timeline.get("fps") or 24
    shots = [_shot_row(root, shot, details.get(shot["id"], {}), adopted, revision if valid else None, fps,
                       rendered_transitions if is_current else {})
             for shot in plan.get("shots", [])]
    delivery_status = ("passed" if is_current and delivery.get("status") == "passed"
                       else "partial" if is_current else "stale" if video else "pending")
    review = visible_file(root, files.get("review"), {".json"})
    review_record = _read(root / review) if review else {}
    catalog_file = visible_file(root, (plan.get("renderer_catalog") or {}).get("path"), {".json"})
    catalog = _read(root / catalog_file) if catalog_file else {}
    comparison = visible_file(root, files.get("comparison"), {".mp4"}) if is_current else None
    artifacts = {
        label: file for label, path in (
            ("分析 JSON", input_analysis.FILENAME),
            ("剧本", "script.md"),
            ("导演计划", vf2_plan.PLAN_FILE),
            ("选段记录", "production/edit-selection.json"),
            ("渲染器清单", catalog_file),
            ("成片时间轴", timeline_path),
            ("验收记录", review),
            ("交付清单", "delivery_manifest.json"),
            ("素材署名", "production/attribution.json"),
            ("歌词复核记录", files.get("lyric_evidence") if is_current else None),
            ("未采用歌词复核", files.get("plain_review") if is_current else None),
            ("歌词识别候选", files.get("lyric_candidates") if is_current else None),
            ("动作对点记录", files.get("action_evidence") if is_current else None),
            ("动作逐帧对照图", files.get("action_preview") if is_current else None),
            ("前后对比", comparison),
            ("对比选段记录", files.get("comparison_evidence") if is_current else None),
            ("接镜逐帧验收", files.get("seam_evidence") if is_current else None),
        ) if (file := visible_file(root, path))
    }
    layer = timeline.get("code2video") or {}
    captions = list(layer.get("caption_intervals", plan.get("captions", []))
                    if is_current else plan.get("captions", []))
    soundtrack = plan.get("soundtrack") or {}
    stage_states = {
        "input": "done" if input_status == "ready" else input_status,
        "story": _phase(manifest, "story"),
        "director": ("done" if valid else "stale" if plan else _phase(manifest, "entity")),
        "assets": _phase(manifest, "asset"),
        "shots": "stale" if plan and not valid else _phase(manifest, "animate"),
        "compose": "done" if is_current else "stale" if video else _phase(manifest, "compose"),
        "review": "done" if delivery_status == "passed" else _phase(manifest, "review") if is_current else delivery_status,
    }
    if not analysis and _phase(manifest, "breakdown") == "done":
        stage_states["input"] = "done"
    film = {
        "status": delivery_status, "media": video, "is_current": is_current,
        "timeline": timeline_path, "review": review,
        "frames": timeline.get("frames"),
        "fps": timeline.get("fps"),
        "findings": review_record.get("findings") if is_current else None,
        "remaining": delivery.get("remaining", []) if is_current else [],
        "audio": timeline.get("has_audio"),
        "comparison": comparison,
        "lyric_review": ({key: row[key] for key in ("added", "total", "unhighlighted_suggestions")}
                         if is_current and (row := timeline.get("lyric_review")) else None),
    }
    return {
        "project": project_id, "title": manifest.get("brief") or project_id, "sample": sample_info,
        "stages": [{"id": key, "label": label, "status": stage_states[key]} for key, label in STAGES],
        "input": {"status": input_status, "counts": counts, "audio": audio.get("status", "pending"),
                  "visual": visual.get("status", "pending"), "tracks": tracks,
                  "errors": [row.get("message") for branch in (audio, visual) for row in branch.get("errors", [])]},
        "plan": {"revision": revision, "valid": valid, "error": plan_error, "fps": fps,
                 "frames": plan.get("frames", 0), "width": plan.get("width"), "height": plan.get("height"),
                 "soundtrack": soundtrack, "shots": shots, "captions": captions,
                 "impacts": plan.get("impacts", []),
                 "renderers": [{"label": RENDERERS[renderer], "verified": bool(entry.get("verified")),
                                "available": bool(entry.get("runtime_present")), "error": bool(entry.get("probe_error"))}
                               for renderer, entry in catalog.get("renderers", {}).items()
                               if renderer in RENDERERS and isinstance(entry, dict)],
                 "ready": sum(bool(row["media"]) for row in shots)},
        "film": film, "artifacts": artifacts,
    }


def project_assets(state):
    files = set(state["artifacts"].values())
    files.update(track["path"] for track in state["input"]["tracks"] if track.get("path"))
    files.update(row[key] for row in state["plan"]["shots"] for key in ("media", "board", "receipt") if row.get(key))
    if state["film"].get("media"):
        files.add(state["film"]["media"])
    return files


def asset_url(project, path):
    return f"/api/workbench/{quote(project, safe='')}/{quote(path, safe='/')}"


@lru_cache(maxsize=24)
def _audio_peaks(path, _file_version, start, duration):
    # Decode only a low-rate mono proxy. Read the same approved mix the viewer plays.
    result = subprocess.run(
        [FFMPEG, "-nostdin", "-v", "error", "-ss", str(start), "-i", str(path),
         "-t", str(duration), "-map", "0:a:0", "-ac", "1", "-ar", "4000",
         "-c:a", "pcm_s16le", "-f", "s16le", "pipe:1"],
        capture_output=True, timeout=25, check=True,
    )
    samples = array("h")
    samples.frombytes(result.stdout)
    if sys.byteorder != "little":
        samples.byteswap()
    stride = max(1, ceil(duration * 4000 / 1152))
    return [round(max(map(abs, samples[index:index + stride])) / 32768, 3)
            for index in range(0, len(samples), stride)]


def waveform(project, state):
    film, plan = state["film"], state["plan"]
    root = ws.project_dir(project)
    fps = plan["fps"]
    sound = plan["soundtrack"]
    start_frame = start = 0
    if film["is_current"] and film["audio"]:
        relative, duration = film["media"], film["frames"] / fps
    elif sound.get("path"):
        relative = sound["path"]
        start, start_frame = sound["start_s"], sound["offset_frame"]
        duration = min(sound["end_s"] - start, (plan["frames"] - start_frame) / fps)
    else:
        return None
    relative = visible_file(root, relative)
    if not relative or not 0 < duration <= 3600:
        return None
    path = root / relative
    try:
        stat = path.stat()
        peaks = _audio_peaks(path, (stat.st_mtime_ns, stat.st_size), start, duration)
    except (OSError, subprocess.SubprocessError):
        return None
    return {"start_frame": start_frame, "end_frame": start_frame + round(duration * fps), "peaks": peaks}


def _srt_time(frame, fps):
    milliseconds = round(frame / fps * 1000)
    seconds, ms = divmod(milliseconds, 1000)
    minutes, sec = divmod(seconds, 60)
    hours, minute = divmod(minutes, 60)
    return f"{hours:02}:{minute:02}:{sec:02},{ms:03}"


def subtitles(state):
    if not state["film"]["is_current"]:
        return None
    fps = state["plan"]["fps"]
    captions = state["plan"]["captions"]
    if not captions:
        return None
    return "\n\n".join(
        f"{index}\n{_srt_time(row['start_frame'], fps)} --> "
        f"{_srt_time(row['end_frame'], fps)}\n{row['text']}"
        for index, row in enumerate(captions, 1)
    ) + "\n"


def _bundle_html(state, captions):
    title = escape(state["title"])
    media = quote(state["film"]["media"], safe="/")
    fps = state["plan"]["fps"]
    links = []
    for label, path in state["artifacts"].items():
        links.append(f'<li><a href="project/{quote(path, safe="/")}">{escape(label)}</a></li>')
    shots = []
    for row in state["plan"]["shots"]:
        start = row["start"] / fps
        name = escape(row["title"])
        reason = escape(row["reason"] or "")
        tool = escape(row["source_title"] or row["tool"])
        cue = ",".join(f"{t:.6f}" for t in row["preview_range"])
        clip = (f'<video controls playsinline preload="none" src="project/{quote(row["media"], safe="/")}#t={cue}"></video>'
                if row["media"] else '')
        shots.append(f'<details><summary>{start:.3f}s · {name} · {tool}</summary><p>{reason}</p>'
                     f'<button type="button" data-start="{start:.6f}">从成片播放</button>{clip}</details>')
    subtitle_link = ' · <a href="captions.srt" download>下载字幕</a>' if captions else ''
    comparison = state["film"].get("comparison")
    comparison_section = (
        f'<h2>前后对比</h2><video controls playsinline preload="none" '
        f'src="project/{quote(comparison, safe="/")}"></video>' if comparison else "")
    return f'''<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} · VibeFilming</title>
<style>
:root{{color-scheme:dark}}body{{background:#181a20;color:#faf1de;font:16px/1.6 system-ui;margin:auto;width:min(100% - 36px,960px);padding-bottom:50px}}
video{{display:block;width:100%;aspect-ratio:16/9;background:#08090b;margin:10px 0}}a{{color:#e8ca98}}
details{{margin:10px 0;border:1px solid #635a4c;padding:8px 13px}}summary,button{{cursor:pointer}}
button{{color:inherit;background:#322d35;border:1px solid #756684;padding:5px 10px;border-radius:4px}}
</style>
<h1>{title}</h1>
<video id="master" controls playsinline preload="metadata" src="project/{media}"></video>
<p><a href="project/{media}" download>下载成片</a>{subtitle_link} · <a href="project/music-skills.html">音乐 Skills</a> · <a href="project/direction.html">导演架构画布</a> · <a href="architecture.html">整体架构</a></p>
{comparison_section}
<h2>镜头与选型</h2>{''.join(shots)}
<h2>项目记录</h2><ul>{''.join(links)}<li><a href="skills/skill_music_direction/SKILL.md">音乐编导 Skill</a></li></ul>
<script>
const master=document.querySelector('#master');
document.querySelectorAll('button[data-start]').forEach(button=>button.addEventListener('click',()=>{{
 master.currentTime=Number(button.dataset.start);master.scrollIntoView({{block:'center'}});master.play().catch(()=>master.focus());
}}));
</script></html>'''


def export_zip(project, state, stream):
    """Write the verified project and an offline player to a seekable ZIP stream."""
    if not state["project"] or not state["film"]["is_current"]:
        raise ValueError("当前导演计划还没有可用的成片")
    root = ws.project_dir(project)
    captions = subtitles(state)
    with ZipFile(stream, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr("index.html", _bundle_html(state, captions))
        if captions:
            archive.writestr("captions.srt", captions)
        from . import art_canvas
        direction = art_canvas.board(root, bundle=True)
        archive.writestr("project/direction.html", art_canvas.render(direction, bundle=True))
        for relative in sorted(project_assets(state) | art_canvas.paths(direction)):
            path = root / relative
            if visible_file(root, relative):
                method = ZIP_DEFLATED if path.suffix.lower() in (".json", ".md", ".srt") else ZIP_STORED
                archive.write(path, "project/" + relative, compress_type=method)
        from . import canvas_music_skills as music
        panel = music.state(root, web=False)
        if panel.get("prior"):
            actual = music._context(root, False).get("prior_file")
            if actual and Path(actual).is_file():
                panel["prior"] = "music-skills-prior.mp4"
                archive.write(actual, "project/" + panel["prior"], compress_type=ZIP_STORED)
            else:
                panel["prior"] = None
        archive.writestr("project/music-skills.html", music.page(root, False, data=panel))
        if panel.get("saved"):
            record = _read(root / music.SELECTION)
            exports = [str(music.SELECTION), record.get("request")]
            exports.extend((s.get("code") or {}).get("scene") for s in record.get("shots", []))
            for item in exports:
                valid = visible_file(root, item, {".html", ".json"})
                if valid and valid.startswith("production/music-skills/"):
                    archive.write(root / valid, "project/" + valid)
        skill_paths = set(SKILL_FILES)
        for item in music.catalog():
            skill_paths.add(item["path"])
            skill_paths.update(item["references"])
        skill_paths.update(p.relative_to(REPO).as_posix() for p in (REPO / "skills/vf2-match-cut").rglob("*")
                           if p.is_file() and p.suffix in {".md", ".py"})
        skill_paths.add(music.SCENE.relative_to(REPO).as_posix())
        for relative in sorted(skill_paths):
            archive.write(REPO / relative, relative)
        archive.write(REPO / "docs/vf-2-architecture.html", "architecture.html")
