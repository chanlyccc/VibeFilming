"""Preview the actual VibeFilming Studio with the music capability attached.

Does not construct a paid LLM client. For normal chat use agentmain.py, whose
tool discovery now includes music_director and the music-direction skill.
"""
import argparse
import os
import shutil
import sys
import threading
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from film import music_agent as music
from film import workspace as ws
from film import studio
from film.beat_sync import _run

parser=argparse.ArgumentParser()
parser.add_argument('--port',type=int,default=8770)
args=parser.parse_args()
p=music.project(music.CASE_ID)
s=music.read(p/'project.json')
pid=s.get('workspace_id')
if not pid:
    m=ws.project_create('向光而行 · 音乐驱动视频案例',execution_mode='autonomous')
    pid=m['project_id']
    root=ws.project_dir(pid)
    video=root/'materials'/'reference_video'/'dance.mp4';video.parent.mkdir(parents=True,exist_ok=True)
    try:os.link(p/'source.mp4',video)
    except OSError:shutil.copyfile(p/'source.mp4',video)
    audio=root/'materials'/'reference_audio'/'reference.mp3';audio.parent.mkdir(parents=True,exist_ok=True)
    _run(['-i',p/'source.mp4','-vn','-c:a','libmp3lame','-b:a','192k',audio])
    def materials(m):
        m['materials']={'reference_video':[str(video)],'reference_audio':[str(audio)]}
    ws.update_manifest(pid,materials)
    music.bind_workspace(p,pid)
ws.set_active_project(pid)
music.sync_workspace(p)
server=studio.start_studio_server(None,port=args.port)
if not server:raise SystemExit('预览端口已被占用')
print('VibeFilming integrated Studio:',server['url'],flush=True)
print('Chat model is not connected in this preview; no paid calls are made.',flush=True)
threading.Event().wait()
