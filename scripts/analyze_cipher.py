import sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from film import beat_sync as bs
import numpy as np
OUT=Path('outputs/cipher_cut')
bs._run(['-i',OUT/'cipher.mp3','-t',100,'-ac',1,'-ar',22050,OUT/'analysis.wav'])
c=bs.analyze(OUT/'analysis.wav');bs._write(OUT/'source_analysis.json',c)
print('bpm',c['bpm'],'beats',len(c['beats']))
print('first beats',[b['time'] for b in c['beats'][:20]])
for t in range(0,96,4):
 print(t,round(np.mean(c['features']['bass'][t*30:(t+4)*30]),3))
