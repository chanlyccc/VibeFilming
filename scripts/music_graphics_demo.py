"""Original code-drawn films. Music from beat_sync_demo.py. No external video models."""
import sys,json,math,subprocess,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from film import beat_sync as bs
from PIL import Image,ImageDraw
OUT=Path(__file__).resolve().parents[1]/'outputs/beat_sync_demo'
c=json.loads((OUT/'in_orbit.cues.json').read_text());W,H=960,540
for style in ['pulse_field','type_in_motion']:
    with tempfile.TemporaryDirectory() as td:
        silent=Path(td)/'silent.mp4'
        proc=subprocess.Popen([bs.FFMPEG,'-y','-v','error','-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}','-r','30','-i','-','-an','-c:v','libx264','-crf','19','-pix_fmt','yuv420p',str(silent)],stdin=subprocess.PIPE)
        for f in range(c['total_frames']):
            t=f/30;beat=max(0,(t-.12)*128/60);i=int(beat);phase=beat-i;pulse=math.exp(-phase*7);group=min(3,i//8)
            bg=[(15,23,25),(25,22,38),(20,30,23),(31,21,23)][group]
            accent=[(208,246,125),(191,169,255),(104,226,203),(255,173,126)][group]
            im=Image.new('RGB',(W,H),bg);d=ImageDraw.Draw(im)
            if style=='pulse_field':
                for row in range(11):
                    for col in range(19):
                        x=col*54-6;y=row*54
                        dist=math.hypot(x-W/2,y-H/2)
                        r=2+9*max(0,math.sin(dist/75-t*4))+pulse*6
                        color=tuple(int(v*(.3+.7*max(0,math.cos(dist/160-t)))) for v in accent)
                        d.ellipse((x-r,y-r,x+r,y+r),fill=color)
                for k in range(5):
                    radius=45+k*42+phase*35
                    d.ellipse((W/2-radius,H/2-radius,W/2+radius,H/2+radius),outline=accent,width=2 if k%2 else 1)
                word=['FEEL','THE','PULSE','AGAIN'][group]
                font=bs._font(round(76+18*pulse));box=d.textbbox((0,0),word,font=font)
                d.rectangle((W/2-box[2]/2-18,H/2-42,W/2+box[2]/2+18,H/2+68),fill=bg)
                d.text((W/2-box[2]/2,H/2-45),word,font=font,fill=accent)
            else:
                word=['LISTEN.','MOVE.','HIT.','REPEAT.'][group]
                font=bs._font(round(100+20*pulse));box=d.textbbox((0,0),word,font=font)
                for j in range(4):
                    y=20+j*138
                    if j==i%4:
                        d.rectangle((0,y,W,y+135),fill=accent)
                        color=bg
                    else:color=tuple(int(v*.28) for v in accent)
                    x=(W-box[2])/2+(1 if j%2 else -1)*(1-pulse)*35
                    d.text((x,y-5),word,font=font,fill=color)
                d.rectangle((W-50,0,W,H),fill=bg)
                for j in range(32):
                    d.rectangle((W-37,10+j*16,W-17,20+j*16),fill=accent if j<=i else (50,52,49))
            d.text((25,18),'V/F   •   CODE / MUSIC STUDY',font=bs._font(12),fill=(230,235,225))
            d.text((25,H-30),f'{style.upper().replace("_"," ")}     {i+1:02d} / 32',font=bs._font(12),fill=(230,235,225))
            proc.stdin.write(im.tobytes())
        proc.stdin.close();proc.wait()
        if proc.returncode:raise RuntimeError('Render failed')
        bs._run(['-i',silent,'-i',c['audio'],'-map','0:v','-map','1:a','-c:v','copy','-c:a','aac','-b:a','256k','-movflags','+faststart',OUT/(style+'.mp4')])
        print(style,flush=True)
