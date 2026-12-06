"""Offline timing invariants, including a non-frame-aligned musical clock."""
import tempfile
import unittest
from pathlib import Path

from film.beat_sync import plan


class BeatSyncTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.clip = Path(self.temp.name) / 'clip.mp4'
        self.clip.touch()
        self.cues = {'fps': 30, 'total_frames': 907,
                     'beats': [{'time': i * 60 / 127, 'frame': round(i * 60 / 127 * 30)}
                               for i in range(64)],
                     'features': {'bass': [.6] * 907}}

    def test_full_frame_coverage_and_no_cumulative_rounding(self):
        edit = plan(self.cues, [{'path': str(self.clip), 'start': 0, 'end': 40}])
        self.assertEqual(edit['segments'][0]['start_frame'], 0)
        self.assertEqual(edit['segments'][-1]['end_frame'], 907)
        self.assertEqual(sum(s['end_frame'] - s['start_frame'] for s in edit['segments']), 907)
        beat_frames = {b['frame'] for b in self.cues['beats']}
        self.assertTrue(set(edit['cut_frames']) <= beat_frames)
        for left, right in zip(edit['segments'], edit['segments'][1:]):
            self.assertEqual(left['end_frame'], right['start_frame'])

    def test_rejects_short_source_instead_of_freezing_or_looping(self):
        with self.assertRaises(ValueError):
            plan(self.cues, [{'path': str(self.clip), 'start': 0, 'end': .1}])

    def test_impact_alignment_uses_source_time_and_output_frame(self):
        cues = {'fps': 30, 'total_frames': 90,
                'beats': [{'frame': f} for f in [0, 15, 30, 45, 60, 75]],
                'features': {'bass': [.1] * 90}}
        edit = plan(cues, [{'path': str(self.clip), 'start': 0, 'end': 10, 'impact': 2}])
        for s in edit['segments']:
            impact = s['impact']
            mapped = (impact['source_time'] - s['source_start']) * 30 + s['start_frame']
            self.assertAlmostEqual(mapped, impact['target_frame'])


if __name__ == '__main__':
    unittest.main()
