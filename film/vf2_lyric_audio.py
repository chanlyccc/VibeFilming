"""Local audio evidence for VF 2.0 karaoke review and rhythm editing."""
from __future__ import annotations

import math
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from . import audio_analysis, vf2_execution, vf2_plan
from .beat_sync import _run
from .music_agent import save

LOCAL_MODELS = audio_analysis.ASR_CACHE.parent.parent
ASR_RATE = 16000
STEM_RATE = 44100


def _source_windows(raw, minimum, maximum):
    spans = []
    for row in raw:
        start, end = (vf2_plan.seconds(row.get(key)) for key in ("source_in_s", "source_out_s"))
        if not minimum <= start < end <= maximum:
            raise ValueError("音频选段须落在可分析的原曲区间内")
        spans.append((start, end))
    return list(dict.fromkeys(spans))


def _pcm(path, start, end, rate=1., *, sample_rate=ASR_RATE, channels=1):
    import numpy as np

    result = _run(["-ss", f"{start:.9f}", "-i", path, "-map", "0:a:0", "-t", f"{(end - start) / rate:.9f}",
                   "-af", f"atempo={rate}" if rate != 1 else "anull", "-ac", channels,
                   "-ar", sample_rate, "-f", "f32le", "-"])
    return np.frombuffer(result, dtype="<f4")


def _recognizers(names, language):
    results = {}
    if "whisper" in names:
        from faster_whisper import WhisperModel

        model_path = audio_analysis.local_lyrics_model()
        if not model_path:
            raise ValueError("找不到本地 Whisper 模型，请设置 VIBEFILMING_WHISPER_MODEL")
        model = WhisperModel(str(model_path), device="cpu", compute_type="int8", cpu_threads=4,
                             local_files_only=True)

        def whisper(samples, start, rate, end):
            segments, _ = model.transcribe(samples, language=language, beam_size=5, word_timestamps=True,
                                           temperature=0., condition_on_previous_text=False,
                                           no_speech_threshold=None, log_prob_threshold=None,
                                           compression_ratio_threshold=None)
            return {"words": [{"text": word.word.strip(), "start_s": round(start + rate * word.start, 6),
                               "end_s": round(min(end, start + rate * word.end), 6),
                               "probability": round(word.probability, 4)}
                              for segment in segments for word in segment.words or []
                              if word.start < word.end and start + rate * word.start < end]}

        results["whisper"] = (whisper, vf2_plan.file_digest(model_path / "model.bin"))
    if "sensevoice" in names:
        import sherpa_onnx

        model_dir = Path(os.environ.get("VIBEFILMING_SENSEVOICE_MODEL", str(LOCAL_MODELS / "sensevoice"))).expanduser()
        weights, tokens = model_dir / "model.int8.onnx", model_dir / "tokens.txt"
        if not weights.is_file() or not tokens.is_file():
            raise ValueError("找不到本地 SenseVoice 模型，请设置 VIBEFILMING_SENSEVOICE_MODEL")
        recognizer = sherpa_onnx.OfflineRecognizer.from_sense_voice(
            model=str(weights), tokens=str(tokens), language=language or "auto", use_itn=False,
            num_threads=4, provider="cpu",
        )

        def sensevoice(samples, start, _rate, _end):
            stream = recognizer.create_stream()
            stream.accept_waveform(ASR_RATE, samples)
            recognizer.decode_stream(stream)
            result = stream.result
            return {"text": result.text, "tokens": list(result.tokens),
                    "emission_s": [round(start + float(time), 6) for time in result.timestamps]}

        results["sensevoice"] = (sensevoice, vf2_plan.fingerprint(
            [vf2_plan.file_digest(path) for path in (weights, tokens)]))
    return results


def _resolve_recognizers(requested, language):
    backends, warnings = {}, {}
    for name in dict.fromkeys(requested):
        if name not in ("whisper", "sensevoice"):
            raise ValueError("识别后端支持 whisper 和 sensevoice")
        try:
            backends.update(_recognizers([name], language))
        except (ImportError, OSError, RuntimeError, ValueError) as exc:
            warnings[name] = str(exc)[:450]
    if not backends:
        raise ValueError("本地歌词识别不可用。 " + " / ".join(f"{key}: {value}" for key, value in warnings.items()))
    return backends, warnings


def scan(root, plan, prepared, args):
    sound = plan["soundtrack"]
    if not sound:
        raise ValueError("歌词候选识别需要成片原曲")
    ranges = _source_windows(args.get("windows", []), sound["start_s"], sound["end_s"])
    if not ranges:
        raise ValueError("请传入待核对词附近的 windows（原曲秒）")
    if any(not .25 <= end - start <= 30 for start, end in ranges):
        raise ValueError("每个歌词识别窗口为 0.25 至 30 秒")
    rates = tuple(dict.fromkeys(args.get("rates", [1., .82])))
    if not rates or any(type(rate) not in (int, float) or not .5 <= rate <= 1.5 for rate in rates):
        raise ValueError("Whisper 复核速度须在 0.5 至 1.5 之间")
    mix = vf2_plan.project_file(root, sound["path"])
    mix_sha = vf2_plan.file_digest(mix)
    if mix_sha != sound["sha256"]:
        raise ValueError("原曲源文件与成片音轨计划不一致")
    inputs = [("mix", mix, 0., mix_sha)]
    vocals = args.get("vocals") or {}
    if vocals:
        stem = vf2_plan.project_file(root, vocals["path"])
        offset = vocals.get("offset_s", 0.)
        if type(offset) not in (int, float) or not math.isfinite(offset) or stem == mix:
            raise ValueError("人声复核需要独立分轨和有限的原曲偏移")
        inputs.append(("vocals", stem, offset, vf2_plan.file_digest(stem)))
    language = args.get("language") or None
    requested = args.get("backends", ["whisper", "sensevoice"])
    backends, warnings = _resolve_recognizers(requested, language)
    provenance = {"inputs": [{"role": role, "path": path.relative_to(root).as_posix(),
                              "offset_s": offset, "sha256": digest} for role, path, offset, digest in inputs],
                  "models": {name: digest for name, (_, digest) in backends.items()},
                  "language": language, "rates": list(rates), "windows": ranges}
    identity = vf2_plan.fingerprint(["lyric-candidates-v1", prepared["base_id"], requested, provenance])[:16]
    destination = root / "production" / "lyric_review" / f"{identity}.candidates.json"
    if destination.is_file():
        report = vf2_execution._read(destination)
        return {"path": destination.relative_to(root).as_posix(), **report}
    results = []
    for role, path, offset, _ in inputs:
        for first, end in ranges:
            start = max(first, offset)
            if end - start < .25:
                continue
            applicable = [(name, rate, run) for name, (run, _) in backends.items()
                          for rate in (rates if name == "whisper" else (1.,))]
            pcm_by_rate = {}
            for backend, rate, run in applicable:
                if rate not in pcm_by_rate:
                    pcm_by_rate[rate] = _pcm(path, start - offset, end - offset, rate)
                samples = pcm_by_rate[rate]
                if len(samples) < ASR_RATE // 4:
                    continue
                usable_end = min(end, start + len(samples) / ASR_RATE * rate)
                results.append({"role": role, "backend": backend, "rate": rate, "window": [start, usable_end],
                                **run(samples, start, rate, usable_end)})
    report = {"contract": "vibefilming.lyric-candidates/v1", "base_id": prepared["base_id"],
              "time_domain": "source_seconds", "status": "candidate", "provenance": provenance,
              "warnings": warnings, "results": results}
    save(destination, report)
    return {"path": destination.relative_to(root).as_posix(), **report}


def _mdx_vocals(samples, model):
    import numpy as np
    import onnxruntime as ort
    from scipy import fft
    from scipy.signal import windows

    fft_size, hop = 7680, 1024
    context = fft_size // 2
    options = ort.SessionOptions()
    options.intra_op_num_threads = 3
    options.inter_op_num_threads = 1
    backend = ort.InferenceSession(str(model), options, providers=["CPUExecutionProvider"])
    names = backend.get_inputs()
    if len(names) != 1 or names[0].shape[1:] != [4, 3072, 256]:
        raise ValueError("请使用 [1, 4, 3072, 256] 的 UVR MDX Vocals FT 模型")
    model_input = names[0].name
    bins, hops = 3072, 256
    length = hop * (hops - 1)
    stride = length - fft_size
    hann = windows.hann(fft_size, sym=False).astype(np.float32)
    weight = hann * hann
    norm = np.zeros(length + fft_size, np.float32)
    for i in range(hops):
        norm[i * hop:i * hop + fft_size] += weight
    norm = norm[context:context + length].clip(1e-8)
    extended = np.pad(samples, ((0, 0), (context, length)))
    parts = []
    for start in range(0, samples.shape[1], stride):
        segment = extended[:, start:start + length]
        padded = np.pad(segment, ((0, 0), (context, context)), mode="reflect")
        windows_in = np.lib.stride_tricks.sliding_window_view(padded, fft_size, axis=-1)[:, ::hop, :]
        spectrum = fft.rfft(windows_in * hann, axis=-1).transpose(0, 2, 1)[:, :bins]
        tensor = np.stack((spectrum.real, spectrum.imag), axis=1).reshape(1, 4, bins, hops)
        tensor[:, :, :3, :] = 0
        predicted = backend.run(None, {model_input: tensor})[0][0].reshape(2, 2, bins, hops)
        signal = fft.irfft((predicted[:, 0] + 1j * predicted[:, 1]).transpose(0, 2, 1), n=fft_size, axis=-1)
        signal *= hann
        recovered = np.zeros((2, length + fft_size), np.float32)
        for i in range(hops):
            recovered[:, i * hop:i * hop + fft_size] += signal[:, i]
        overlap = recovered[:, context:context + length] / norm
        parts.append(overlap[:, context:-context])
    return np.concatenate(parts, axis=1)[:, :samples.shape[1]]


def separate(root, args):
    """Write sample-aligned vocal and percussive evidence from a local soundtrack."""
    import librosa
    import numpy as np
    from scipy.io import wavfile

    from . import film_sdk, workspace as ws

    source = vf2_plan.project_file(root, args["source"])
    model = Path(os.environ.get("VIBEFILMING_MDX_VOCALS_MODEL",
                                str(LOCAL_MODELS / "mdx-vocals-ft.onnx"))).expanduser()
    if not model.is_file():
        raise ValueError("找不到 UVR MDX Vocals FT，请设置 VIBEFILMING_MDX_VOCALS_MODEL")
    duration = film_sdk.probe_duration(str(source))
    if duration <= 0:
        raise ValueError("原曲没有可分析的时长")
    start, end = _source_windows([{"source_in_s": args.get("source_in_s", 0),
                                  "source_out_s": args.get("source_out_s", duration)}], 0, duration)[0]
    if end - start < .25:
        raise ValueError("分轨需要至少 0.25 秒的音频")
    source_sha, model_sha = (vf2_plan.file_digest(path) for path in (source, model))
    identity = vf2_plan.fingerprint(["mdx-hpss-v1", source_sha, model_sha, start, end])[:16]
    folder = root / "audios" / f"vf2-stems-{identity}"
    receipt = folder / "stems.json"
    result = vf2_execution._read(receipt)
    if not result or not all((root / row["path"]).is_file() and
                             vf2_plan.file_digest(root / row["path"]) == row["sha256"]
                             for row in result["stems"].values()):
        raw = _pcm(source, start, end, sample_rate=STEM_RATE, channels=2).reshape(-1, 2).T
        if raw.shape[1] < STEM_RATE // 4:
            raise ValueError("无法从所选原曲区间解出有效音频")
        vocals = _mdx_vocals(raw, model).mean(axis=0)
        _, drums = librosa.effects.hpss(raw.mean(axis=0) - vocals, margin=(1, 3))
        folder.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=folder, prefix=".separate-") as temp:
            for name, values, peak in (("vocals", vocals, .65), ("drums", drums, .78)):
                scale = peak / max(.01, float(np.percentile(np.abs(values), 99.5)))
                pcm = np.rint(np.clip(values * scale, -1, 1) * 32767).astype(np.int16)
                wavfile.write(Path(temp) / f"{name}.wav", STEM_RATE, pcm)
            for name in ("vocals", "drums"):
                (Path(temp) / f"{name}.wav").replace(folder / f"{name}.wav")
        result = {"contract": "vibefilming.stems/v1", "source": source.relative_to(root).as_posix(),
                  "source_sha256": source_sha, "model_sha256": model_sha,
                  "drums_method": "HPSS on the mix minus the MDX vocal estimate",
                  "source_in_s": start, "source_out_s": end, "sample_rate": STEM_RATE,
                  "samples_per_stem": raw.shape[1], "stems": {
                      name: {"path": (folder / f"{name}.wav").relative_to(root).as_posix(), "offset_s": start,
                             "sha256": vf2_plan.file_digest(folder / f"{name}.wav")}
                      for name in ("vocals", "drums")}}
        save(receipt, result)
    if args.get("register"):
        def register(manifest):
            audios = manifest.setdefault("materials", {}).setdefault("reference_audio", [])
            for row in result["stems"].values():
                file = str(root / row["path"])
                if file not in audios and row["path"] not in audios:
                    audios.append(file)
        ws.update_manifest(root.name, register)
    return {"path": receipt.relative_to(root).as_posix(), **result}
