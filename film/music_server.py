"""Token-free music-first workspace. Run python -m film.music_server --port 8770."""
from __future__ import annotations
import argparse, json, math, mimetypes, re, threading, uuid
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, unquote
from . import beat_sync as bs
from .film_sdk import probe_video_duration
from . import music_agent
ROOT=Path(__file__).resolve().parents[1]
WEB=ROOT/'frontends/music_studio'
DATA=ROOT/'outputs/music_studio'
DEMO=ROOT/'outputs/beat_sync_demo'
SHOWCASE_MEDIA=ROOT/'outputs/interview_showcase/showcase-media'
JOBS={}
LOCK=threading.Lock()

def save(p,data):
    p.parent.mkdir(parents=True,exist_ok=True)
    temp=p.with_suffix('.tmp');temp.write_text(json.dumps(data,ensure_ascii=False,indent=2));temp.replace(p)

def project(pid):
    if not re.fullmatch(r'[a-f0-9]{12}',pid): raise ValueError('Invalid project')
    p=DATA/pid
    if not (p/'project.json').exists(): raise ValueError('Project not found')
    return p

def state(p): return json.loads((p/'project.json').read_text())

def arrange(cues, title, density):
    """Rule-based draft, not an LLM script or detected semantic song sections."""
    beats=cues['beats']; duration=cues['duration']; fps=cues['fps']
    ends=[0]+[beats[min(len(beats)-1,round(len(beats)*q))]['frame'] for q in [.25,.5,.75]]+[cues['total_frames']]
    ends=sorted(set(ends)); roles=['建立场景','积累动势','释放高潮','收束记忆']
    sections=[]
    for i,(a,b) in enumerate(zip(ends,ends[1:])):
        sections.append({'start':a/fps,'end':b/fps,'role':roles[i],
            'direction':['宽景交代主体，文字轻入；保留观看时间。','换角度推进主体动作，选择性强调鼓点。','优先将主体关键动作对齐强拍，文字和缩放辅助。','保留结果镜头，让标题有足够停留时间。'][i]})
    stride={'calm':4,'balanced':2,'intense':1}[density]
    cuts=[x['frame'] for i,x in enumerate(beats) if i%stride==0 and x['frame']>.32*fps and x['frame']<cues['total_frames']-.32*fps]
    cuts=sorted(set(cuts))
    return {'title':title,'method':'规则生成的编导草案，可人工修改；四段为编辑建议，并非自动识别的曲式。',
            'sections':sections,'cut_frames':cuts,'fps':fps,'total_frames':cues['total_frames']}

def execute(p,body):
    operation=body['operation'];s=state(p)
    if operation=='analyze':
        cues=bs.analyze(s['audio'],30,bpm=body.get('bpm'),offset=float(body.get('offset',0)))
        save(p/'cues.json',cues);s['analyzed']=True
        s.pop('result',None);save(p/'project.json',s)
        return {'cues':cues}
    if not (p/'cues.json').exists(): raise ValueError('请先分析音乐')
    cues=json.loads((p/'cues.json').read_text())
    title=str(body.get('title') or 'IN MOTION')[:60]
    density=body.get('density','balanced')
    if density not in ['calm','balanced','intense']:raise ValueError('Invalid density')
    draft=arrange(cues,title,density)
    if operation=='plan':
        save(p/'director_plan.json',draft)
        (p/'script.md').write_text('# '+title+'\n\n规则生成的音乐驱动剧本草案，非模型生成。\n\n'+'\n\n'.join(f"{x['start']:.2f}–{x['end']:.2f}s：{x['role']}。{x['direction']}" for x in draft['sections']))
        return {'plan':draft}
    if operation!='render':raise ValueError('Unknown operation')
    if not s['clips']:raise ValueError('请先上传视频素材')
    boundaries=[0]+draft['cut_frames']+[cues['total_frames']]
    segments=[]
    for i,(a,b) in enumerate(zip(boundaries,boundaries[1:])):
        clip=s['clips'][i%len(s['clips'])]
        length=(b-a)/30
        available=clip['end']-clip['start']
        if available<length:raise ValueError('素材不足以覆盖镜头，请上传更长素材或选择更密的剪辑节奏')
        start=clip['start']+((i*2.73)%max(.01,available-length))
        segments.append({'start_frame':a,'end_frame':b,'path':clip['path'],'source_start':start,'impact':None})
    edit={'version':1,'fps':30,'total_frames':cues['total_frames'],'title':title,'segments':segments,'cut_frames':draft['cut_frames']}
    name='render_'+uuid.uuid4().hex[:8]+'.mp4'
    portrait=body.get('aspect')=='portrait'
    result=bs.render(cues,edit,p/name,width=540 if portrait else 960,height=960 if portrait else 540)
    save(p/'director_plan.json',draft)
    s['result']=name;save(p/'project.json',s)
    return {'url':f'/media/{p.name}/{name}','frames':result['frames'],'cuts':result['cuts'],'duration':result['duration']}

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def send_json(self,value,status=200):
        b=json.dumps(value,ensure_ascii=False).encode();self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b)
    def do_GET(self):
        try:
            path=unquote(urlsplit(self.path).path)
            if music_agent.handle_get(self,path):return
            if path=='/api/demo':
                self.send_json({'cues':json.loads((DEMO/'in_orbit.cues.json').read_text()),'verification':json.loads((DEMO/'verification.json').read_text())});return
            if path.startswith('/api/jobs/'):
                with LOCK: value=dict(JOBS.get(path.split('/')[-1],{'status':'missing'}))
                self.send_json(value);return
            if path.startswith('/api/project/'):
                p=project(path.split('/')[-1]);s=state(p)
                response={'id':p.name,'audio_name':Path(s['audio']).name,'clip_count':len(s['clips']), 'audio_url':s.get('audio_url'), 'result':f'/media/{p.name}/{s["result"]}' if s.get('result') else None}
                if (p/'cues.json').exists():response['cues']=json.loads((p/'cues.json').read_text())
                self.send_json(response);return
            if path.startswith('/agent-media/'):
                parts=path.split('/');root=music_agent.project(parts[2]);rel='/'.join(parts[3:])
            elif path.startswith('/showcase-media/'):root=SHOWCASE_MEDIA;rel=path.removeprefix('/showcase-media/')
            elif path.startswith('/demo/'):root=DEMO; rel=path[6:]
            elif path.startswith('/media/'):
                parts=path.split('/');root=project(parts[2]);rel='/'.join(parts[3:])
            else:root=WEB;rel='director.html' if path in ('/','/music') else path.lstrip('/')
            file=(root/rel).resolve();file.relative_to(root.resolve())
            if not file.is_file():self.send_error(404);return
            size=file.stat().st_size;start=0;end=size-1;partial=False
            value=self.headers.get('Range')
            if value:
                match=re.fullmatch(r'bytes=(\d+)-(\d*)',value)
                if not match:self.send_error(416);return
                start=int(match[1]);end=min(end,int(match[2])) if match[2] else end
                if start>end:self.send_error(416);return
                partial=True
            self.send_response(206 if partial else 200)
            self.send_header('Content-Type',mimetypes.guess_type(str(file))[0] or 'application/octet-stream')
            self.send_header('Accept-Ranges','bytes');self.send_header('Content-Length',str(end-start+1))
            if partial:self.send_header('Content-Range',f'bytes {start}-{end}/{size}')
            self.end_headers()
            with file.open('rb') as f:
                f.seek(start);remaining=end-start+1
                while remaining:
                    b=f.read(min(65536,remaining));self.wfile.write(b);remaining-=len(b)
        except (ValueError,FileNotFoundError):self.send_error(404)
        except (BrokenPipeError,ConnectionResetError):pass
    def do_POST(self):
        try:
            origin=self.headers.get('Origin')
            if origin and urlsplit(origin).netloc!=self.headers.get('Host'):raise ValueError('Cross-origin requests are not allowed')
            length=int(self.headers.get('Content-Length',0))
            path=urlsplit(self.path).path
            if music_agent.handle_post(self,path,length):return
            if length<=0 or length>150*1024*1024:raise ValueError('文件大小须在 0–150 MB 内')
            if path.startswith('/api/upload/'):
                _,_,_,pid,kind=path.split('/')
                p=project(pid)
                if kind not in ['audio','video']:raise ValueError('Invalid media kind')
                with LOCK:
                    if any(v.get('project')==pid and v['status']=='running' for v in JOBS.values()):raise ValueError('请等待当前处理完成')
                suffix=Path(unquote(self.headers.get('X-Filename',''))).suffix.lower()
                if suffix not in (['.wav','.mp3','.m4a','.flac','.ogg'] if kind=='audio' else ['.mp4','.mov','.webm']):raise ValueError('不支持此格式')
                file=p/(kind+'_'+uuid.uuid4().hex[:8]+suffix)
                with file.open('wb') as f:
                    remaining=length
                    while remaining:
                        b=self.rfile.read(min(65536,remaining))
                        if not b:raise ValueError('Upload interrupted')
                        f.write(b);remaining-=len(b)
                s=state(p)
                if kind=='audio':
                    # Limit prototype length before feature extraction allocates memory.
                    from .film_sdk import probe_duration, has_audio_stream
                    duration=probe_duration(str(file))
                    if not has_audio_stream(str(file)) or duration<=0:
                        file.unlink();raise ValueError('文件中未检测到有效音轨')
                    if duration>180: file.unlink();raise ValueError('原型支持最长 3 分钟音乐，请先裁剪')
                    s['audio']=str(file);s['audio_url']=f'/media/{pid}/{file.name}';s.pop('result',None)
                    (p/'cues.json').unlink(missing_ok=True)
                else:s['clips'].append({'path':str(file),'start':0,'end':probe_video_duration(str(file))})
                save(p/'project.json',s);self.send_json({'name':file.name,'url':f'/media/{pid}/{file.name}','clip_count':len(s['clips'])});return
            if length>100000:raise ValueError('Request too large')
            body=json.loads(self.rfile.read(length))
            if path=='/api/project':
                pid=uuid.uuid4().hex[:12];p=DATA/pid
                demo=body.get('demo',False)
                s={'audio':str(DEMO/'original_128bpm.wav') if demo else '', 'audio_url':'/demo/original_128bpm.wav' if demo else None,'clips':[{'path':str(DEMO/'nasa_earth.mp4'),'start':22,'end':145}] if demo else []}
                save(p/'project.json',s)
                if demo:save(p/'cues.json',json.loads((DEMO/'in_orbit.cues.json').read_text()))
                self.send_json({'id':pid});return
            if path=='/api/run':
                p=project(body['id']);jid=uuid.uuid4().hex
                with LOCK:
                    if any(v['status']=='running' for v in JOBS.values()):raise ValueError('当前已有处理任务，请稍后重试')
                    JOBS[jid]={'status':'running','project':p.name}
                def work():
                    try:result={'status':'done','result':execute(p,body)}
                    except Exception as e:result={'status':'error','error':str(e)}
                    with LOCK:JOBS[jid].update(result)
                threading.Thread(target=work,daemon=True).start();self.send_json({'job':jid});return
            self.send_error(404)
        except Exception as e:self.send_json({'error':str(e)},400)

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--port',type=int,default=8770);args=parser.parse_args()
    server=ThreadingHTTPServer(('127.0.0.1',args.port),Handler)
    print(f'Music Studio: http://127.0.0.1:{args.port}',flush=True)
    server.serve_forever()
if __name__=='__main__':main()
