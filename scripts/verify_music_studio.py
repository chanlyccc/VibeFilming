"""Integration check against the running local server; real upload/analyze/render."""
import json,time,urllib.request
from pathlib import Path
BASE='http://127.0.0.1:8770';ROOT=Path(__file__).resolve().parents[1]
def request(path,data=None,headers=None):
    if isinstance(data,dict):data=json.dumps(data).encode();headers={'Content-Type':'application/json'}
    with urllib.request.urlopen(urllib.request.Request(BASE+path,data=data,headers=headers or {}),timeout=60) as r:return json.load(r)
def run(pid,op,**kwargs):
    jid=request('/api/run',{'id':pid,'operation':op,**kwargs})['job']
    deadline=time.time()+180
    while time.time()<deadline:
        result=request('/api/jobs/'+jid)
        if result['status']=='done':return result['result']
        if result['status']=='error':raise RuntimeError(result['error'])
        time.sleep(.5)
    raise TimeoutError(op)
pid=request('/api/project',{'demo':False})['id']
request(f'/api/upload/{pid}/audio',(ROOT/'outputs/beat_sync_demo/original_128bpm.wav').read_bytes(),{'X-Filename':'music.wav'})
request(f'/api/upload/{pid}/video',(ROOT/'outputs/beat_sync_demo/in_orbit.mp4').read_bytes(),{'X-Filename':'clip.mp4'})
c=run(pid,'analyze')['cues'];assert 125<c['bpm']<131
c=run(pid,'analyze',bpm=128,offset=.12)['cues'];assert c['method']=='supplied_bpm_and_offset'
plan=run(pid,'plan',title='TEST',density='balanced')['plan'];assert len(plan['sections'])==4
result=run(pid,'render',title='TEST',density='balanced',aspect='landscape')
with urllib.request.urlopen(urllib.request.Request(BASE+result['url'],headers={'Range':'bytes=0-99'})) as response:
    assert response.status==206 and len(response.read())==100
s=request('/api/project/'+pid);assert s['result'] and s['clip_count']==1
record={'upload_audio':True,'upload_video':True,'automatic_analysis':True,'bpm_calibration':True,'director_plan':True,'real_render':result,'range_requests':True,'project_persistence':True}
(ROOT/'outputs/music_studio/integration_check.json').write_text(json.dumps(record,indent=2))
print(json.dumps(record,indent=2))
