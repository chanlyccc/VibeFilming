"""Reproduce the supplied case using recorded, session-reviewed visual evidence.

No API invocation is claimed. Source media is deliberately not bundled.
"""
import argparse
import json
import os
import shutil
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from film import music_agent as agent


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--source',required=True)
    parser.add_argument('--prepare-only',action='store_true')
    parser.add_argument('--render',action='store_true')
    args=parser.parse_args()
    p=agent.DATA/agent.CASE_ID
    p.mkdir(parents=True,exist_ok=True)
    source=Path(args.source).resolve(strict=True)
    if not (p/'project.json').exists():
        agent.save(p/'project.json',{'id':p.name,'title':'向光而行','source':'source.mp4',
            'source_url':agent.url(p,'source.mp4'),'source_duration':220.02,'events':[],'status':'idle','stage':'source'})
    if not (p/'source.mp4').exists():
        try: os.link(source,p/'source.mp4')
        except OSError: shutil.copyfile(source,p/'source.mp4')
    if not (p/'library.json').exists():
        agent.inspect_media(p,{'audio_start':29.7,'duration':30,'tail':.6})
    if args.prepare_only:
        print('Prepared',p,flush=True)
        return
    state=agent.read(p/'project.json')
    library=agent.read(p/'library.json')['shots']
    # This is a documented directing decision, not a rule inferred from energy.
    frames=[0,100,195,247,301,373,426,484,553,612,720]
    sources=[107.375,94.8333333333,127.9583333333,4.5,12.5,112.6666666667,1.2916666667,34.8333333333,156.7916666667,198]
    descriptions=[
        ('镜面间的远景，人物弯身，空间距离明显',['远景','镜面','收拢'],'先建立人物与镜面的距离，保留弯身姿态，让失落与负担有停留时间。'),
        ('人物对着镜面，手贴近胸口，前后两个人像实为倒影',['近景','倒影','自我对照'],'歌词谈到背负之物，切入胸前的手与自我对照；比没有主体的手部细节更具体。'),
        ('低头后抬起身体，双臂由收拢逐渐张开',['中景','展开','转折'],'在不愿屈服的乐句处进入抬头动作，以身体展开回应打击声。'),
        ('夕阳中的侧面全身舞蹈，手臂向外，红带延续运动',['全景','舞蹈','延展'],'延续上一镜展开的姿态，以全身景别释放空间，不在每个拍点打断。'),
        ('身体侧向伸展，手臂牵动红色织带',['中景','红带','伸展'],'下一乐句进入侧面伸展，红带连贯运动承接动作方向。'),
        ('手部与红带的近景，背景是夕阳水面',['特写','手','红带'],'将流逝的意象落到手和织带上，以细节停顿调节节奏。'),
        ('脚踩入浅水，水花向两侧扩散',['特写','踏水','接触'],'镜头保持连续，把第二次踏水接触对齐选定起音，而不是添加屏幕震动。'),
        ('从屈膝蓄力到向上跃起，再回落到浅水',['全景','跃起','释放'],'让腾空平台中点回应重音；起跳前保留准备，镜头结束推迟以留住落地。'),
        ('人物张开双臂旋转，红带随身体转动',['中景','旋转','延续'],'完整落地之后再切入旋转，以身体动势延续释放；此切点优先动作完整性。'),
        ('人物与树在开阔的水面中，日落转为柔和暮色',['远景','暮色','收束'],'最后一句回到宽景，以空间和倒影收尾，音乐短淡出后留 0.6 秒画面。'),
    ]
    anchors={
        2:{'source_time':128.75,'target_frame':214,'label':'双臂达到展开姿态','basis':'本会话查看 127.92–130.62 秒连续抽帧；展开是区间，非瞬间','uncertainty_seconds':.12},
        6:{'source_time':2.25,'target_frame':449,'label':'脚接触浅水','basis':'本会话检查踏水连续帧；以可见接触附近作为候选','uncertainty_seconds':.08},
        7:{'source_time':36.375,'target_frame':521,'label':'腾空平台中点','basis':'本会话复查 36.0–36.917 秒，每 1/12 秒抽帧；最高位置约 36.25–36.50 秒','uncertainty_seconds':.125},
    }
    observations=[];segments=[]
    for i,(t,(description,tags,reason)) in enumerate(zip(sources,descriptions)):
        shot=next(x for x in library if x['start']-.001<=t<x['end'])
        observations.append({'shot_id':shot['id'],'summary':description,'tags':tags,
                             'basis':'当前会话查看原片分镜拼图；动作镜头另看连续抽帧'})
        segments.append({'start_frame':frames[i],'end_frame':frames[i+1],'shot_id':shot['id'],
            'source_start':t,'response':'action' if i in anchors else ('hold' if i in (3,8,9) else 'cut'),
            'reason':reason,'anchor':anchors.get(i),'effects':[]})
    evidence={'analysis_id':state['analysis_id'],
        'provenance':{'kind':'session_multimodal','label':'当前 Codex 会话观察抽帧 + 本地音频特征与转写',
            'api_called':False,'limitations':'未进行独立远程 API 调用；歌词有转写不确定性，情绪为编导解释。'},
        'interpretation':'承受与自我对照 → 抬头、不愿屈服 → 身体释放 → 留白收束',
        'sections':[
            {'start':0,'end':8.125,'label':'承受 / 自我对照','basis':'本地转写出现失落、负担等语义；镜面和胸前的手用于自我对照。'},
            {'start':8.125,'end':17.75,'label':'抬头 / 不愿屈服','basis':'转写中可辨认的不愿屈服语义；以展开手臂和伸展回应，响度不单独决定情绪。'},
            {'start':17.75,'end':25.5,'label':'行动 / 释放','basis':'直面时间的歌词解释，结合选定打击声；脚接触水、腾空和旋转承接情绪。'},
            {'start':25.5,'end':30,'label':'收束 / 留白','basis':'保留最后一句；原音乐 59.1 秒处结束，末尾 0.6 秒安静画面为剪辑设计。'}],
        'observations':observations,'segments':segments,
        'reviewed_music_events':[
            {'time':8.9228,'source_time':38.6228,'kind':'HPSS 打击声起音候选','use':'双臂展开'},
            {'time':18.7332,'source_time':48.4332,'kind':'HPSS 打击声起音候选','use':'踏水'},
            {'time':21.7054,'source_time':51.4054,'kind':'HPSS 打击声起音候选','use':'腾空平台中点'}]}
    transcript=agent.ROOT/'outputs/user_music_clean/focused_transcript.json'
    if transcript.exists():shutil.copyfile(transcript,p/'transcript.json')
    agent.import_evidence(p,evidence)
    agent.make_plan(p)
    for name in ('arms.jpg','water.jpg','apex_review.jpg'):
        original=agent.ROOT/'outputs/user_music_clean'/name
        if original.exists():shutil.copyfile(original,p/name)
    if args.render:
        agent.render(p,'preview')
        agent.render(p,'final')
    print('Case ready:',p,flush=True)


if __name__=='__main__':main()
