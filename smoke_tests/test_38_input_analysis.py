"""Pre-script input handoff, including real overlap of the two worker branches."""

from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier, Event, Thread
from types import SimpleNamespace
import json
import unittest
import wave
from unittest.mock import patch

from film import artifact_contracts, audio_analysis, input_analysis, tools
from film import workspace as ws


class ProjectInputAnalysisTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        projects = Path(temp.name) / "projects"
        projects.mkdir()
        self.addCleanup(patch.stopall)
        patch.object(ws, "PROJECTS_ROOT", projects).start()
        patch.object(audio_analysis, "local_lyrics_model", return_value=None).start()
        self.pid = ws.project_create("用音乐组织画面", execution_mode="autonomous")["project_id"]
        self.root = ws.project_dir(self.pid)
        self.handler = SimpleNamespace(
            _film_active_project=self.pid, _get_abs_path=lambda value: self.root / value,
        )

    def upload(self, name="score.wav"):
        path = self.root / "materials" / name
        path.write_bytes(name.encode())
        ws.update_manifest(self.pid, lambda m: m.setdefault("materials", {})
                           .setdefault("reference_audio", []).append(str(path)))
        return path

    def result(self):
        return json.loads((self.root / "analysis.json").read_text())

    def blocked(self):
        return tools._formal_script_write_block_reason(self.handler, {"path": "script.md"})

    @staticmethod
    def valid_track(path, options):
        return {"kind": options["kind"], "role": options["role"], "selected_range_s": [0., 2.],
                "lyrics": {"status": "not_applicable", "lines": []},
                "events": [], "sections": []}

    def test_parallel_tasks_join_before_publishing_and_unlocking_script(self):
        self.upload()
        barrier = Barrier(2)

        def visual(*_args):
            barrier.wait(timeout=5)
            self.assertFalse((self.root / "analysis.json").exists())
            return {"status": "ready", "images": "verified visual facts"}

        def audio(path, options):
            barrier.wait(timeout=5)
            self.assertIn("analyze_project_inputs", self.blocked())
            return self.valid_track(path, options)

        self.assertIn("analyze_project_inputs", self.blocked())
        with patch.object(input_analysis, "_visual_branch", side_effect=visual), \
                patch.object(audio_analysis, "analyze_track", side_effect=audio):
            tool = tools._DECORATED_TOOLS["analyze_project_inputs"]
            response = tool(self.handler, {})
        result = self.result()
        self.assertEqual("ready", response["status"])
        self.assertEqual(artifact_contracts.INPUT_ANALYSIS, result["contract"])
        self.assertEqual("verified visual facts", result["visual"]["images"])
        self.assertEqual("", self.blocked())

    def test_audio_replacement_blocks_script_and_keeps_visual_cache(self):
        track = self.upload()
        with patch.object(input_analysis, "_visual_branch", return_value={"status": "ready"}) as visual, \
                patch.object(audio_analysis, "analyze_track", side_effect=self.valid_track) as audio:
            input_analysis.analyze(self.pid, self.handler, {
                "audio": [{"path": str(track), "kind": "with_lyrics",
                           "lyrics": [{"text": "Verified line"}]}],
            })
            input_analysis.analyze(self.pid, self.handler, {})
            self.assertEqual(1, audio.call_count)
            track.write_bytes(b"entirely different track")
            self.assertIn("已过期", self.blocked())
            input_analysis.analyze(self.pid, self.handler, {})
            self.assertEqual(2, audio.call_count)
            self.assertEqual(1, visual.call_count)
        self.assertEqual([], self.result()["audio_inputs"][0]["options"]["lyrics"])
        self.assertEqual("", self.blocked())

    def test_partial_failure_is_saved_and_ready_track_reused(self):
        self.upload()
        with patch.object(audio_analysis, "analyze_track", side_effect=self.valid_track) as audio, \
                patch.object(input_analysis, "_visual_branch", side_effect=[
                    RuntimeError("visual provider failed"), {"status": "ready"},
                ]):
            result = input_analysis.analyze(self.pid, self.handler, {})
            self.assertEqual("failed", result["status"])
            self.assertEqual("ready", result["audio"]["status"])
            self.assertIn("analyze_project_inputs", self.blocked())
            result = input_analysis.analyze(self.pid, self.handler, {})
            self.assertEqual("ready", result["status"])
            self.assertEqual(1, audio.call_count)

    def test_material_change_during_parallel_run_does_not_publish_stale_result(self):
        track = self.upload()
        inside = Event()
        changed = Event()

        def audio(path, options):
            inside.set()
            if not changed.wait(timeout=5):
                raise AssertionError("modification did not run")
            return self.valid_track(path, options)

        def modify():
            if inside.wait(timeout=5):
                track.write_bytes(b"the source was replaced")
            changed.set()

        worker = Thread(target=modify)
        worker.start()
        try:
            with patch.object(audio_analysis, "analyze_track", side_effect=audio):
                with self.assertRaisesRegex(RuntimeError, "项目素材发生变化"):
                    input_analysis.analyze(self.pid, self.handler, {})
        finally:
            worker.join(timeout=5)
        self.assertFalse((self.root / "analysis.json").exists())
        self.assertIn("已过期", self.blocked())

    def test_provided_lyrics_keep_unverified_and_untimed_rows_distinct(self):
        audio = self.upload()
        lines = [{"text": "One", "start_s": .1, "end_s": 1.2}, {"text": "Two"}]
        with patch.object(audio_analysis, "transcribe_local") as transcribe:
            result = audio_analysis._lyrics(audio, {"kind": "auto", "lyrics": lines}, 2)
        transcribe.assert_not_called()
        self.assertEqual("provided", result["status"])
        self.assertEqual(["provided", "untimed"], [row["timing"] for row in result["lines"]])

    def test_transcribed_words_are_candidates_and_stay_inside_their_line(self):
        audio = self.upload()
        response = {"language": "en", "segments": [{
            "start": .4, "end": .9, "text": "Bring light", "avg_logprob": -.2, "no_speech_prob": .1,
            "words": [{"text": "Bring", "start_s": .3, "end_s": .6},
                      {"text": "light", "start_s": .55, "end_s": 1.1}],
        }]}
        with patch.object(audio_analysis, "local_lyrics_model", return_value=audio), \
                patch.object(audio_analysis, "transcribe_local", return_value=response) as transcribe:
            lyrics = audio_analysis._lyrics(audio, {"kind": "auto", "lyrics": []}, 2)
        self.assertTrue(transcribe.call_args.kwargs["word_timestamps"])
        self.assertEqual("candidate", lyrics["lines"][0]["timing"])
        self.assertEqual([(.4, .6), (.6, .9)],
                         [(word["start_s"], word["end_s"]) for word in lyrics["lines"][0]["words"]])

    def test_supplied_alignment_keeps_punctuation_and_rejects_ambiguous_repeats(self):
        observed = {"status": "candidate", "lines": [{"words": [
            {"text": "go", "start_s": .2, "end_s": .4},
            {"text": "go", "start_s": .8, "end_s": 1.0},
            {"text": "回", "start_s": 1.2, "end_s": 1.4},
            {"text": "家", "start_s": 1.4, "end_s": 1.6},
        ]}]}
        path = self.upload()
        options = {"kind": "with_lyrics", "align_lyrics": True, "lyrics": [
            {"text": "Go!"}, {"text": "回家。", "start_s": 1.1, "end_s": 1.8},
        ], "stems": {"vocals": {"path": path, "offset_s": -.125}}}
        with patch.object(audio_analysis, "_recognize_lyrics", return_value=observed) as recognize:
            result = audio_analysis._lyrics(path, options, 2)
            recognize.assert_called_once_with(path, 2, -.125)
        self.assertEqual(1, result["alignment"]["matched_lines"])
        self.assertEqual({"text": "Go!", "timing": "untimed"}, result["lines"][0])
        line = result["lines"][1]
        self.assertEqual(("回家。", 1.1, 1.8, "provided", "candidate"),
                         tuple(line[key] for key in ("text", "start_s", "end_s", "timing", "word_timing")))
        self.assertEqual(["回", "家。"], [word["text"] for word in line["words"]])

    def test_drum_channels_and_meter_use_the_main_track_time(self):
        import numpy as np

        source, stem = self.upload(), self.upload("drums.wav")
        rate = 22050
        drum = np.zeros(rate * 3)
        t = np.arange(round(rate * .11)) / rate
        for start, frequency in ((.35, 70), (.85, 1300), (1.35, 7200)):
            offset = round(start * rate)
            drum[offset:offset + len(t)] = .7 * np.sin(2 * np.pi * frequency * t) * np.exp(-33 * t)
        for path, pcm in ((source, np.zeros_like(drum)), (stem, drum)):
            with wave.open(str(path), "wb") as writer:
                writer.setparams((1, 2, rate, 0, "NONE", "not compressed"))
                writer.writeframes((pcm * 32767).astype("<i2").tobytes())
        result = input_analysis.analyze(self.pid, self.handler, {"audio": [
            {"path": str(source), "role": "soundtrack", "kind": "instrumental",
             "stems": {"drums": {"path": str(stem), "offset_s": .1}},
             "beats_s": [.1, .6, 1.1, 1.6, 2.1, 2.6], "meter": {"beats_per_bar": 4, "first_downbeat_s": .11}},
            {"path": str(stem), "kind": "instrumental"},
        ]})
        track = next(track for track in result["audio"]["tracks"] if track["role"] == "soundtrack")
        self.assertEqual([.1, 2.1], [event["source_time_s"] for event in track["events"]
                                    if event["kind"] == "downbeat"])
        drums = [event for event in track["events"] if event.get("source") == "drum_stem"]
        self.assertEqual(["kick", "snare", "hat"], [event["kind"] for event in drums])
        for event, expected in zip(drums, (.45, .95, 1.45)):
            self.assertAlmostEqual(expected, event["source_time_s"], delta=.02)
            self.assertEqual("candidate", event["status"])

    def test_no_audio_legacy_project_can_write_and_use_analysis_tool(self):
        self.assertEqual("", self.blocked())
        result = input_analysis.analyze(self.pid, self.handler, {})
        self.assertEqual("ready", result["status"])
        self.assertEqual("not_applicable", result["audio"]["status"])
        self.assertEqual("", self.blocked())

    def test_unregistered_audio_override_rejected_before_workers_start(self):
        with patch.object(audio_analysis, "analyze_track") as audio:
            with self.assertRaisesRegex(ValueError, "已登记"):
                input_analysis.analyze(self.pid, self.handler, {
                    "audio": [{"path": "/unregistered.wav", "kind": "instrumental"}],
                })
        audio.assert_not_called()


if __name__ == "__main__":
    unittest.main()
