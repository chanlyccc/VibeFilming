"""Source-time music evidence for the pre-script stage."""

from __future__ import annotations

import bisect
import math
import os
from pathlib import Path
from statistics import mean, median

from . import beat_sync, lyric_alignment, music_events

ASR_CACHE = (
    Path(__file__).resolve().parents[1] / "outputs/local_models"
    / "models--Systran--faster-whisper-base/snapshots"
)


def local_lyrics_model():
    configured = os.environ.get("VIBEFILMING_WHISPER_MODEL")
    models = [Path(configured).expanduser()] if configured else sorted(ASR_CACHE.glob("*"))
    required_files = ("model.bin", "config.json", "tokenizer.json")
    return next((model for model in models if all((model / file).is_file() for file in required_files)), None)


def transcribe_local(path, model_path, *, condition_on_previous_text=True, word_timestamps=False):
    """Reuse the installed model without fetching weights; times are relative to path."""
    import numpy as np
    from faster_whisper import WhisperModel

    model = WhisperModel(str(model_path), device="cpu", compute_type="int8", cpu_threads=6,
                         local_files_only=True)
    pcm = np.frombuffer(beat_sync._run(
        ["-i", path, "-vn", "-ac", 1, "-ar", 16000, "-f", "f32le", "-"]), dtype="<f4")
    segments, info = model.transcribe(pcm, beam_size=3,
                                     condition_on_previous_text=condition_on_previous_text,
                                     word_timestamps=word_timestamps)
    return {
        "language": info.language,
        "segments": [
            {"start": row.start, "end": row.end, "text": row.text.strip(),
             "avg_logprob": row.avg_logprob, "no_speech_prob": row.no_speech_prob,
             **({"words": [{"text": word.word.strip(), "start_s": word.start, "end_s": word.end}
                           for word in row.words or []]} if word_timestamps else {})}
            for row in segments
        ],
    }


def _describe_sections(cues):
    """Suggest changes in texture and rhythmic activity, with measurable evidence."""
    duration, fps = cues["duration"], cues["fps"]
    onsets = [t for t in cues["onsets"] if 0 <= t < duration]
    bands = cues["features"]

    def describe(start, end):
        a, b = round(start * fps), max(round(start * fps) + 1, math.ceil(end * fps))
        energy = [mean(values[a:b]) for values in bands.values()]
        density = (bisect.bisect_left(onsets, end) - bisect.bisect_left(onsets, start)) / (end - start)
        return energy, density

    windows = [(float(start), min(start + 2., duration))
               for start in range(0, math.ceil(duration), 2)]
    profiles = [describe(start, end) for start, end in windows]
    changes = [
        mean(abs(a - b) for a, b in zip(left_energy, right_energy))
        + min(abs(left_rate - right_rate) / 10, .30)
        for (left_energy, left_rate), (right_energy, right_rate) in zip(profiles, profiles[1:])
    ]
    threshold = max(.13, 1.6 * median(changes)) if changes else math.inf
    boundaries = [0.]
    for i, strength in enumerate(changes):
        t = windows[i + 1][0]
        neighbors = changes[max(0, i - 1):i + 2]
        if strength >= threshold and strength == max(neighbors) and t - boundaries[-1] >= 4 and duration - t >= 3:
            boundaries.append(t)
    boundaries.append(duration)

    sections = []
    typical_rate = median(rate for _, rate in profiles)
    for start, end in zip(boundaries, boundaries[1:]):
        energy, density = describe(start, end)
        if density < .8 or density < .65 * typical_rate:
            hint = "起音稀疏，画面可以留出停顿。"
        elif density > 1.3 * typical_rate and density > 2:
            hint = "起音比全曲常见水平更密，画面可以增强推进感。"
        else:
            hint = "起音密度接近全曲常见水平，结合旋律、歌词或用户意图判断氛围。"
        sections.append({
            "start_s": round(start, 6), "end_s": round(end, 6),
            "status": "candidate", "creative_hint": hint,
            "evidence": {"onsets_per_second": round(density, 3),
                         "relative_band_energy": {name: round(value, 3)
                                                  for name, value in zip(bands, energy)}},
        })
    return sections


def _recognize_lyrics(path, duration, offset=0.):
    model = local_lyrics_model()
    if model is None:
        return {"status": "unavailable", "reason": "未找到已安装的本地转写模型", "lines": []}
    try:
        result = transcribe_local(path, model, condition_on_previous_text=False, word_timestamps=True)
    except (ImportError, OSError, RuntimeError, ValueError) as exc:
        return {"status": "unavailable", "reason": type(exc).__name__, "lines": []}
    lines = []
    for row in result["segments"]:
        first = max(0., round(row["start"] + offset, 3))
        last = min(round(row["end"] + offset, 3), round(duration, 3))
        if not (row["text"] and first < last and row["avg_logprob"] >= -.85 and row["no_speech_prob"] < .4):
            continue
        line = {"start_s": first, "end_s": last,
                "text": row["text"], "timing": "candidate", "avg_logprob": round(row["avg_logprob"], 3)}
        words = []
        cursor = line["start_s"]
        for word in row.get("words", []):
            start = max(cursor, round(word["start_s"] + offset, 3))
            end = min(line["end_s"], round(word["end_s"] + offset, 3))
            if word["text"] and start < end:
                words.append({"text": word["text"], "start_s": start, "end_s": end})
                cursor = end
        if words:
            line["words"] = words
        lines.append(line)
    return {
        "status": "candidate" if lines else "not_detected", "source": "local_asr",
        "language": result["language"] if lines else None, "lines": lines,
    }


def _lyrics(path, options, duration):
    supplied = options["lyrics"]
    if any(row.get("end_s", 0) > duration + .01 for row in supplied):
        raise ValueError("用户提供的歌词时间超过音频时长")
    if options["kind"] == "instrumental":
        return {"status": "not_applicable", "source": "user", "lines": []}
    lines = [{**line, "timing": "provided" if "start_s" in line else "untimed"} for line in supplied]
    wanted = sum(not line.get("words") for line in lines)
    given = {"status": "provided", "source": "user", "lines": lines}
    if lines and (not options.get("align_lyrics") or not wanted):
        return given
    stem = options.get("stems", {}).get("vocals")
    audio_source = "vocal_stem" if stem else "mix"
    observed = _recognize_lyrics(stem["path"], duration, stem["offset_s"]) if stem else _recognize_lyrics(path, duration)
    if not lines:
        return {**observed, "audio_source": audio_source}
    aligned = lyric_alignment.match_lyrics(lines, observed["lines"], duration)
    matched = sum(line.get("word_timing") == "candidate" for line in aligned)
    status = observed["status"]
    if status == "candidate" and matched < wanted:
        status = "partial" if matched else "unmatched"
    return {**given, "lines": aligned, "alignment": {
        "status": status, "method": "local_asr_exact_text", "audio_source": audio_source,
        "matched_lines": matched, "requested_lines": wanted,
        **({"reason": observed["reason"]} if "reason" in observed else {}),
    }}


def analyze_track(path, options):
    cues = beat_sync.analyze(path, allow_unmetered=True, beats=options.get("beats_s"))
    duration = cues["duration"]
    start = options["start_s"]
    end = options["end_s"] if options["end_s"] is not None else duration
    if not 0 <= start < end <= duration + .01:
        raise ValueError("音频选段必须落在源文件时长内")
    downbeats, downbeat_status = music_events.downbeats(cues, options)
    if downbeats and downbeats[-1] >= duration:
        raise ValueError("强拍须位于原曲时长内")
    sections = _describe_sections(cues)
    sources = [
        ("beat", [beat["time"] for beat in cues["beats"]]),
        ("onset", [t for t in cues["onsets"] if 0 <= t < duration]),
        ("section_change", [section["start_s"] for section in sections[1:]]),
    ]
    events = [
        {"id": f"{kind}-{index:04d}", "kind": kind, "source_time_s": t,
         "status": "provided" if kind == "beat" and options.get("beats_s") else "candidate"}
        for kind, times in sources for index, t in enumerate(times, 1)
    ]
    events.extend({"id": f"downbeat-{index:04d}", "kind": "downbeat", "source_time_s": t, "status": downbeat_status}
                  for index, t in enumerate(downbeats, 1))
    onsets = sources[1][1]
    events.extend(
        {"id": f"gap-{index:04d}", "kind": "onset_gap", "source_time_s": before,
         "end_s": after, "status": "candidate"}
        for index, (before, after) in enumerate(zip(onsets, onsets[1:]), 1)
        if after - before >= 1.25
    )
    lyrics = _lyrics(path, options, duration)
    timed_words = ((line.get("word_timing", line["timing"]), word)
                   for line in lyrics["lines"] for word in line.get("words", []))
    lyric_events = [{"id": f"lyric-word-{index:04d}", "kind": "lyric_word", "source_time_s": word["start_s"],
                     "end_s": word["end_s"], "text": word["text"], "status": status}
                    for index, (status, word) in enumerate(timed_words, 1)]
    events.extend(lyric_events)
    events.extend(music_events.classified_events(path, cues, options.get("stems", {}), lyric_events))
    kind = options["kind"]
    if kind == "auto":
        kind = "with_lyrics" if lyrics["status"] == "provided" else (
            "vocal_candidate" if lyrics["lines"] else "undetermined")
    return {
        "kind": kind, "role": options["role"], "duration_s": round(duration, 6),
        "selected_range_s": [start, round(min(end, duration), 6)],
        "time_basis": "source_audio_seconds",
        "method": cues["method"], "estimated_bpm": cues["bpm"],
        "sections": sections, "lyrics": lyrics,
        "events": sorted(events, key=lambda event: event["source_time_s"]),
    }
