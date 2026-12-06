"""A real downloaded soundtrack, edited into an original hybrid space montage."""
import sys,json,math,bisect
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np
from PIL import Image,ImageDraw,ImageEnhance,ImageChops
from film import beat_sync as bs
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'outputs/cipher_cut';OUT.mkdir(exist_ok=True)
source=json.loads((OUT/'source_analysis.json').read_text())
start=source['beats'][20]['time'];end=source['beats'][84]['time'];duration=end-start
bs._run(['-ss',start,'-i',OUT/'cipher.mp3','-t',duration,'-af',f'afade=t=out:st={duration-.3}:d=0.3','-ar',44100,'-ac',2,OUT/'excerpt.wav'])
beat_times=[b['time']-start for b in source['beats'][20:84]]
cues=bs.analyze(OUT/'excerpt.wav',fps=30,beats=beat_times)
cues['method']='detected_source_beats_with_authored_edit';cues['source_excerpt']={'start':start,'end':end}
frames=[b['frame'] for b in cues['beats']]
# Long establishing images, accelerating edits, breathing space, then a finale.
indices=[0,4,8,12,16,18,20,22,24,26,28,30,32,36,40,42,44,46,48,49,50,51,52,53,54,55,56,60]
bounds=[frames[i] for i in indices]+[cues['total_frames']]
source_times=[22,18,34,48,72,80,56,104,136,28,64,18,112,80,48,34,72,104,18,48,80,56,136,72,104,34,22,112]
edit={'fps':30,'total_frames':cues['total_frames'],'title':'SIGNAL / EARTH','cut_frames':bounds[1:-1],'segments':[]}
for i,(a,b) in enumerate(zip(bounds,bounds[1:])):
 edit['segments'].append({'start_frame':a,'end_frame':b,'path':str(ROOT/'outputs/beat_sync_demo/nasa_earth.mp4'),'source_start':source_times[i],'impact':None})
LIME=(210,255,86);WHITE=(240,243,232);BG=(9,15,17)
def text_center(d,text,y,size,color=WHITE):
 font=bs._font(size);box=d.textbbox((0,0),text,font=font);d.text(((1280-box[2])/2,y),text,font=font,fill=color)
def overlay(image,frame,cues,edit):
 w,h=image.size;idx=max(0,bisect.bisect_right(frames,frame)-1)
 t=frame/30;age=(frame-frames[idx])/30;pulse=math.exp(-age*18)
 cut=bisect.bisect_right(bounds,frame)-1;local=(frame-bounds[cut])/30
 # Controlled punch zoom peaks on the beat, rather than random frame jitter.
 zoom=1.015+.065*pulse if idx>=8 else 1.025+.03*t/max(duration,1)
 im=image.resize((math.ceil(w*zoom),math.ceil(h*zoom)),Image.Resampling.BICUBIC)
 dx=(im.width-w)//2;dy=(im.height-h)//2
 im=im.crop((dx,dy,dx+w,dy+h));im=ImageEnhance.Color(im).enhance(1.24)
 im=ImageEnhance.Contrast(im).enhance(1.08)
 layer=Image.new('RGBA',(w,h));d=ImageDraw.Draw(layer)
 # Most of the film stays with the footage. Full-frame type appears at phrase changes.
 if idx<8:
  d.rectangle((0,0,w,h),fill=(*BG,95))
  d.text((70,128),'A SIGNAL',font=bs._font(132),fill=WHITE)
  d.text((70,262),'FROM',font=bs._font(132),fill=WHITE)
  d.text((70,396),'EARTH.',font=bs._font(132),fill=LIME)
  d.line((80,590,500+int(480*min(1,t/3)),590),fill=LIME,width=3)
 elif 24<=idx<32:
  # Split frame contact-strip motif, only over this musical phrase.
  strip=im.resize((w//3,h//3));im.paste(strip,(0,h//3));im.paste(strip,(w//3,h//3));im.paste(strip,(2*w//3,h//3))
  d.rectangle((0,h//3,w,h//3+3),fill=LIME);d.rectangle((0,2*h//3,w,2*h//3+3),fill=LIME)
  if idx in [24,28]:d.text((65,100),'NO BORDERS.',font=bs._font(85),fill=WHITE)
 elif 40<=idx<48:
  words=['RISE.','MOVE.','ORBIT.','REPEAT.'];word=words[(idx-40)//2]
  d.rectangle((0,0,w,h),fill=(*BG,75))
  text_center(d,word,220,round(150+30*pulse),LIME)
 elif idx>=56:
  d.rectangle((0,0,w,h),fill=(*BG,125))
  text_center(d,'STILL',160,132)
  text_center(d,'MOVING.',295,132,LIME)
  text_center(d,'ONE PLANET. INFINITE RHYTHM.',475,22)
  if idx>=60:
   text_center(d,'Music: Cipher — Kevin MacLeod / incompetech.com',567,17)
   text_center(d,'CC BY 3.0 · creativecommons.org/licenses/by/3.0 · excerpt + fade',595,15)
   text_center(d,'Footage: NASA / JSC · original edit & graphics: VibeFilming',622,15)
 else:
  # Sparse orbital geometry expands from the musical hit and dissipates.
  if idx%4==0 and age<.3:
   r=int(80+age*950);alpha=int(150*(1-age/.3))
   d.ellipse((w//2-r,h//2-r,w//2+r,h//2+r),outline=(*LIME,alpha),width=3)
  # Corner registration brackets on photographic frames.
  length=28+int(20*pulse)
  for x,y,sx,sy in [(50,75,1,1),(w-50,75,-1,1),(50,h-75,1,-1),(w-50,h-75,-1,-1)]:
   d.line((x,y,x+length*sx,y),fill=(*WHITE,150),width=2)
   d.line((x,y,x,y+length*sy),fill=(*WHITE,150),width=2)
  if idx in [16,32,48] and age<.22:
   d.rectangle((0,0,w,h),fill=(*LIME,int(32*(1-age/.22))))
 # Stable editorial frame and a readable audio credit at the end.
 d.rectangle((0,0,w,38),fill=(*BG,230));d.rectangle((0,h-38,w,h),fill=(*BG,230))
 d.text((32,10),'SIGNAL / EARTH',font=bs._font(15),fill=LIME)
 d.text((w-220,10),'MUSIC-DRIVEN FILM',font=bs._font(13),fill=WHITE)
 d.text((32,h-27),'CIPHER  /  KEVIN MACLEOD',font=bs._font(12),fill=WHITE)
 d.text((w-95,h-27),f'{idx+1:02d} / 64',font=bs._font(12),fill=LIME)
 # Real low/mid/high energy, tucked into the lower edge.
 for j,key in enumerate(['bass','mid','high']):
  v=cues['features'][key][frame];x=w//2+j*10
  d.rectangle((x,h-11-int(18*v),x+4,h-11),fill=LIME)
 return Image.alpha_composite(im.convert('RGBA'),layer).convert('RGB')
bs.overlay=overlay
print('Rendering',duration,'seconds with',len(edit['segments']),'shots',flush=True)
result=bs.render(cues,edit,OUT/'signal_earth.mp4',width=1280,height=720)
bs._write(OUT/'credits.json',{'music':'Cipher by Kevin MacLeod (incompetech.com)','music_source':'https://commons.wikimedia.org/wiki/File:Cipher_(ISRC_USUAN1100844).mp3','license':'https://creativecommons.org/licenses/by/3.0/','changes':'Excerpt, 0.3s ending fade; original video montage and graphics','excerpt_start':start,'excerpt_end':end,'footage':'NASA/JSC/Image Science and Analysis Laboratory/The Gateway to Astronaut Photography of Earth','footage_source':'https://svs.gsfc.nasa.gov/11474/'})
# Verify the encoded frame count independently and retain a contact sheet.
raw=bs._run(['-i',OUT/'signal_earth.mp4','-vf','scale=64:36','-an','-pix_fmt','gray','-f','rawvideo','-'])
actual=len(raw)//(64*36)
assert actual==cues['total_frames'],(actual,cues['total_frames'])
bs._write(OUT/'verification.json',{'decoded_frames':actual,'expected_frames':cues['total_frames'],'cut_count':len(edit['cut_frames']),'bpm_estimate':source['bpm'],'max_beat_quantization_ms':max(abs(b['frame']/30-b['time'])*1000 for b in cues['beats']),'scope':'Checks output frame count and rounding of detected music beats, not human perceptual beat accuracy.'})
sheet=Image.new('RGB',(1280,720))
for i,t in enumerate(np.linspace(.7,duration-.7,12)):
 raw=bs._run(['-ss',float(t),'-i',OUT/'signal_earth.mp4','-frames:v',1,'-vf','scale=320:240','-pix_fmt','rgb24','-f','rawvideo','-'])
 im=Image.frombytes('RGB',(320,240),raw);ImageDraw.Draw(im).text((8,215),f'{t:.1f}s',fill='white');sheet.paste(im,((i%4)*320,(i//4)*240))
sheet.save(OUT/'contact_sheet.jpg')
bs._run(['-ss',1,'-i',OUT/'signal_earth.mp4','-frames:v',1,OUT/'poster.jpg'])
print(result,flush=True)
