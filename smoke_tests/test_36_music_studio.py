import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from film import music_server as ms

class MusicStudioTest(unittest.TestCase):
    def setUp(self):
        self.cues={'fps':30,'duration':15.12,'total_frames':454,
                   'beats':[{'frame':round((.12+i*60/128)*30),'time':.12+i*60/128} for i in range(32)]}
    def test_density_changes_cuts_without_changing_clock(self):
        a=ms.arrange(self.cues,'A','calm');b=ms.arrange(self.cues,'A','intense')
        self.assertLess(len(a['cut_frames']),len(b['cut_frames']))
        self.assertEqual(a['total_frames'],b['total_frames'])
        beats={b['frame'] for b in self.cues['beats']}
        self.assertTrue(set(b['cut_frames'])<=beats)
    def test_sections_cover_audio_and_are_contiguous(self):
        sections=ms.arrange(self.cues,'A','balanced')['sections']
        self.assertEqual(sections[0]['start'],0)
        self.assertAlmostEqual(sections[-1]['end'],454/30)
        for a,b in zip(sections,sections[1:]):self.assertEqual(a['end'],b['start'])
    def test_path_traversal_rejected(self):
        for pid in ['../','../../config','/tmp','x'*12]:
            with self.assertRaises(ValueError):ms.project(pid)
    def test_plan_persists_script_and_director_plan(self):
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp);ms.save(p/'project.json',{'clips':[]});ms.save(p/'cues.json',self.cues)
            result=ms.execute(p,{'operation':'plan','title':'Demo','density':'calm'})
            self.assertIn('plan',result)
            self.assertIn('Demo',(p/'script.md').read_text())
            self.assertEqual(json.loads((p/'director_plan.json').read_text())['title'],'Demo')
    def test_render_missing_material_is_actionable(self):
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp);ms.save(p/'project.json',{'clips':[]});ms.save(p/'cues.json',self.cues)
            with self.assertRaisesRegex(ValueError,'上传视频'):
                ms.execute(p,{'operation':'render'})
if __name__=='__main__':unittest.main()
