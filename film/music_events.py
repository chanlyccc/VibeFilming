"""Source-time rhythm candidates for scene animation."""
from __future__ import annotations

from statistics import median

from . import beat_sync

SCENE_SIGNALS = ("beat", "downbeat", "onset", "kick", "snare", "hat", "vocal")
SAMPLE_RATE = 22050


def downbeats(cues, options):
    if options.get("downbeats_s"):
        return options["downbeats_s"], "provided"
    meter = options.get("meter")
    if not meter:
        return [], "candidate"
    beats = [beat["time"] for beat in cues["beats"]]
    anchor = meter["first_downbeat_s"]
    if len(beats) < 2 or not 0 <= anchor < cues["duration"]:
        raise ValueError("无法将小节首拍对到节拍网格，请提供 beats_s 或 downbeats_s")
    closest = min(range(len(beats)), key=lambda index: abs(beats[index] - anchor))
    typical_period = median(b - a for a, b in zip(beats, beats[1:]))
    if abs(beats[closest] - anchor) > min(.125, typical_period / 4):
        raise ValueError("首拍与节拍网格相差过大，请校对 beats_s 或直接提供 downbeats_s")
    return beats[closest::meter["beats_per_bar"]], "candidate"


def _drum_candidates(samples, onsets):
    import numpy as np

    rate = SAMPLE_RATE
    size = round(.055 * rate)
    fft_size = 2048
    window = np.hanning(size)
    frequencies = np.fft.rfftfreq(fft_size, 1 / rate)
    bands = [(frequencies >= lo) & (frequencies < hi)
             for lo, hi in ((30, 175), (175, 5200), (5200, rate / 2))]
    groups = {kind: [] for kind in ("kick", "snare", "hat")}
    padded = np.pad(samples, (size, size))

    for time in onsets:
        pivot = size + round(time * rate)
        before = np.abs(np.fft.rfft(padded[pivot - size:pivot] * window, n=fft_size)) ** 2
        after = np.abs(np.fft.rfft(padded[pivot:pivot + size] * window, n=fft_size)) ** 2
        rise = np.maximum(after - before, 0)
        energy = np.array([rise[band].sum() for band in bands])
        total = energy.sum()
        if total <= 1e-6:
            continue
        band = int(energy.argmax())
        if energy[band] / total >= (.47, .50, .54)[band]:
            groups[("kick", "snare", "hat")[band]].append((time, float(np.sqrt(energy[band]))))
    return groups


def classified_events(mix_path, cues, stems, lyric_events):
    drums, vocals = stems.get("drums"), stems.get("vocals")
    duration = cues["duration"]
    events = []
    if drums or cues["onsets"]:
        samples = beat_sync.read_mono(drums["path"] if drums else mix_path, SAMPLE_RATE)
        hits = beat_sync.detect_onsets(samples, SAMPLE_RATE, 128)[1] if drums else cues["onsets"]
        offset = drums["offset_s"] if drums else 0
        hits = [time for time in hits if 0 <= time + offset < duration]
        groups = _drum_candidates(samples, hits)
        floor = max((strength for group in groups.values() for _, strength in group), default=0.) * .018
        for kind, group in groups.items():
            peak = max((strength for _, strength in group), default=1.)
            events.extend({"kind": kind, "source_time_s": round(time + offset, 6), "status": "candidate",
                           "source": "drum_stem" if drums else "mix", "strength": round(strength / peak, 4)}
                          for time, strength in group if strength >= max(floor, peak * .05))
    if vocals:
        samples = beat_sync.read_mono(vocals["path"], SAMPLE_RATE)
        _, hits = beat_sync.detect_onsets(samples, SAMPLE_RATE, 128)
        events.extend({"kind": "vocal", "source_time_s": round(time + vocals["offset_s"], 6),
                       "source": "vocal_stem", "status": "candidate"} for time in hits
                      if 0 <= time + vocals["offset_s"] < duration)
    else:
        events.extend({"kind": "vocal", "source_time_s": event["source_time_s"],
                       "source": "lyric_words", "status": event["status"]} for event in lyric_events)

    counters = {}
    for event in sorted(events, key=lambda row: row["source_time_s"]):
        kind = event["kind"]
        counters[kind] = counters.get(kind, 0) + 1
        yield {**event, "id": f"{kind}-{counters[kind]:04d}"}
