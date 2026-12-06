"""Local feasibility experiment, not a production or autonomous model reviewer.

Run with .venv/bin/python scripts/music_review_feasibility.py.
Produces actual exports and frame sheets for session-model visual review.
Original project files are read-only. No model API is called.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from film.beat_sync import _run, analyze

PROJECT = ROOT / 'outputs/music_agent/ec0012026117'
OUT = ROOT / 'outputs/music_review_feasibility'


def export(name, picture_start):
    """Keep the same original music; change picture trim only."""
    path = OUT / f'{name}.mp4'
    _run(['-i', PROJECT / 'final_b4798dec2579.mp4',
          '-i', PROJECT / 'music.wav', '-filter_complex',
          f'[0:v]trim=start={picture_start}:duration=3,setpts=PTS-STARTPTS[v];'
          '[1:a]atrim=start=20:duration=3,asetpts=PTS-STARTPTS[a]',
          '-map', '[v]', '-map', '[a]', '-c:v', 'libx264', '-crf', 20,
          '-c:a', 'aac', '-fps_mode', 'passthrough', '-movflags', '+faststart', path])
    return path


def sheet(video, name, lo=30, hi=62):
    raw = _run(['-i', video, '-an', '-vf',
                f'trim=start_frame={lo}:end_frame={hi},setpts=PTS-STARTPTS,scale=240:135',
                '-pix_fmt', 'rgb24', '-fps_mode', 'passthrough', '-f', 'rawvideo', '-'])
    frames = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 135, 240, 3)
    assert len(frames) == hi - lo
    img = Image.new('RGB', (960, 158 * ((len(frames) + 3) // 4)), '#151515')
    draw = ImageDraw.Draw(img)
    for i, frame in enumerate(frames):
        x, y = i % 4 * 240, i // 4 * 158
        img.paste(Image.fromarray(frame), (x, y))
        draw.text((x + 6, y + 137), f'F{lo+i} | {(lo+i)/24:.4f}s', fill='white')
    img.save(OUT / f'{name}.png')


def dense_audio_probe():
    """Known synthetic drum-like transients, not real-song drum ground truth."""
    import wave
    rng = np.random.default_rng(12)
    sr, duration = 22050, 12
    y = np.zeros(sr * duration, dtype=np.float64)
    kick_times = np.arange(.5, duration - .1, .5)
    hat_times = np.arange(.125, duration - .1, .125)
    for t in hat_times:
        n = int(.035 * sr)
        pulse = .09 * rng.standard_normal(n) * np.exp(-np.arange(n) / (sr * .007))
        start = round(t * sr)
        y[start:start+n] += pulse
    for i, t in enumerate(kick_times):
        n = int(.16 * sr)
        tt = np.arange(n) / sr
        pulse = .7 * np.cos(2*np.pi*(65*tt + 45*.018*(1-np.exp(-tt/.018)))) * np.exp(-tt/.035)
        if i % 2:
            pulse += .15 * rng.standard_normal(n) * np.exp(-tt/.018)
        start = round(t * sr)
        y[start:start+n] += pulse
    wav = OUT / 'known_dense_percussion.wav'
    pcm = (np.clip(y, -1, 1) * 32767).astype('<i2')
    with wave.open(str(wav), 'wb') as f:
        f.setparams((1, 2, sr, 0, 'NONE', 'not compressed'))
        f.writeframes(pcm.tobytes())
    cues = analyze(wav, 24)
    beats = np.array([x['time'] for x in cues['beats']])
    onsets = np.array(cues['onsets'])
    # Exclude edge regions from recall to avoid startup/tail effects.
    truth = hat_times[(hat_times >= 1) & (hat_times <= 11)]
    def recall(events):
        return float(np.mean([np.min(abs(events-t)) <= .04 for t in truth])) if len(events) else 0.
    return {'duration': duration, 'known_transient_interval': .125,
            'estimated_bpm': cues['bpm'], 'beat_count': len(beats), 'onset_count': len(onsets),
            'evaluation_event_count': len(truth), 'tolerance_ms': 40,
            'beat_recall_of_all_transients': recall(beats),
            'onset_recall_of_all_transients': recall(onsets),
            'limits': 'Synthetic signal only. Beat tracking estimates pulse, not every drum hit. '
                      'This does not measure real-song drum recognition or editing quality.'}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--repair', action='store_true', help='Apply a saved session-model review')
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if args.repair:
        report = json.loads((OUT / 'experiment.json').read_text())
        review = json.loads((OUT / 'before_model_review.json').read_text())
        lo, hi = review['observed_apex_frame_interval']
        target = report['target']['excerpt_time']
        correction = round((lo + hi) / 2 - target * 24)
        if not 0 < correction <= 24:
            raise ValueError('This experiment only supports a picture delay of up to 24 frames')
        start = report['before']['picture_start'] + correction / 24
        after = export('after_repaired', start)
        sheet(after, 'after_review')
        report['repair'] = {'source': 'session-model observed interval midpoint minus target',
                            'advance_picture_frames': correction}
        report['after'] = {'file': str(after), 'picture_start': start}
        (OUT / 'experiment.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
        print(json.dumps(report['repair'], ensure_ascii=False))
        return
    before = export('before_shifted', 19.5)
    sheet(before, 'before_review')
    report = {
        'model_execution': {'kind': 'current_session_visual_review', 'remote_api_called': False,
                            'app_automatic_review_tested': False},
        'experiment': 'Deliberate 12-frame picture delay; keep the same real music excerpt. '
                      'Repair is derived separately from a saved session-model visual review. '
                      'This is fault injection, not a discovered original delay.',
        'target': {'kind': 'estimated beat/onset candidate, not verified drum',
                   'original_time': 21.691610, 'excerpt_time': 1.691610},
        'before': {'file': str(before), 'picture_start': 19.5},
        'dense_audio_probe': dense_audio_probe(),
        'limits': ['Session visual observations must be recorded separately after inspecting exports.',
                   'An apex is an interval, not a unique contact frame.',
                   'No automatic perceptual quality score or real-song drum ground truth.'],
    }
    (OUT / 'experiment.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
