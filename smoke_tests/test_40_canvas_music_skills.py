"""The saved recipe must match the selected preview and use only this revision's words."""
from unittest import TestCase
from film import canvas_music_skills as music


class MusicSelectionTests(TestCase):
    def setUp(self):
        self.data = {'revision':'new-audio', 'fps':30, 'beats':[
            {'id':'kick-9','frame':110},{'id':'kick-13','frame':160}],
            'clips':[{'start':100,'end':160,'pivot':111,'text':'城市灯光','level':'line',
                      'words':[{'text':'灯光','frame':133,'status':'provided'}]}]}
        self.request = {'revision':'new-audio','clip':0,'words':[0],
                        'skills':['vf2-street-lyrics','vf2-kinetic-type'],'mode':'echo','street_mode':'pass'}

    def test_two_visual_skills_preserve_the_selected_street_camera(self):
        selected,cue = music._selected(self.data,self.request)
        self.assertEqual('pass', selected['street_mode'])
        self.assertEqual([133], [w['frame'] for w in cue['signs']])
        self.assertEqual(['kick-9'], [b['id'] for b in cue['beats']])
        for skill,mode in [('vf2-kinetic-type','pass'),('vf2-street-lyrics','echo')]:
            with self.assertRaises(ValueError):
                music._selected(self.data,dict(self.request,skills=[skill],mode=mode))

    def test_no_word_evidence_and_changed_song(self):
        self.data['clips'][0].update(words=[],level='instrumental')
        _,cue = music._selected(self.data,dict(self.request,words=[]))
        self.assertFalse(cue['signs'])
        for changed in [{'revision':'old-audio'}, {'words':[0]}]:
            with self.assertRaises(ValueError):
                music._selected(self.data,dict(self.request,**changed))
