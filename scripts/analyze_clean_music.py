import sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from film.beat_sync import _run
import numpy as np,librosa
from scipy.signal import find_peaks
out=Path('outputs/user_music_clean');sr=22050;hop=128
raw=_run(['-ss',40,'-i','outputs/user_music_cut/source_audio.wav','-t',50,'-ac',1,'-ar',sr,'-f','f32le','-'])
y=np.frombuffer(raw,dtype='<f4');h,p=librosa.effects.hpss(y)
env=librosa.onset.onset_strength(y=p,sr=sr,hop_length=hop)
peaks,_=find_peaks(env,distance=int(.17*sr/hop),prominence=max(.2,float(np.std(env)*.3)))
times=librosa.frames_to_time(peaks,sr=sr,hop_length=hop)+40
# Retain measured onset candidates; do not force all transients onto a global BPM grid.
candidates=[{'time':round(float(t),4),'strength':round(float(env[n]),3)} for t,n in zip(times,peaks)]
records=[]
for i in range(50):
 a=i*sr;b=(i+1)*sr
 records.append({'source_second':40+i,'rms':round(float(np.sqrt(np.mean(y[a:b]**2))),4),'percussive_rms':round(float(np.sqrt(np.mean(p[a:b]**2))),4),'harmonic_rms':round(float(np.sqrt(np.mean(h[a:b]**2))),4)})
(out/'music_features.json').write_text(json.dumps({'onsets':candidates,'seconds':records},indent=2))
print(json.dumps(records,indent=2));print('Strong onsets:',sorted(candidates,key=lambda x:x['strength'],reverse=True)[:20])
