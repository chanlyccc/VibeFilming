"""Music-first editing. Run: python -m film.beat_sync --help.

Optional dependencies: pip install -e '.[rhythm]'. No model/API calls.
All cuts and animation read one absolute, integer-frame timeline.
"""
from __future__ import annotations

import argparse
import bisect
import json
import math
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path

from .film_sdk import FFMPEG


def _run(args):
    result = subprocess.run([FFMPEG, '-v', 'error', '-y', *map(str, args)],
                            capture_output=True)
    if result.returncode:
        raise RuntimeError(result.stderr.decode(errors='replace')[-2000:])
    return result.stdout


def _write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def read_mono(audio, sample_rate):
    import numpy as np

    raw = _run(['-i', audio, '-vn', '-ac', 1, '-ar', sample_rate, '-f', 'f32le', '-'])
    samples = np.frombuffer(raw, dtype='<f4')
    if len(samples) < sample_rate // 4 or not np.isfinite(samples).all():
        raise ValueError('Audio must contain at least 0.25 seconds of finite samples')
    return samples


def detect_onsets(y, sr, hop):
    import librosa
    import numpy as np

    envelope = librosa.onset.onset_strength(y=y, sr=sr, hop_length=hop)
    onsets = librosa.onset.onset_detect(onset_envelope=envelope, sr=sr,
                                      hop_length=hop, units='time', backtrack=False)
    # Refine each onset against sample-domain energy rise, instead of trusting
    # STFT window latency. Retain only a nearby measured transient.
    def refine(t):
        window = max(1, sr // 500)
        lo, hi = max(0, int((t - .065) * sr)), min(len(y), int((t + .025) * sr))
        block = y[lo:hi]
        if len(block) < window * 3:
            return float(t)
        energy = np.convolve(block * block, np.ones(window) / window, mode='valid')
        rise = energy[window:] - energy[:-window]
        return (lo + int(np.argmax(rise)) + window) / sr
    hits = sorted(set(round(refine(float(t)), 6) for t in onsets))
    return envelope, hits


def analyze(audio, fps=30, *, beats=None, bpm=None, offset=0.0, allow_unmetered=False):
    """Detect beat candidates, onsets and real band energy; never claim downbeats.

    Explicit beats take precedence. BPM+offset provides a user-corrected grid.
    Automatic beats are estimates, particularly for swing, vocals and rubato.
    """
    import numpy as np
    import librosa

    if not 1 <= fps <= 120:
        raise ValueError('fps must be between 1 and 120')
    audio = Path(audio).expanduser().resolve(strict=True)
    sr, hop = 22050, 128
    y = read_mono(audio, sr)
    duration = len(y) / sr
    if not allow_unmetered and np.max(np.abs(y)) < 1e-5:
        raise ValueError('Silent audio has no detectable musical rhythm')
    envelope, hits = detect_onsets(y, sr, hop)
    if beats is not None:
        grid = [float(t) for t in beats]
        method = 'supplied_beats'
        tempo = 60 / float(np.median(np.diff(grid))) if len(grid) > 1 else None
    elif bpm is not None:
        if not math.isfinite(bpm) or not 20 <= bpm <= 400 or not 0 <= offset < duration:
            raise ValueError('BPM must be 20–400 and offset inside the audio')
        tempo = float(bpm)
        grid = np.arange(offset, duration, 60 / tempo).tolist()
        method = 'supplied_bpm_and_offset'
    else:
        tempo, detected = librosa.beat.beat_track(onset_envelope=envelope,
                                                 sr=sr, hop_length=hop, trim=True)
        tempo = float(np.asarray(tempo).item())
        if len(detected) < 2:
            if not allow_unmetered:
                raise ValueError('No reliable beat grid; supply beats or BPM + offset')
            tempo, detected = None, []
        grid = []
        for t in librosa.frames_to_time(detected, sr=sr, hop_length=hop):
            near = min(hits, key=lambda h: abs(h - t)) if hits else float(t)
            grid.append(near if abs(near - t) <= .075 else float(t))
        method = 'librosa_estimate_onset_refined' if grid else 'onset_only'
    if ((not grid and method != 'onset_only') or any(not math.isfinite(t) or t < 0 or t >= duration for t in grid)
            or any(b <= a for a, b in zip(grid, grid[1:]))):
        raise ValueError('Beats must be finite, strictly increasing and inside the audio')
    nframes = math.ceil(duration * fps)
    spectrum = np.abs(librosa.stft(y, n_fft=2048, hop_length=hop))
    frequencies = librosa.fft_frequencies(sr=sr, n_fft=2048)
    features = {}
    feature_times = librosa.frames_to_time(np.arange(spectrum.shape[1]), sr=sr, hop_length=hop)
    for name, low, high in [('bass', 25, 180), ('mid', 180, 2500), ('high', 2500, 10000)]:
        energy = np.sqrt(np.mean(spectrum[(frequencies >= low) & (frequencies < high)] ** 2, axis=0))
        energy /= max(float(np.percentile(energy, 95)), 1e-8)
        values = np.interp(np.arange(nframes) / fps, feature_times, energy)
        features[name] = np.clip(values, 0, 1).round(4).tolist()
    cue_beats = [{'time': round(t, 6), 'frame': round(t * fps)} for t in grid]
    warnings = ['Bar phase and semantic song sections have not been detected.']
    if method == 'onset_only':
        warnings.insert(0, 'No reliable beat grid; onset candidates are still available.')
    else:
        warnings.insert(0, 'Automatic beat tracking is approximate; audition and correct the grid.')
    return {'version': 1, 'audio': str(audio), 'duration': duration, 'fps': fps,
            'total_frames': nframes, 'bpm': tempo, 'method': method,
            'warnings': warnings,
            'beats': cue_beats, 'onsets': hits, 'features': features}


def plan(cues, clips, *, title='IN MOTION'):
    """Choose sparse/dense cuts from measured energy, using absolute frame positions.

    Clips: [{path, start, end, impact?}]. Optional impact is a source-video
    timestamp to align to an interior beat, without stretching the soundtrack.
    Clip choice is round-robin, not a claim of semantic/motion understanding.
    """
    fps, total = cues['fps'], cues['total_frames']
    if not clips:
        raise ValueError('Provide at least one video clip')
    frames = sorted(set(b['frame'] for b in cues['beats'] if 0 <= b['frame'] < total))
    if not frames:
        raise ValueError('No beats inside timeline')
    boundaries = [0]
    i = 0
    while i < len(frames):
        frame = frames[i]
        energy = cues['features']['bass'][frame]
        step = 1 if energy > .82 else 2 if energy > .40 else 4
        if frame - boundaries[-1] >= round(.32 * fps) and total - frame >= round(.32 * fps):
            boundaries.append(frame)
        i += step
    boundaries.append(total)
    segments = []
    for index, (a, b) in enumerate(zip(boundaries, boundaries[1:])):
        source = clips[index % len(clips)]
        path = str(Path(source['path']).expanduser().resolve(strict=True))
        start, end = float(source.get('start', 0)), float(source['end'])
        length = (b - a) / fps
        if not math.isfinite(start + end) or start < 0 or end - start + 1e-6 < length:
            raise ValueError(f'Clip {path} range is too short for {length:.3f}s segment')
        source_start = start
        impact = None
        if source.get('impact') is not None:
            hit = next((f for f in frames if a < f < b), None)
            if hit is None:
                raise ValueError('Impact alignment needs an interior beat; use a longer segment')
            source_start = float(source['impact']) - (hit - a) / fps
            if source_start < start or source_start + length > end + 1e-6:
                raise ValueError('Source impact cannot fit the selected segment/range')
            impact = {'source_time': float(source['impact']), 'target_frame': hit}
        segments.append({'start_frame': a, 'end_frame': b, 'path': path,
                         'source_start': source_start, 'impact': impact})
    return {'version': 1, 'fps': fps, 'total_frames': total, 'title': title,
            'segments': segments, 'cut_frames': boundaries[1:-1],
            'selection': 'round_robin_with_optional_explicit_impact'}


@lru_cache(maxsize=128)
def _font(size, cjk=False):
    from PIL import ImageFont
    candidates = ['/System/Library/Fonts/Supplemental/Arial Bold.ttf',
                  '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf']
    if cjk:
        candidates = ['/System/Library/Fonts/Hiragino Sans GB.ttc',
                      '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc'] + candidates
    for p in candidates:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default(size=size)


def overlay(image, frame, cues, edit):
    """Pure frame-time graphics: real spectrum, cue-locked shapes and typography."""
    from PIL import Image, ImageDraw
    w, h = image.size
    fps = cues['fps']
    beats = [b['frame'] for b in cues['beats']]
    pos = bisect.bisect_right(beats, frame) - 1
    age = (frame - beats[pos]) / fps if pos >= 0 else 100
    pulse = math.exp(-age * 15)
    # Actual picture motion lands on the same cue as the graphic impact.
    # An instantaneous punch-in eases back; no accumulated transform state.
    scale = 1 + .055 * pulse
    enlarged = image.resize((math.ceil(w * scale), math.ceil(h * scale)))
    dx, dy = (enlarged.width-w)//2, (enlarged.height-h)//2
    image = enlarged.crop((dx, dy, dx+w, dy+h))
    layer = Image.new('RGBA', (w, h))
    d = ImageDraw.Draw(layer)
    margin = int(w * .055)
    white, accent = (240, 244, 241, 255), (205, 255, 94, 255)
    # Title cards punctuate the opening, middle phrase and ending. Everything
    # else leaves the footage visible, with restrained cue-driven accents.
    total = cues['total_frames']
    intro = frame < beats[min(4, len(beats) - 1)]
    outro = frame >= total - round(fps * 1.3)
    if intro or outro:
        d.rectangle((0, 0, w, h), fill=(8, 17, 23, 165))
        label = edit['title'] if intro else 'FEEL THE PULSE.'
        cjk = any(ord(char) > 127 for char in label)
        font = _font(int(w * .090), cjk)
        # Fit arbitrary supplied titles to the actual available width.
        while d.textbbox((0, 0), label, font=font)[2] > w - 2 * margin and font.size > 12:
            font = _font(font.size - 2, cjk)
        d.text((margin, int(h * .35)), label, font=font, fill=white)
        d.text((margin, int(h * .57)), 'MUSIC × FOOTAGE × CODE', font=_font(int(w * .022)), fill=accent)
    d.text((margin, int(h * .065)), 'V / F     —     RHYTHM STUDY 01',
           font=_font(int(w * .015)), fill=white)
    # A small ring's impact peaks on the musical frame; its expansion decays.
    cx, cy = int(w * .9), int(h * .12)
    radius = int(w * (.012 + .020 * (1 - pulse)))
    d.ellipse((cx-radius, cy-radius, cx+radius, cy+radius), outline=accent,
              width=max(1, int(3 * pulse)))
    if pulse > .5:
        d.ellipse((cx-3, cy-3, cx+3, cy+3), fill=accent)
    # Phrase accents, rather than filling every beat with a large effect.
    if pos >= 0 and pos % 4 == 0 and pulse > .08 and not intro and not outro:
        radius = int(w * (.08 + .26 * (1-pulse)))
        center = (w//2, h//2)
        d.ellipse((center[0]-radius, center[1]-radius, center[0]+radius, center[1]+radius),
                  outline=(*accent[:3], int(160*pulse)), width=2)
        span=int(w*.06*pulse)
        for sign in (-1,1):
            x=w//2+sign*int(w*.31)
            d.line((x, h//2-span, x, h//2+span),fill=accent,width=3)
    if not intro and not outro:
        phase = min(3, max(0, pos)//8)
        caption = ['01 / DRIFT', '02 / EXPLORE', '03 / ACCELERATE', '04 / RELEASE'][phase]
        font = _font(int(w*.022))
        bounds=d.textbbox((0,0),caption,font=font)
        d.text((w-margin-bounds[2], int(h*.86)),caption,font=font,fill=white)
    for i, key in enumerate(('bass', 'mid', 'high')):
        value = cues['features'][key][frame]
        x = margin + i * int(w * .022)
        base = int(h * .9)
        d.rectangle((x, base - max(2, int(value * h * .09)), x+int(w*.009), base), fill=accent)
    progress = frame / max(1, total - 1)
    d.line((margin, h-margin//2, w-margin, h-margin//2), fill=(255,255,255,60), width=2)
    d.line((margin, h-margin//2, margin+(w-2*margin)*progress, h-margin//2), fill=accent, width=2)
    return Image.alpha_composite(image.convert('RGBA'), layer).convert('RGB')


def render(cues, edit, output, *, width=960, height=540):
    """Stream frames with bounded memory. Each segment has an exact frame count.

    Music is mapped from time zero, never stretched or loudness-adjusted.
    Source video audio is intentionally replaced by the chosen music.
    """
    from PIL import Image
    if (width < 64 or height < 64 or width % 2 or height % 2):
        raise ValueError('Output dimensions must be even and at least 64')
    fps, total = cues['fps'], cues['total_frames']
    segments = edit['segments']
    if edit['fps'] != fps or edit['total_frames'] != total:
        raise ValueError('Cue and edit frame clocks differ')
    cursor = 0
    for seg in segments:
        if seg['start_frame'] != cursor or seg['end_frame'] <= cursor:
            raise ValueError('Timeline must be contiguous and ordered')
        cursor = seg['end_frame']
    if cursor != total:
        raise ValueError('Timeline does not cover the full audio')
    output = Path(output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='vf_rhythm_') as temp:
        silent = Path(temp) / 'picture.mp4'
        with tempfile.TemporaryFile() as errors:
            encoder = subprocess.Popen([FFMPEG, '-v', 'error', '-y', '-f', 'rawvideo',
                '-pix_fmt', 'rgb24', '-s', f'{width}x{height}', '-r', str(fps), '-i', '-',
                '-an', '-c:v', 'libx264', '-preset', 'fast', '-crf', '19',
                '-pix_fmt', 'yuv420p', '-frames:v', str(total), str(silent)],
                stdin=subprocess.PIPE, stderr=errors)
            try:
                for seg in segments:
                    count = seg['end_frame'] - seg['start_frame']
                    filters = (f'fps={fps},scale={width}:{height}:force_original_aspect_ratio=increase,'
                               f'crop={width}:{height},setsar=1')
                    with tempfile.TemporaryFile() as decode_errors:
                        decoder = subprocess.Popen([FFMPEG, '-v', 'error', '-ss', str(seg['source_start']),
                            '-i', seg['path'], '-vf', filters, '-frames:v', str(count), '-an',
                            '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'],
                            stdout=subprocess.PIPE, stderr=decode_errors)
                        try:
                            for frame in range(seg['start_frame'], seg['end_frame']):
                                size = width * height * 3
                                data = bytearray()
                                while len(data) < size:
                                    block = decoder.stdout.read(size - len(data))
                                    if not block:
                                        break
                                    data.extend(block)
                                if len(data) != size:
                                    raise RuntimeError(f'Source ended early at output frame {frame}: {seg["path"]}')
                                picture = Image.frombytes('RGB', (width, height), bytes(data))
                                encoder.stdin.write(overlay(picture, frame, cues, edit).tobytes())
                            decoder.wait(timeout=30)
                            if decoder.returncode:
                                decode_errors.seek(0)
                                raise RuntimeError(decode_errors.read().decode(errors='replace'))
                        finally:
                            decoder.stdout.close()
                            if decoder.poll() is None:
                                decoder.kill()
                            decoder.wait()
                encoder.stdin.close()
                encoder.wait(timeout=120)
                if encoder.returncode:
                    errors.seek(0)
                    raise RuntimeError(errors.read().decode(errors='replace'))
            finally:
                if encoder.stdin and not encoder.stdin.closed:
                    encoder.stdin.close()
                if encoder.poll() is None:
                    encoder.kill()
                encoder.wait()
        _run(['-i', silent, '-i', cues['audio'], '-map', '0:v:0', '-map', '1:a:0',
              '-c:v', 'copy', '-c:a', 'aac', '-b:a', '256k', '-movflags', '+faststart', output])
    _write(output.with_suffix('.cues.json'), cues)
    _write(output.with_suffix('.edit.json'), edit)
    return {'path': str(output), 'frames': total, 'cuts': len(edit['cut_frames']),
            'duration': total / fps, 'fps': fps,
            'note': 'Frame-clock alignment; perceptual/action sync requires final-file review.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--audio', required=True)
    parser.add_argument('--clips', required=True, help='JSON array of {path,start,end,impact?}')
    parser.add_argument('--output', required=True)
    parser.add_argument('--bpm', type=float)
    parser.add_argument('--offset', type=float, default=0)
    parser.add_argument('--beats', help='JSON array of authoritative beat times in seconds')
    parser.add_argument('--fps', type=int, default=30)
    parser.add_argument('--width', type=int, default=960)
    parser.add_argument('--height', type=int, default=540)
    parser.add_argument('--title', default='IN MOTION')
    args = parser.parse_args()
    beats = json.loads(Path(args.beats).read_text()) if args.beats else None
    cues = analyze(args.audio, args.fps, beats=beats, bpm=args.bpm, offset=args.offset)
    clips = json.loads(Path(args.clips).read_text())
    edit = plan(cues, clips, title=args.title)
    print(json.dumps(render(cues, edit, args.output, width=args.width, height=args.height), indent=2))


if __name__ == '__main__':
    main()
