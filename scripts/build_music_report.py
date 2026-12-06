"""Build a portable, self-contained HTML report from an actual rendered revision.

Media is embedded locally: opening the report needs no server, token or network.
The preview and final validation must match the current saved plan.
"""
import argparse
import base64
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from film import music_agent as agent
from film.beat_sync import _run


def data_url(path, mime):
    return f'data:{mime};base64,' + base64.b64encode(path.read_bytes()).decode('ascii')


def build(project_id):
    p = agent.project(project_id)
    state = agent.snapshot(p)
    plan, validation = state['plan'], state['validation']
    if not plan or not validation or validation.get('revision') != plan['revision'] or not validation.get('passed'):
        raise ValueError('先完成当前计划的渲染与检查，再导出报告')
    if state.get('preview_revision') != plan['revision'] or validation.get('quality') != 'final':
        raise ValueError('预览、正式检查和计划须为同一版本')
    preview = p / Path(state['preview']).name
    if not preview.is_file():
        raise ValueError('此版本的预览文件不存在')
    audio = p / 'report-audio.mp3'
    _run(['-i', p/'music.wav', '-vn', '-c:a', 'libmp3lame', '-b:a', '192k', audio])
    features = state['music']['features']
    samples = features.get('rms') or features.get('bass') or []
    # Aggregate real feature samples; do not invent a decorative waveform.
    stride = max(1,len(samples)//240)
    feature_fps = state['music']['fps']
    energy = [{'time':i/feature_fps, 'end':min((i+stride)/feature_fps,state['music']['duration']),
               'value':max(samples[i:i+stride])}
              for i in range(0,len(samples),stride) if i/feature_fps < state['music']['duration']]
    payload = {k: state[k] for k in ('title','settings','plan','evidence','validation')}
    payload.update(energy=energy, energy_label='音频能量' if features.get('rms') else '低频能量',
                   shot_count=len(state['library']['shots']), media={
        'video':data_url(preview,'video/mp4'), 'audio':data_url(audio,'audio/mpeg'),
        'poster':data_url(p/'poster.jpg','image/jpeg')})
    web = agent.ROOT/'frontends/music_studio'
    html = (web/'report.html').read_text(encoding='utf8')
    html = html.replace('/* REPORT_CSS */',(web/'report.css').read_text(encoding='utf8'))
    html = html.replace('/* REPORT_JS */',(web/'report.js').read_text(encoding='utf8'))
    html = html.replace('__REPORT_DATA__',json.dumps(payload,ensure_ascii=False).replace('</','<\\/'))
    output = p/'music-explained.html'
    output.write_text(html,encoding='utf8')
    agent.save(p/'report.json',{'file':output.name,'revision':plan['revision'],
                              'video_kind':'preview','self_contained':True})
    print(json.dumps({'path':str(output),'bytes':output.stat().st_size,'revision':plan['revision']},ensure_ascii=False))
    return output


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--project',default=agent.CASE_ID)
    build(parser.parse_args().project)
