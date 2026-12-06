import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from film import music_agent as a


class EvidenceFirstAgentTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.p=Path(self.temp.name)
        a.save(self.p/'project.json',{'analysis_id':'current','status':'idle','events':[],
            'settings':{'fps':24,'duration':4,'audio_duration':4,'audio_start':0}})
        a.save(self.p/'library.json',{'shots':[{'id':'s000','start':0,'end':3},{'id':'s001','start':3,'end':7}]})
        self.plan={'analysis_id':'current','segments':[
            {'start_frame':0,'end_frame':48,'shot_id':'s000','source_start':0,'response':'action',
             'reason':'可见接触对齐音乐事件','anchor':{'source_time':1,'target_frame':24,'label':'接触','basis':'逐帧观察'}},
            {'start_frame':48,'end_frame':96,'shot_id':'s001','source_start':3,'response':'hold','reason':'保留完整动作'}]}
        self.evidence={'analysis_id':'current','provenance':{'kind':'session_multimodal','api_called':False},
            'interpretation':'收拢到展开','sections':[{'start':0,'end':4,'label':'展开','basis':'画面姿态变化，情绪为解释'}],
            'observations':[{'shot_id':'s000','summary':'接触动作'},{'shot_id':'s001','summary':'转身'}],
            'segments':self.plan['segments']}

    def test_plan_before_evidence_is_blocked(self):
        with self.assertRaisesRegex(ValueError,'视觉分析'):a.make_plan(self.p)

    def test_stale_music_analysis_rejected(self):
        self.plan['analysis_id']='old'
        with self.assertRaisesRegex(ValueError,'改变'):a.validate_plan(self.p,self.plan)

    def test_hidden_source_cut_rejected(self):
        self.plan['segments'][0]['source_start']=2
        with self.assertRaisesRegex(ValueError,'跨原片切点'):a.validate_plan(self.p,self.plan)

    def test_timeline_gaps_and_anchor_drift_rejected(self):
        invalid=copy.deepcopy(self.plan);invalid['segments'][1]['start_frame']=49
        with self.assertRaisesRegex(ValueError,'连续覆盖'):a.validate_plan(self.p,invalid)
        invalid=copy.deepcopy(self.plan);invalid['segments'][0]['anchor']['target_frame']=30
        with self.assertRaisesRegex(ValueError,'超过一帧'):a.validate_plan(self.p,invalid)

    def test_unknown_footage_and_effects_rejected(self):
        self.plan['segments'][0]['effects']=['shake']
        with self.assertRaisesRegex(ValueError,'干净模式'):a.validate_plan(self.p,self.plan)

    def test_edit_invalidates_export_and_keeps_saved_plan(self):
        a.import_evidence(self.p,self.evidence)
        old=a.make_plan(self.p)
        a.update(self.p,result='old.mp4',preview='old-preview.mp4',preview_revision=old['revision'])
        edited=copy.deepcopy(old);edited['segments'][1]['source_start']=4
        new=a.store_plan(self.p,edited)
        self.assertNotEqual(old['revision'],new['revision'])
        self.assertIsNone(a.read(self.p/'project.json')['result'])
        self.assertEqual(a.read(self.p/'plan.json')['segments'][1]['source_start'],4)
        with self.assertRaisesRegex(ValueError,'低清预览'):a.render(self.p,'final')

    def test_mismatched_evidence_does_not_destroy_existing(self):
        a.import_evidence(self.p,self.evidence);a.make_plan(self.p)
        bad=copy.deepcopy(self.evidence);bad['analysis_id']='other-source'
        with self.assertRaisesRegex(ValueError,'不一致'):a.import_evidence(self.p,bad)
        self.assertTrue((self.p/'plan.json').exists())

    def test_no_key_agent_stops_instead_of_faking_semantics(self):
        a.save(self.p/'music.json',{'events':[]})
        with patch.dict('os.environ',{},clear=True),patch.object(a,'call_vision') as vision:
            a.execute(self.p,{'operation':'agent'})
            vision.assert_not_called()
        self.assertEqual(a.read(self.p/'project.json')['status'],'needs_evidence')
        self.assertFalse((self.p/'plan.json').exists())

    def test_project_path_validation(self):
        for x in ('../','../../config','/tmp','x'*12):
            with self.assertRaises(ValueError):a.project(x)

    def test_unobserved_shot_cannot_enter_edited_plan(self):
        a.import_evidence(self.p,self.evidence)
        ev=a.read(self.p/'evidence.json');ev['observations']=ev['observations'][:1];a.save(self.p/'evidence.json',ev)
        with self.assertRaisesRegex(ValueError,'视觉观察'):a.store_plan(self.p,self.plan)

    def test_generation_handoff_is_a_plan_not_a_paid_submission(self):
        request={'analysis_id':'current','shots':[
            {'start_frame':0,'end_frame':48,'source_kind':'generate','description':'人物从低头到展开','reason':'音乐转折'},
            {'start_frame':48,'end_frame':96,'source_kind':'code','description':'标题缓慢出现','reason':'结尾留白'}]}
        result=a.generation_requirements(self.p,request)
        self.assertEqual(result['planned_video_calls'],1)
        self.assertEqual(result['status'],'planned_not_submitted')

    def test_workspace_sync_preserves_remake_plan_and_budget(self):
        from film import workspace as ws
        from film import artifact_contracts
        root=self.p/'workspaces';root.mkdir()
        with patch.object(ws,'PROJECTS_ROOT',root):
            m=ws.project_create('音乐与复刻组合测试');pid=m['project_id'];p=ws.project_dir(pid)
            existing={'contract':artifact_contracts.DIRECTOR_PLAN,'segments':[{'id':'keep-this','duration':4}],'locked_layers':['original_cuts']}
            a.save(p/'director_plan.json',existing)
            a.import_evidence(self.p,self.evidence);a.make_plan(self.p)
            a.bind_workspace(self.p,pid)
            updated=a.read(p/'director_plan.json')
            self.assertEqual(updated['segments'],existing['segments'])
            self.assertEqual(updated['locked_layers'],['original_cuts'])
            self.assertEqual(ws.read_manifest(pid)['budget'],m['budget'])
            self.assertTrue((p/'reviews/music_direction/plan.json').exists())
            self.assertTrue((p/'canvas.html').exists())
            a.invalidate(self.p,'analysis');a.sync_workspace(self.p)
            self.assertFalse((p/'reviews/music_direction/plan.json').exists())
            self.assertIsNone(a.read(p/'director_plan.json')['music_direction']['plan_file'])

    def test_original_agent_discovers_music_without_losing_generation(self):
        from film.tools import _DECORATED_TOOLS
        from film.skill_registry import discover
        for name in ('music_director','gen_video_t2v','vlm_understand','music_analyze'):
            self.assertIn(name,_DECORATED_TOOLS)
        self.assertIn('music-direction',{x['name'] for x in discover(a.ROOT/'skills')})


if __name__=='__main__':unittest.main()
