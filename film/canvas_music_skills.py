"""Song-bound skill selections shared by the workflow canvas and the director."""
from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import quote

from . import input_analysis, skill_registry, studio_vf2, vf2_plan, workspace as ws
from .music_agent import save

REPO = Path(__file__).resolve().parents[1]
LIB = REPO / 'skills'
FRONTEND = REPO / 'frontends/studio_vf2'
SCENE = LIB / 'vf2-street-lyrics/assets/scene.js'
SELECTION = Path('production/music-skills/current.json')
# Use the agent's actual skill IDs; the canvas and the agent resolve the same instructions.
LABELS = {
    'vf2-street-lyrics':'街景招牌与穿字', 'vf2-kinetic-type':'共振字影与字腔开窗',
    'vf2-pulse-motion':'重音震动与动作卡点', 'vf2-match-cut':'开窗、折光与方向接镜',
    'vf2-locked-lyrics':'锁片逐词高亮', 'music-direction':'叙事重剪与纯音乐情绪',
    'vf2-mv-art-direction':'美术统筹与视觉锚点', 'vf2-mv-revision':'反馈改片与冲击力',
    'vf2-scene-compositing':'场内代码合成与转镜',
    'vf2-reference-fusion':'参考拆解与版本融合', 'vf2-rhythm-pads':'打击垫与版本对照',
}
MODES = {'glass':'街景入屏','dive':'人声俯冲','pass':'穿字揭景','echo':'共振字影'}


def catalog():
    found = {r['name']:r for r in skill_registry.discover(LIB)}
    return [{**found[key], 'label':label,
             'references':[p.relative_to(REPO).as_posix() for p in sorted((REPO/found[key]['path']).parent.glob('references/*'))
                           if p.is_file() and p.suffix in {'.md','.json'}],
             'guide':(REPO/found[key]['path']).read_text().split('\n---',1)[1].strip()}
            for key,label in LABELS.items()]


def _media(root, path, web):
    safe = studio_vf2.visible_file(root, path)
    return (studio_vf2.asset_url(root.name,safe) if web else quote(safe,safe='/')) if safe else None


def _context(root, web):
    analysis = vf2_plan.current_analysis(root.name,root)
    raw = (vf2_plan.read_plan(root).get('production') or {}) if (root/vf2_plan.PLAN_FILE).is_file() else {}
    plan = raw if raw.get('analysis_revision') == vf2_plan.fingerprint(analysis) else {}
    fps = plan.get('fps',24)
    sound = plan.get('soundtrack')
    tracks = analysis.get('audio',{}).get('tracks',[])
    if plan and not sound:
        raise ValueError('当前导演计划没有音乐主轨，请在工作台选择本曲并更新计划。')
    candidates = [t for t in tracks if (t['source_sha256']==sound['sha256'] and
                  t['source']['path']==sound['path'] if sound else t.get('role')=='soundtrack')]
    if len(candidates)!=1:
        raise ValueError('请在工作台指定一条成片音轨并完成声音分析。')
    track = candidates[0]
    if not sound:
        a,b=track['selected_range_s']
        sound=dict(path=track['source']['path'],sha256=track['source_sha256'],start_s=a,end_s=b,offset_frame=0)
    audio_end=vf2_plan._track_frame(sound['end_s'],sound,fps)
    lo=sound['offset_frame']
    hi=min(audio_end,plan.get('frames',audio_end))
    if hi<=lo:
        raise ValueError('当前画面时段与主轨没有交集。')
    delivery=studio_vf2._read(root/'delivery_manifest.json')
    files=delivery.get('files',{})
    timeline_path=studio_vf2.visible_file(root,files.get('timeline'),{'.json'})
    timeline=studio_vf2._read(root/timeline_path) if timeline_path and plan and delivery.get('revision')==plan.get('revision') else {}
    captions=(timeline.get('code2video') or {}).get('caption_intervals',plan.get('captions') or [])
    if not captions:
        captions=vf2_plan._captions([], 'candidates', track,sound,fps,hi,karaoke=True)
    beats=[]
    for e in track.get('events',[]):
        s=e['source_time_s']
        if e['kind'] in {'kick','snare','downbeat','beat','onset'} and sound['start_s']<=s<sound['end_s']:
            frame=vf2_plan._track_frame(s,sound,fps)
            if lo<=frame<hi:
                beats.append({'frame':frame,'id':e['id'],'kind':e['kind'],'status':e.get('status','candidate')})
    clips=[]
    def clip(a,b,title,words,level):
        start=max(lo,a-round(fps*.38));end=min(hi,b+round(fps*.32))
        if not lo<=a<b<=hi or start>=end:return
        confirmed=[{'text':w['text'],'frame':w['start_frame'],'status':w['status']} for w in words
                   if w.get('status') in {'provided','confirmed','cross_checked','verified'} and a<=w['start_frame']<b]
        clips.append(dict(start=start,end=end,pivot=a,text=title,words=confirmed,level=level))
    for c in captions:
        clip(max(lo,c['start_frame']),min(hi,c['end_frame']),c['text'],c.get('words',[]),
             'candidate' if c.get('source')=='lyrics_candidate' else 'line')
    for index,section in enumerate(track.get('sections') or [{'start_s':sound['start_s'],'end_s':sound['end_s']}],1):
        a=max(lo,vf2_plan._track_frame(section['start_s'],sound,fps))
        b=min(hi,vf2_plan._track_frame(section['end_s'],sound,fps))
        for pos in range(a,b,6*fps):
            clip(pos,min(pos+6*fps,b),f'音乐段 {index} · {(pos/fps):.1f} s',[],'instrumental')
    paths={'master':_media(root,files.get('video'),web) if timeline else None,
           'audio':_media(root,sound['path'],web),'prior':None}
    comparison_path=studio_vf2.visible_file(root,files.get('comparison_evidence'),{'.json'})
    compare=studio_vf2._read(root/comparison_path) if comparison_path else {}
    if timeline and compare.get('after')==timeline.get('id'):
        try:
            prior_root=ws.project_dir(compare.get('previous_project') or root.name)
            before_id=compare.get('before','')
            before_path=studio_vf2.visible_file(prior_root,f'composed/vf2-{before_id}.timeline.json',{'.json'})
            old=studio_vf2._read(prior_root/before_path) if before_path else {}
            if (old.get('frames'),old.get('fps'),old.get('soundtrack'))==(timeline.get('frames'),fps,sound):
                asset=studio_vf2.visible_file(prior_root,old.get('path'))
                if asset:
                    paths['prior']=('music-prior.mp4' if web else
                         (quote(asset) if root==prior_root else '../'+quote(prior_root.name)+'/'+quote(asset)))
                    paths['prior_file']=str(prior_root/asset)
        except (ValueError,OSError):
            pass
    basis={'sound':sound,'timeline':timeline.get('id'),'plan':plan.get('revision'),'fps':fps,
           'analysis':vf2_plan.fingerprint(analysis)}
    return dict(project=root.name,fps=fps,revision=vf2_plan.fingerprint(basis),sound=sound,
                timeline=timeline.get('id'),clips=clips,beats=beats,**paths)


def state(root, web=True):
    try:
        data=_context(root,web)
    except (ValueError,FileNotFoundError) as exc:
        return {'project':root.name,'clips':[],'beats':[],'reason':str(exc)}
    data.pop('prior_file',None)
    saved=studio_vf2._read(root/SELECTION)
    if saved.get('revision')==data['revision']:
        data['saved']=saved['selection']
    return data


def _selected(data, request):
    if request.get('revision')!=data.get('revision') or not data.get('revision'):
        raise ValueError('歌曲或剪辑已更新，请刷新技能面板重新选择。')
    ids=request.get('skills')
    if not isinstance(ids,list) or not ids or not all(isinstance(k,str) and k in LABELS for k in ids):
        raise ValueError('请选择有效技能。')
    def index(key,items):
        i=request.get(key)
        if type(i)!=int or not 0<=i<len(items):raise ValueError('所选乐句或词不在当前歌曲中。')
        return i
    cid=index('clip',data['clips']); c=data['clips'][cid]
    indices=request.get('words',[])
    if not isinstance(indices,list) or len(indices)>2 or any(type(i)!=int or not 0<=i<len(c['words']) for i in indices):
        raise ValueError('请选择本乐句内最多两个已确认词。')
    indices=sorted(set(indices))
    mode=request.get('mode')
    if mode not in MODES:raise ValueError('请选择可用的运镜。')
    street_mode=request.get('street_mode',mode if mode!='echo' else 'dive')
    if street_mode not in {'glass','dive','pass'}:
        raise ValueError('请选择街景运镜。')
    street='vf2-street-lyrics' in ids
    echo='vf2-kinetic-type' in ids
    if (street and not echo and mode=='echo') or (echo and not street and mode!='echo'):
        raise ValueError('当前试演效果与所选技能不对应。')
    signs=[c['words'][i] for i in indices]
    if not signs and c['level']!='instrumental':
        signs=[{'text':c['text'],'frame':c['pivot'],'status':c['level']}]
    beats=[e for e in data['beats'] if c['start']<=e['frame']<c['end']]
    selection=dict(skills=list(dict.fromkeys(ids)),clip=cid,words=indices,mode=mode,street_mode=mode if mode!='echo' else street_mode)
    cue=dict(start=c['start'],end=c['end'],pivot=c['pivot'],fps=data['fps'],signs=signs,beats=beats)
    return selection,cue


def prepare(root, request):
    with ws.project_operation_lock(root.name,'vf2'):
        data=_context(root,False)
        selection,cue=_selected(data,request)
        ident=vf2_plan.fingerprint([data['revision'],selection,SCENE.read_text()])[:16]
        folder=Path('production/music-skills')/ident
        dest=(root/folder).resolve()
        if not dest.is_relative_to(root) or not (root/SELECTION).resolve().is_relative_to(root):
            raise ValueError('制作单必须位于当前项目。')
        dest.mkdir(parents=True,exist_ok=True)
        methods={r['name']:r for r in catalog()}
        doc=dict(contract='vf2.music-skills/v1',project=root.name,revision=data['revision'],selection=selection,
                 methods=[methods[k]['path'] for k in selection['skills']],
                 method_references=[p for k in selection['skills'] for p in methods[k]['references']],soundtrack=data['sound'],parent=data['timeline'],
                 cue=cue,request=(folder/'selection.json').as_posix())
        if 'vf2-pulse-motion' in selection['skills'] and cue['beats']:
            anchor = min(cue['beats'], key=lambda e: (e['kind'] not in ('kick','snare','downbeat'),
                         abs(e['frame']-cue['pivot'])))
            doc['suggested_impacts']=[{'kind':'scan' if anchor['kind']=='snare' else 'rebound',
                                       'event':anchor['id'],'strength':.55}]
        if 'vf2-locked-lyrics' in selection['skills'] and data['timeline']:
            doc['lyric_review']={'action':'prepare','base_id':data['timeline']}
        if data['timeline']:
            doc['comparison']={'before':data['timeline'],'ranges':[{'start_frame':cue['start'],
                               'end_frame':cue['end']}],'locked_audio':True,
                               'locked_lyrics':'vf2-locked-lyrics' not in selection['skills']}
        if {'vf2-street-lyrics','vf2-kinetic-type'}.intersection(selection['skills']):
            modes=[]
            if 'vf2-street-lyrics' in selection['skills']:modes.append(selection['street_mode'])
            if 'vf2-kinetic-type' in selection['skills']:modes.append('echo')
            doc['shots']=[]
            for mode in modes:
                scene=folder/(mode+'.html')
                payload=json.dumps(cue,ensure_ascii=False).replace('<','\\u003c')
                html='<meta charset="utf-8"><canvas></canvas><script>'+SCENE.read_text()+f"""
let drawMusicFrame;
function vf2Init(spec) {{
 const canvas=document.querySelector('canvas');canvas.width=spec.width;canvas.height=spec.height;
 const cue={payload};
 drawMusicFrame=musicStreetScene(canvas,cue,{json.dumps(mode)});
}}
function vf2RenderFrame(index) {{return drawMusicFrame(index+{cue['start']});}}
</script>"""
                (root/scene).write_text(html)
                title=MODES[mode]
                doc['shots'].append(dict(id='music-'+mode+'-'+ident,title=title,reason='按所选乐句的音头与空间动线制作'+title,
                    end_s=cue['end']/cue['fps'],route='code2video',keep_audio=False,
                    code=dict(kind='canvas',renderer='canvas',scene=scene.as_posix(),title=title,variant=mode)))
        save(root/doc['request'],doc)
        save(root/SELECTION,doc)
        return doc


def page(root, web=True, *, data=None):
    data=dict(state(root,web) if data is None else data)
    data.update(library=catalog(),web=web)
    for skill in data['library']:
        skill['documents']=[{'title':Path(p).stem, 'text':(REPO/p).read_text()} for p in skill['references']]
    packed=json.dumps(data,ensure_ascii=False).replace('<','\\u003c')
    return (FRONTEND/'music-skills.html').read_text().replace('__VF2_SCENE__',SCENE.read_text()).replace('__VF2_DATA__',packed)


def write_offline_page(root):
    # The live graph can refresh every two seconds. Regenerate a portable panel on input changes.
    target=root/'music-skills.html'
    inputs=[root/name for name in ('manifest.json','analysis.json','director_plan.json','delivery_manifest.json',SELECTION)]
    inputs+=[FRONTEND/'music-skills.html',SCENE,Path(__file__),*LIB.glob('*/SKILL.md'),*LIB.glob('*/references/*.md'),*LIB.glob('*/references/*.json')]
    if target.exists() and all(not p.exists() or p.stat().st_mtime_ns<=target.stat().st_mtime_ns for p in inputs):
        return
    from tempfile import NamedTemporaryFile
    html=page(root,False)
    with NamedTemporaryFile(dir=root,suffix='.tmp',mode='w',encoding='utf-8',delete=False) as out:
        out.write(html)
    Path(out.name).replace(target)
