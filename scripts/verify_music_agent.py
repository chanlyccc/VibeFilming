"""Exercise the real HTTP pipeline with a short local fixture; no model API."""
import argparse
import json
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from film.beat_sync import _run

parser=argparse.ArgumentParser()
parser.add_argument('--source',required=True)
parser.add_argument('--base',default='http://127.0.0.1:8770')
args=parser.parse_args()


def request(path,body=None):
    req=urllib.request.Request(args.base+path,data=json.dumps(body).encode() if body is not None else None,
        headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=15) as r:return json.load(r)


def run(pid,operation,**kwargs):
    request('/api/agent/run',{'id':pid,'operation':operation,**kwargs})
    deadline=time.monotonic()+180
    while time.monotonic()<deadline:
        s=request('/api/agent/project/'+pid)
        if s['status']!='running':
            if s['status']=='error':raise AssertionError(s['error'])
            return s
        time.sleep(.5)
    raise AssertionError('Agent job timed out')


with tempfile.TemporaryDirectory() as temp:
    source=Path(temp)/'fixture.mp4'
    _run(['-i',args.source,'-t',8,'-vf','scale=320:-2','-c:v','libx264','-preset','ultrafast','-c:a','aac',source])
    pid=request('/api/agent/project',{'title':'QA · 上传到导出的真实链路'})['id']
    req=urllib.request.Request(args.base+'/api/agent/upload/'+pid,data=source.read_bytes(),method='POST')
    with urllib.request.urlopen(req,timeout=30) as r:assert r.status==200
    s=run(pid,'agent',audio_start=0,duration=4,tail=0)
    assert s['status']=='needs_evidence' and s['plan'] is None
    shots=[x for x in s['library']['shots'] if x['end']-x['start']>=2]
    assert len(shots)>=2
    ev={'analysis_id':s['analysis_id'],'provenance':{'kind':'test_fixture','api_called':False},
        'interpretation':'测试时间映射，不作情绪质量结论',
        'sections':[{'start':0,'end':4,'label':'接口测试','basis':'测试夹具'}],
        'observations':[{'shot_id':x['id'],'summary':'测试夹具镜头','tags':[]} for x in shots[:2]],
        'segments':[{'start_frame':i*48,'end_frame':(i+1)*48,'source_start':x['start']+.02,
          'shot_id':x['id'],'response':'cut','reason':'验证保存计划的素材区间被实际使用'} for i,x in enumerate(shots[:2])]}
    run(pid,'evidence',evidence=ev)
    s=run(pid,'plan')
    saved_revision=s['plan']['revision']
    s=run(pid,'agent')
    assert s['preview'] and s['plan']['revision']==saved_revision
    s=run(pid,'render')
    assert s['validation']['frames']==96 and s['validation']['audio_correlation']>.97
    r=urllib.request.urlopen(urllib.request.Request(args.base+s['result'],headers={'Range':'bytes=0-99'}))
    assert r.status==206 and len(r.read())==100
    report={'project':pid,'upload':True,'new_audio_analysis':True,'stopped_without_vision_key':True,
            'import_checked_evidence':True,'saved_plan_used':True,'preview_then_final':True,
            'range_playback':True,'validation':s['validation']}
    out=Path('outputs/music_agent/qa');out.mkdir(exist_ok=True)
    (out/'http_report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False))
    print(json.dumps(report,indent=2,ensure_ascii=False))
