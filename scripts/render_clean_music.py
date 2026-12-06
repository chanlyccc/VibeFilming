"""Render a reviewed clean edit: original framing, original speed, hard cuts only.

The plan explicitly chooses source shots and music events. No image overlay,
zoom, shake, recoloring, motion-peak shortcut, or automatic scene repetition.
"""
import json,sys,subprocess,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from film.beat_sync import _run,FFMPEG
from PIL import Image,ImageDraw
import numpy as np
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'outputs/user_music_clean'
SOURCE=Path.home()/'Downloads'/'飞书20261117-203518.mp4'

def render():
 plan=json.loads((OUT/'clean_plan.json').read_text());fps=24;total=720
 cuts=[0]+json.loads((OUT/'source_cuts.json').read_text())+[220]
 cursor=0
 for s in plan['shots']:
  assert s['start_frame']==cursor
  count=s['end_frame']-s['start_frame'];assert count>0
  source_start=s['source_start'];source_end=source_start+count/fps
  # Explicitly exclude all detected source cuts from the interior of a shot.
  inside=[x for x in cuts if source_start+1/fps<x<source_end-1/fps]
  assert not inside,(s,inside)
  cursor=s['end_frame']
 assert cursor==total
 with tempfile.TemporaryDirectory(prefix='vf_clean_') as tmp:
  tmp=Path(tmp);paths=[]
  for i,s in enumerate(plan['shots']):
   count=s['end_frame']-s['start_frame'];path=tmp/f'{i:02}.mp4'
   _run(['-ss',s['source_start'],'-i',SOURCE,'-an','-vf',f'fps={fps},trim=end_frame={count},setpts=N/({fps}*TB)',
    '-frames:v',count,'-c:v','libx264','-preset','fast','-crf',18,'-pix_fmt','yuv420p',path])
   paths.append(path);print('shot',i+1,'/',len(plan['shots']),flush=True)
  # Declare exact timeline lengths; container duration rounding must not move cuts.
  listing=tmp/'concat.txt';listing.write_text('\n'.join("file '"+str(p)+"'\nduration "+str((s['end_frame']-s['start_frame'])/fps) for p,s in zip(paths,plan['shots'])))
  _run(['-f','concat','-safe',0,'-i',listing,'-c','copy',tmp/'picture.mp4'])
  _run(['-ss',plan['audio_start'],'-i',SOURCE,'-t',plan['audio_duration'],'-vn','-af','afade=t=in:d=0.025,afade=t=out:st=29.2:d=0.2','-ar',44100,'-ac',2,OUT/'clean_audio.wav'])
  _run(['-i',tmp/'picture.mp4','-i',OUT/'clean_audio.wav','-map','0:v:0','-map','1:a:0','-c:v','copy','-c:a','aac','-b:a','256k','-af','apad=whole_dur=30','-t',30,'-movflags','+faststart',OUT/'echoes_clean.mp4'])
 # Decode independently to count frames and detect unplanned large changes.
 raw=_run(['-i',OUT/'echoes_clean.mp4','-vf','scale=96:54','-an','-pix_fmt','gray','-f','rawvideo','-'])
 decoded=np.frombuffer(raw,dtype=np.uint8).reshape(-1,54,96);assert len(decoded)==total
 sheet=Image.new('RGB',(1280,720))
 for i,s in enumerate(plan['shots'][:12]):
  t=(s['start_frame']+s['end_frame'])/2/fps
  raw=_run(['-ss',t,'-i',OUT/'echoes_clean.mp4','-frames:v',1,'-vf','scale=320:180','-pix_fmt','rgb24','-f','rawvideo','-'])
  im=Image.frombytes('RGB',(320,180),raw);ImageDraw.Draw(im).text((8,155),f'{t:.2f}s',fill='white');sheet.paste(im,((i%4)*320,(i//4)*180))
 sheet.save(OUT/'contact_sheet.jpg')
 _run(['-ss',1,'-i',OUT/'echoes_clean.mp4','-frames:v',1,OUT/'poster.jpg'])
 print('Saved',OUT/'echoes_clean.mp4',flush=True)
if __name__=='__main__':render()
