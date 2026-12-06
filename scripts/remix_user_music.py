"""Re-edit the supplied film to a measured excerpt of its original soundtrack."""
import sys,json,math,bisect
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from film import beat_sync as bs
from PIL import Image,ImageDraw,ImageEnhance
import numpy as np
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'outputs/user_music_cut'
SOURCE=Path.home()/'Downloads'/'飞书20261117-203518.mp4'
full=json.loads((OUT/'full_analysis.json').read_text());fps=24
start=min((b['time'] for b in full['beats']),key=lambda t:abs(t-48))
beat_times=[b['time']-start for b in full['beats'] if start<=b['time']<start+30]
end=next(b['time'] for b in full['beats'] if b['time']>=start+30);duration=end-start
bs._run(['-ss',start,'-i',SOURCE,'-t',duration,'-vn','-af',f'afade=t=in:d=0.07,afade=t=out:st={duration-.35}:d=0.35','-ar',44100,'-ac',2,OUT/'remix_audio.wav'])
cues=bs.analyze(OUT/'remix_audio.wav',fps=fps,beats=beat_times);cues['method']='detected_source_music_beats';frames=[b['frame'] for b in cues['beats']]
# Editorial phrasing, with denser cuts in the middle and room at the end.
indices=[0,8,12,16,20,24,28,30,32,34,36,40,44,48,52,56]
indices=[i for i in indices if i<len(frames)-2]
bounds=[frames[i] for i in indices]+[cues['total_frames']]
windows=[(0,10),(11,22),(25,38),(40,51),(55,66),(70,83),(90,103),(106,119),(121,134),(135,146),(147,159),(160,173),(174,187),(188,199),(200,211),(209,219)]
segments=[];anchors=[]
for i,(a,b) in enumerate(zip(bounds,bounds[1:])):
 lo,hi=windows[i];length=(b-a)/fps
 raw=bs._run(['-ss',lo,'-i',SOURCE,'-t',hi-lo,'-vf',f'fps={fps},scale=96:54','-an','-pix_fmt','gray','-f','rawvideo','-'])
 small=np.frombuffer(raw,dtype=np.uint8).reshape(-1,54,96).astype(float)
 motion=np.r_[0,np.mean(abs(np.diff(small,axis=0)),axis=(1,2))]
 # Only align a measured movement peak when it fits. This is pixel motion,
 # not semantic inference of a foot landing or a cloth contact.
 interior=[f for f in frames if a+.25*fps<f<b-.25*fps]
 target=min(interior,key=lambda f:abs(f-(a+b)/2)) if interior else a
 offset=(target-a)/fps
 valid=np.arange(math.ceil(offset*fps),min(len(motion),math.floor((hi-lo-length+offset)*fps)))
 if len(valid):
  cap=np.percentile(motion,95)
  score=np.convolve(motion,np.ones(3)/3,mode='same');score[motion>max(cap*2,18)]=0
  peak=int(valid[np.argmax(score[valid])]);source_start=lo+peak/fps-offset
  anchors.append({'target_frame':target,'source_time':lo+peak/fps,'method':'low_resolution_frame_difference_peak','meaning':'movement candidate, not semantic action detection'})
 else:source_start=lo
 segments.append({'start_frame':a,'end_frame':b,'path':str(SOURCE),'source_start':max(lo,source_start),'impact':anchors[-1] if len(valid) else None})
edit={'fps':fps,'total_frames':cues['total_frames'],'title':'镜中回声','cut_frames':bounds[1:-1],'segments':segments}
GOLD=(235,205,155);WHITE=(246,238,220)
def center(d,text,y,size,color=WHITE,cjk=False):
 f=bs._font(size,cjk);box=d.textbbox((0,0),text,font=f);d.text(((1280-box[2])/2,y),text,font=f,fill=color)
def overlay(image,frame,cues,edit):
 w,h=image.size;t=frame/fps;index=max(0,bisect.bisect_right(frames,frame)-1);age=(frame-frames[index])/fps
 # A restrained transient accent: retain the performer and original sunset palette.
 pulse=math.exp(-age*17);zoom=1.012+.025*pulse
 im=image.resize((math.ceil(w*zoom),math.ceil(h*zoom)),Image.Resampling.BICUBIC)
 x=(im.width-w)//2;y=(im.height-h)//2;im=im.crop((x,y,x+w,y+h))
 im=ImageEnhance.Color(im).enhance(1.04)
 layer=Image.new('RGBA',(w,h));d=ImageDraw.Draw(layer)
 d.rectangle((0,0,w,48),fill=(9,10,10,255));d.rectangle((0,h-48,w,h),fill=(9,10,10,255))
 if t<3.8:
  fade=min(1,t/.18,max(0,(3.8-t)/.4));alpha=int(255*fade)
  d.rectangle((0,48,w,h-48),fill=(12,14,16,int(50*fade)))
  center(d,'镜 中 回 声',235,74,(*WHITE,alpha),True)
  center(d,'E C H O E S',354,24,(*GOLD,alpha))
  d.line((520,414,760,414),fill=(*GOLD,alpha),width=2)
 elif t>duration-3:
  fade=min(1,(t-(duration-3))/.3)
  d.rectangle((0,48,w,h-48),fill=(12,14,16,int(65*fade)))
  center(d,'让每一次回响，都有画面。',300,38,(*WHITE,int(255*fade)),True)
  center(d,'E C H O E S  /  MUSIC-LED RE-EDIT',380,16,(*GOLD,int(255*fade)))
 # Brief split-image accents on only two phrase boundaries.
 if index in (28,44) and age<.16:
  displacement=int(18*(1-age/.16))
  strip=im.crop((0,h//3,w,2*h//3));im.paste(strip,(displacement,h//3))
 d.text((35,16),'ECHOES / 镜中回声',font=bs._font(15,True),fill=GOLD)
 d.text((35,h-32),'原片音轨 · 重新编排',font=bs._font(14,True),fill=(170,163,148))
 progress=frame/max(1,cues['total_frames']-1)
 d.line((w-200,h-25,w-35,h-25),fill=(65,62,53),width=2)
 d.line((w-200,h-25,w-200+165*progress,h-25),fill=GOLD,width=2)
 return Image.alpha_composite(im.convert('RGBA'),layer).convert('RGB')
bs.overlay=overlay
print('Rendering',duration,'seconds / source audio starts',start,'shots',len(segments),flush=True)
result=bs.render(cues,edit,OUT/'echoes_remix.mp4',width=1280,height=720)
bs._write(OUT/'edit_notes.json',{'source':str(SOURCE),'audio_start':start,'audio_end':end,'audio_changes':'excerpt; 70ms fade-in, 350ms fade-out; no time stretch','picture':'Re-edited source footage; original code typography and restrained beat accents. No newly generated live-action footage.','anchors':anchors})
sheet=Image.new('RGB',(1280,720))
for i,t in enumerate(np.linspace(.8,duration-.8,12)):
 raw=bs._run(['-ss',float(t),'-i',OUT/'echoes_remix.mp4','-frames:v',1,'-vf','scale=320:240','-pix_fmt','rgb24','-f','rawvideo','-'])
 im=Image.frombytes('RGB',(320,240),raw);ImageDraw.Draw(im).text((10,215),f'{t:.1f}s',fill='white');sheet.paste(im,((i%4)*320,(i//4)*240))
sheet.save(OUT/'remix_contact.jpg')
bs._run(['-ss',1,'-i',OUT/'echoes_remix.mp4','-frames:v',1,OUT/'poster.jpg'])
print(result,flush=True)
