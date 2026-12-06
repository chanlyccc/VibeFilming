"""Reproducible 15-second hybrid film. Supply NASA Earth Illuminated locally.

Usage: .venv/bin/python scripts/beat_sync_demo.py
Footage: https://svs.gsfc.nasa.gov/11474/ (NASA/JSC).
Music: original deterministic synthesis, generated here; no model or API costs.
"""
import json
import sys
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np
from film import beat_sync as bs

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'outputs/beat_sync_demo'


def soundtrack(path):
    sr, bpm, lead = 44100, 128, .12
    step = 60 / bpm
    duration = lead + 32 * step
    track = np.zeros((round(duration * sr), 2), dtype=np.float64)
    rng = np.random.default_rng(20261117)

    def add(signal, when, gain, pan=0):
        start = round(when * sr)
        signal = signal[:len(track)-start] * gain
        track[start:start+len(signal), 0] += signal * (1-pan*.45)
        track[start:start+len(signal), 1] += signal * (1+pan*.45)

    for i in range(32):
        at = lead + i * step
        t = np.arange(round(.32 * sr)) / sr
        # Pitch sweep kick, snare on 2/4, swung sixteenth texture.
        phase = 2*np.pi*(48*t + 100*.022*(1-np.exp(-t/.022)))
        kick = np.sin(phase)*np.exp(-t*17)
        add(kick, at, .68 if i >= 16 else .48)
        if i % 2:
            t = np.arange(round(.18*sr))/sr
            noise = rng.normal(0,1,len(t))
            noise = np.r_[noise[0], np.diff(noise)]
            add((noise*.18 + np.sin(2*np.pi*185*t)*.32)*np.exp(-t*24), at, .6)
        for sub in range(2 if i < 24 else 4):
            t=np.arange(round(.055*sr))/sr
            noise=rng.normal(0,1,len(t))
            add(np.r_[noise[0],np.diff(noise)]*np.exp(-t*95),
                at+sub*step/(2 if i<24 else 4), .055, (-1)**sub*.7)
        # A minor arpeggio and sidechained synth bass: an actual short score.
        midi=[45,45,48,43][(i//8)%4]
        frequency=440*2**((midi-69)/12)
        t=np.arange(round(step*.88*sr))/sr
        bass=(np.sin(2*np.pi*frequency*t)+.28*np.sin(4*np.pi*frequency*t))
        env=(1-np.exp(-t*180))*np.exp(-t*7)
        add(bass*env,at+.035,.20)
        for sub in range(2):
            note=midi+24+[0,7,12,15][(i*2+sub)%4]
            f=440*2**((note-69)/12)
            t=np.arange(round(.25*sr))/sr
            sound=(np.sin(2*np.pi*f*t)+.25*np.sin(2*np.pi*f*2.005*t))
            sound*=np.minimum(t/.006,1)*np.exp(-t*20)
            add(sound,at+sub*step/2,.11 if i<16 else .17,(-1)**sub*.4)
    track=np.tanh(track*1.1)*.88
    fade=min(round(.18*sr),len(track))
    track[-fade:]*=np.linspace(1,0,fade)[:,None]
    with wave.open(str(path),'wb') as f:
        f.setnchannels(2); f.setsampwidth(2); f.setframerate(sr)
        f.writeframes((track*32767).astype('<i2').tobytes())
    return bpm,lead


def verify(output,cues,edit):
    """Check decoded output, independently of the renderer's planned frame count."""
    import librosa
    fps=cues['fps']
    # Decode a tiny crop around the visual accent to locate its actual onset.
    raw=bs._run(['-i',output,'-vf','crop=6:6:862:62','-an','-f','rawvideo','-pix_fmt','rgb24','-'])
    pixels=np.frombuffer(raw,dtype=np.uint8).reshape(-1,6,6,3).astype(float)
    rgb=pixels.mean(axis=(1,2))
    active=(rgb[:,1]>185)&(rgb[:,1]>rgb[:,2]*1.45)
    rises=np.flatnonzero(active & ~np.r_[False,active[:-1]])
    rows=[]
    for beat in cues['beats']:
        expected=beat['frame']
        nearest=int(rises[np.argmin(abs(rises-expected))]) if len(rises) else None
        rows.append({'cue_time':beat['time'],'planned_frame':expected,
                     'measured_marker_frame':nearest,
                     'error_frames':nearest-expected if nearest is not None else None})
    source=bs._run(['-i',cues['audio'],'-ac',1,'-ar',22050,'-f','f32le','-'])
    decoded=bs._run(['-i',output,'-vn','-ac',1,'-ar',22050,'-f','f32le','-'])
    a=np.frombuffer(source,dtype='<f4');b=np.frombuffer(decoded,dtype='<f4')
    # Correlate each kick neighbourhood to detect encoding/mux offsets.
    audio_lags=[]
    from scipy.signal import correlate, correlation_lags
    for beat in cues['beats']:
        start=max(0,round((beat['time']-.03)*22050));end=min(len(a),len(b),start+4000)
        x,y=b[start:end],a[start:end]
        corr=correlate(x,y,mode='full',method='fft')
        lags=correlation_lags(len(x),len(y))
        mask=abs(lags)<1000
        lag=int(lags[mask][np.argmax(corr[mask])])
        audio_lags.append(lag/22050*1000)
    # Decoded scene differences in the footage area, excluding titles/markers.
    frames_raw=bs._run(['-i',output,'-vf','scale=96:54','-an','-f','rawvideo','-pix_fmt','gray','-'])
    frames=np.frombuffer(frames_raw,dtype=np.uint8).reshape(-1,54,96).astype(float)
    diffs=np.r_[0,np.abs(np.diff(frames,axis=0)).mean(axis=(1,2))]
    cuts=[]
    for frame in edit['cut_frames']:
        candidates=np.arange(max(1,frame-1),min(len(diffs),frame+2))
        measured=int(candidates[np.argmax(diffs[candidates])])
        cuts.append({'planned_frame':frame,'largest_difference_frame':measured,
                     'error_frames':measured-frame})
    report={'decoded_video_frames':len(pixels),'expected_video_frames':cues['total_frames'],
            'visual_marker_checks':rows,'cut_checks':cuts,
            'max_marker_error_frames':max(abs(r['error_frames']) for r in rows),
            'max_cut_error_frames':max(abs(r['error_frames']) for r in cuts),
            'max_audio_offset_ms':max(abs(t) for t in audio_lags),
            'audio_duration_difference_ms':(len(b)-len(a))/22050*1000,
            'scope':'Synthetic-score ground truth and visible cue marker/cuts; not natural-action or arbitrary-music accuracy.'}
    bs._write(OUT/'verification.json',report)
    return {k:v for k,v in report.items() if not isinstance(v,list)}


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    footage=OUT/'nasa_earth.mp4'
    if not footage.exists():
        raise SystemExit('Download the NASA source listed in the module docstring first.')
    audio=OUT/'original_128bpm.wav'
    bpm,lead=soundtrack(audio)
    print('Analyzing original score...',flush=True)
    cues=bs.analyze(audio,bpm=bpm,offset=lead)
    # Deliberate musical phrasing: long opening, quicker middle, short finale.
    selected=[0,4,8,12,14,16,18,20,22,24,25,26,27,28,29,30]
    boundaries=[0]+[cues['beats'][i]['frame'] for i in selected if i>0]+[cues['total_frames']]
    segments=[]
    for i,(a,b) in enumerate(zip(boundaries,boundaries[1:])):
        segments.append({'start_frame':a,'end_frame':b,'path':str(footage.resolve()),
                         'source_start':[22,38,53,68,85,104,122,143][i%8], 'impact':None})
    edit={'version':1,'fps':30,'total_frames':cues['total_frames'],'title':'IN / ORBIT',
          'segments':segments,'cut_frames':boundaries[1:-1],
          'selection':'Authored musical phrasing; NASA source ranges, no action alignment claim.'}
    output=OUT/'in_orbit.mp4'
    print('Rendering hybrid footage + code...',flush=True)
    print(bs.render(cues,edit,output),flush=True)
    print(json.dumps(verify(output,cues,edit),indent=2),flush=True)
    bs._write(OUT/'credits.json',{'footage':'NASA/JSC/Image Science and Analysis Laboratory/The Gateway to Astronaut Photography of Earth',
        'source':'https://svs.gsfc.nasa.gov/11474/', 'music':'Original synthesis by scripts/beat_sync_demo.py',
        'design':'Code-drawn graphics and authored montage; no generative video model used.'})
    # Contact sheet for visual QA.
    from PIL import Image,ImageDraw
    sheet=Image.new('RGB',(960,540))
    for i,t in enumerate([.5,2.1,4.1,6.2,8.2,10.1,12.2,13.2,14.6]):
        raw=bs._run(['-ss',t,'-i',output,'-frames:v',1,'-vf','scale=320:180',
                     '-f','rawvideo','-pix_fmt','rgb24','-'])
        image=Image.frombytes('RGB',(320,180),raw)
        ImageDraw.Draw(image).text((8,158),f'{t:.1f}s',fill='white')
        sheet.paste(image,((i%3)*320,(i//3)*180))
    sheet.save(OUT/'contact_sheet.jpg')


if __name__=='__main__':
    main()
