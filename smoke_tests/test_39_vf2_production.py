"""End-to-end frame contracts and recovery for the VF 2.0 tool path."""
from pathlib import Path
from io import BytesIO
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from zipfile import ZipFile
import json
import unittest

from film import beat_sync, code2video, film_sdk, input_analysis, studio, studio_vf2, tools, vf2_execution, vf2_plan, workspace as ws


class VF2ProductionTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        roots = Path(temp.name)
        projects = patch.object(ws, "PROJECTS_ROOT", roots)
        projects.start()
        self.addCleanup(projects.stop)
        self.pid = ws.project_create("VF 2.0 pipeline", project_id="vf2-test",
                                     execution_mode="autonomous")["project_id"]
        self.root = ws.project_dir(self.pid)
        self.handler = SimpleNamespace(_film_active_project=self.pid, code_stop_signal=[])
        input_analysis.analyze(self.pid, self.handler, {})
        self.script = self.root / "script.md"
        self.script.write_text("# Final\nA product card follows a source shot.", encoding="utf-8")

    def cut(self, source):
        return {"width": 320, "height": 180, "fps": 24, "shots": [
            {"id": "asset", "end_s": .5, "reason": "use source image",
             "source": source.relative_to(self.root).as_posix()},
            {"id": "card", "end_s": 1, "reason": "precise title motion",
             "visual_kind": "graphic", "code": {"kind": "pulse", "title": "A title"}},
        ], "captions": [{"text": "One subtitle", "start_s": .5, "end_s": .875}]}

    def make_source(self):
        path = self.root / "materials" / "native.mp4"
        beat_sync._run(["-f", "lavfi", "-i", "color=c=blue:s=320x180:r=24",
                        "-f", "lavfi", "-i", "sine=frequency=420:sample_rate=48000",
                        "-t", "0.5",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", path])
        return path

    def test_renders_mixed_routes_and_reuses_shots_when_caption_changes(self):
        import numpy as np

        spec = self.cut(self.make_source())
        plan = tools._vf2_plan(self.handler, {"plan": spec})
        self.assertEqual(["reuse", "code2video"], [shot["route"] for shot in plan["shots"]])
        first = tools._vf2_render_shot(self.handler, {"id": "asset"})
        card = tools._vf2_render_shot(self.handler, {"id": "card"})
        final = tools._vf2_compose(self.handler, {})
        self.assertEqual((24, [12], True), (final["frames"], final["cut_frames"], final["has_audio"]))
        self.assertEqual((12, 21), tuple(final["code2video"]["caption_intervals"][0][key]
                                         for key in ("start_frame", "end_frame")))
        raw = beat_sync._run(["-i", final["video"], "-an", "-vf",
                              "select=eq(n\\,11)+eq(n\\,12)+eq(n\\,20)+eq(n\\,21)",
                              "-fps_mode", "passthrough", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"])
        frames = np.frombuffer(raw, dtype=np.uint8).reshape(4, 180, 320, 3)
        light_pixels = (frames[:, 149:166, 80:240].min(axis=-1) > 190).sum(axis=(1, 2))
        self.assertEqual([False, True, True, False], (light_pixels > 10).tolist())
        tools._vf2_review(self.handler, {"id": final["id"], "passed": True, "findings": "test review"})
        spec["captions"][0]["text"] = "Edited subtitle"
        tools._vf2_plan(self.handler, {"plan": spec})
        status = json.loads((self.root / "delivery_manifest.json").read_text())["status"]
        self.assertEqual("partial", status)
        updated = tools._vf2_compose(self.handler, {})
        self.assertNotEqual(final["id"], updated["id"])
        self.assertEqual([first["path"], card["path"]],
                         [shot["actual_asset"] for shot in updated["shots"]])

    def test_workbench_media_export_follows_current_revision(self):
        spec = self.cut(self.make_source())
        tools._vf2_plan(self.handler, {"plan": spec})
        tools._vf2_render_shot(self.handler, {"id": "asset"})
        state = studio_vf2.snapshot(self.pid, sample=False)
        self.assertEqual(["done", "pending"], [row["status"] for row in state["plan"]["shots"]])
        tools._vf2_render_shot(self.handler, {"id": "card"})
        final = tools._vf2_compose(self.handler, {})
        tools._vf2_review(self.handler, {"id": final["id"], "passed": True, "findings": "Workstation review"})
        state = studio_vf2.snapshot(self.pid, sample=False)
        self.assertEqual("passed", state["film"]["status"])
        self.assertEqual(2, state["plan"]["ready"])
        wave = studio_vf2.waveform(self.pid, state)
        self.assertEqual((0, 24), (wave["start_frame"], wave["end_frame"]))
        self.assertGreater(max(wave["peaks"]), 0.03)
        self.assertLessEqual(len(wave["peaks"]), 1152)

        def asset(relative, range_header=None, head=False):
            handler = studio.StudioHandler.__new__(studio.StudioHandler)
            handler.headers = {"Range": range_header} if range_header else {}
            handler.wfile = BytesIO()
            headers, status = {}, []
            handler.send_response = status.append
            handler.send_header = headers.__setitem__
            handler.end_headers = lambda: None
            handler._serve_workbench_asset(studio_vf2.asset_url(self.pid, relative), head=head)
            return status[0], headers, handler.wfile.getvalue()

        media = state["film"]["media"]
        real = Path(final["video"]).read_bytes()
        status, headers, content = asset(media, "bytes=4-7")
        self.assertEqual((206, "video/mp4", "4", real[4:8]),
                         (status, headers["Content-Type"], headers["Content-Length"], content))
        status, headers, content = asset(media, head=True)
        self.assertEqual((200, str(len(real)), b""), (status, headers["Content-Length"], content))
        self.assertEqual(416, asset(media, "bytes=999999999-")[0])
        self.assertEqual(404, asset("../manifest.json")[0])
        status, _, body = asset("offline.zip")
        self.assertEqual(200, status)
        with ZipFile(BytesIO(body)) as archive:
            self.assertIn('src="project/' + media + '"', archive.read("index.html").decode())
            self.assertEqual(real, archive.read("project/" + media))
            self.assertIn("00:00:00,500 --> 00:00:00,875", archive.read("captions.srt").decode())
            self.assertIn("architecture.html", archive.namelist())

        spec["shots"][1]["code"]["title"] = "A replacement title"
        tools._vf2_plan(self.handler, {"plan": spec})
        tools._vf2_render_shot(self.handler, {"id": "asset"})
        stale = studio_vf2.snapshot(self.pid, sample=False)
        self.assertEqual(("stale", 1), (stale["film"]["status"], stale["plan"]["ready"]))
        self.assertEqual(409, asset("offline.zip")[0])
        self.assertEqual(404, asset("captions.srt")[0])

    def test_provider_resume_never_resubmits_a_pending_task(self):
        src = self.make_source()
        spec = {"width": 320, "height": 180, "shots": [
            {"id": "remote", "end_s": .4, "reason": "photorealism",
             "visual_kind": "natural", "prompt": "A paper boat resting beside a window."}
        ]}
        tools._vf2_plan(self.handler, {"plan": spec})
        with patch.object(tools, "_gen_video_t2v", return_value={
            "task_id": "one-cloud-task", "model": "mock-model", "output_format": "mp4",
        }) as submit, patch.object(tools, "_query_video_task", side_effect=[
            {"status": "running"}, {"status": "succeeded", "path": str(src)}
        ]) as query:
            self.assertEqual("submitted", tools._vf2_render_shot(self.handler, {"id": "remote"})["status"])
            self.assertEqual("running", tools._vf2_render_shot(self.handler, {"id": "remote"})["status"])
            self.assertEqual("ready", tools._vf2_render_shot(self.handler, {"id": "remote"})["status"])
        self.assertEqual(1, submit.call_count)
        self.assertEqual(2, query.call_count)

    def test_only_explicit_image_privacy_response_clears_unknown_status(self):
        rejected = ('HTTP 400 on https://ark.invalid/tasks: '
                    '{"error":{"code":"InputImageSensitiveContentDetected.PrivacyInformation"}}')
        for detail, unknown in ((rejected, False), ("Connection timed out", True)):
            with self.subTest(unknown=unknown), patch.object(tools, "_seedance_call_records", return_value=[{
                "unit_id": "remote", "status": "submission_failed_or_unknown", "error": detail,
            }]):
                self.assertEqual(not unknown, film_sdk.is_confirmed_video_rejection(detail))
                result = tools.seedance_submission_status(self.pid, "remote")
                self.assertEqual(1, result["attempts_used"])
                self.assertEqual(unknown, result["submission_unknown"])

    def test_film_caption_style_applies_to_the_current_revision(self):
        spec = self.cut(self.make_source())
        default = tools._vf2_plan(self.handler, {"plan": spec})
        spec["caption_style"] = "film"
        film = tools._vf2_plan(self.handler, {"plan": spec})
        self.assertNotEqual(default["revision"], film["revision"])
        self.assertEqual("film", film["caption_style"])
        spec["caption_style"] = "boxed"
        self.assertEqual(default["revision"], tools._vf2_plan(self.handler, {"plan": spec})["revision"])

    def test_karaoke_highlights_only_the_timed_repetition(self):
        import numpy as np

        source = self.make_source()
        target = self.root / "composed" / "karaoke.mp4"
        plan = {"width": 320, "height": 180, "fps": 24, "frames": 12, "shots": [],
                "caption_style": "karaoke", "captions": [{"text": "Go, Go", "start_frame": 0, "end_frame": 12,
                "words": [{"text": "Go", "text_start": 4, "start_frame": 4, "end_frame": 8}]}]}
        code2video.render_layer(source, plan, target)
        raw = beat_sync._run(["-i", target, "-an", "-vf", "select=eq(n\\,3)+eq(n\\,4)+eq(n\\,8)",
                              "-fps_mode", "passthrough", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"])
        rgb = np.frombuffer(raw, np.uint8).reshape(3, 180, 320, 3).astype("i2")[:, 145:167]
        amber = (rgb[..., 0] > 150) & (rgb[..., 0] - rgb[..., 2] > 45)
        self.assertEqual([False, True, False], (amber[:, :, 160:].sum(axis=(1, 2)) > 3).tolist())
        self.assertLess(amber[:, :, :160].sum(), 4)

    def test_changed_script_invalidates_old_plan(self):
        tools._vf2_plan(self.handler, {"plan": self.cut(self.make_source())})
        self.script.write_text("# Changed")
        with self.assertRaisesRegex(ValueError, "重新编译"):
            vf2_plan.load_current(self.pid, self.root)

    def test_encoding_quality_only_invalidates_locally_rendered_shots(self):
        spec = self.cut(self.make_source())
        original = tools._vf2_plan(self.handler, {"plan": spec})
        inputs = [tools._vf2_render_shot(self.handler, {"id": shot["id"]}) for shot in original["shots"]]
        spec["encoding_crf"] = 16
        updated = tools._vf2_plan(self.handler, {"plan": spec})
        self.assertNotEqual(original["revision"], updated["revision"])
        with self.assertRaisesRegex(ValueError, "card"):
            tools._vf2_compose(self.handler, {})
        native = tools._vf2_render_shot(self.handler, {"id": "asset"})
        card = tools._vf2_render_shot(self.handler, {"id": "card"})
        self.assertEqual(inputs[0]["path"], native["path"])
        self.assertNotEqual(inputs[1]["path"], card["path"])
        self.assertEqual(24, tools._vf2_compose(self.handler, {})["frames"])

    def test_selected_source_event_maps_with_offset(self):
        sound = {"offset_frame": 30, "start_s": 4.0, "end_s": 18.0}
        track = {"events": {"beat-1": {"source_time_s": 16.0}}}
        self.assertEqual(390, vf2_plan._cue_frame("beat-1", track, sound, 30))
        with self.assertRaisesRegex(ValueError, "没有音乐事件"):
            vf2_plan._cue_frame("unknown", track, sound, 30)

    def test_native_match_cuts_render_and_audit_real_frames(self):
        audio = self.root / "materials" / "score.wav"
        beat_sync._run(["-f", "lavfi", "-i", "sine=frequency=430:sample_rate=48000", "-t", "2", audio])
        ws.update_manifest(self.pid, lambda manifest: manifest.setdefault("materials", {})
                           .setdefault("reference_audio", []).append(str(audio)))
        tools._analyze_project_inputs(self.handler, {"audio": [{
            "path": str(audio), "role": "soundtrack", "beats_s": [0, .5, 1, 1.5],
            "downbeats_s": [.75, 1., 1.25], "lyrics": [{"text": "Turn here", "words": [
                {"text": "Turn", "start_s": .75, "end_s": .98}, {"text": "here", "start_s": 1., "end_s": 1.5},
            ]}],
        }]})
        spec = {"width": 320, "height": 180, "fps": 24, "caption_style": "karaoke", "lyrics_captions": "provided",
                "soundtrack": {"path": str(audio), "start_s": .5, "end_s": 1.75, "offset_s": .25}, "shots": []}
        for uid, shade, end in (("window", "black", .5), ("city", "blue", 1.), ("metal", "white", 1.5)):
            rel = f"materials/{uid}.mp4"
            beat_sync._run(["-f", "lavfi", "-i", f"color=c={shade}:s=320x180:r=24",
                            "-vf", "drawbox=x=100:y=40:w=44:h=45:color=red:t=fill", "-t", "1.2",
                            "-c:v", "libx264", "-pix_fmt", "yuv420p", self.root / rel])
            spec["shots"].append({"id": uid, "route": "reuse", "source": rel, "reason": "Shared red panel",
                                  "end_s": end, "source_in_s": .25 if uid != "metal" else 0})

        tools._vf2_plan(self.handler, {"plan": spec})
        for shot in spec["shots"]:
            tools._vf2_render_shot(self.handler, {"id": shot["id"]})
        before = tools._vf2_compose(self.handler, {})

        spec["shots"][1]["transition_in"] = {"kind": "aperture", "event": "downbeat-0001",
                                              "before_s": 4/24, "after_s": 4/24, "match": "Red panel in the window"}
        spec["shots"][2]["transition_in"] = {
            "kind": "directional", "event": "downbeat-0003", "before_s": 5/24, "after_s": 5/24,
            "match": "Red panel becomes a reflection", "direction": [-.8, .5], "tint": "#FF86C7",
            "reflection": {"source": "materials/window.mp4", "opacity": .6},
        }
        spec["impacts"] = [{"event": "downbeat-0002", "kind": "scan", "strength": .85}]
        plan = tools._vf2_plan(self.handler, {"plan": spec})
        self.assertEqual((18, 26), (plan["impacts"][0]["frame"], plan["impacts"][0]["end_frame"]))
        after = tools._vf2_compose(self.handler, {})
        self.assertEqual((36, [12, 24]), (after["frames"], after["cut_frames"]))
        self.assertEqual([row["actual_asset"] for row in before["shots"]],
                         [row["actual_asset"] for row in after["shots"]])
        windows = after["picture_fx"]["transitions"]
        self.assertEqual([12, 24], [row["anchor"]["frame"] for row in windows])
        self.assertEqual([{"incoming_before": 4, "outgoing_after": 4}, {"incoming_before": 0, "outgoing_after": 5}],
                         [row["source_handles"] for row in windows])
        compare = {"before": before["id"], "after": after["id"], "seams": [],
                   "locked_audio": True, "locked_lyrics": True}
        result = tools._vf2_compare(self.handler, compare)
        facts = result["seam_metrics"]
        self.assertTrue(facts["locked"]["audio"]["pcm_equal"] and facts["locked"]["caption_intervals_equal"])
        self.assertTrue(all(row["peak_window_jump"]["after"] < row["peak_window_jump"]["before"]
                            for row in facts["seams"]))
        state = studio_vf2.snapshot(self.pid, sample=False)
        self.assertEqual(windows[0], state["plan"]["shots"][1]["transition"])
        self.assertEqual(plan["impacts"], state["plan"]["impacts"])
        self.assertIn("接镜逐帧验收", state["artifacts"])
        self.assertEqual(result, tools._vf2_compare(self.handler, compare))
        spec["shots"][1]["transition_in"]["event"] = "downbeat-0002"
        with self.assertRaisesRegex(ValueError, "与切点帧不同"):
            tools._vf2_plan(self.handler, {"plan": spec})
        (self.root / "materials/window.mp4").write_bytes(b"changed input")
        with self.assertRaisesRegex(ValueError, "反射素材已修改"):
            tools._vf2_compose(self.handler, {})

    def test_normalization_retains_last_frame_at_fractional_mp4_duration(self):
        source = self.root / "materials" / "fractional-duration.mp4"
        beat_sync._run(["-f", "lavfi", "-i", "testsrc2=size=320x180:rate=24",
                        "-frames:v", 67, "-c:v", "libx264", "-pix_fmt", "yuv420p", source])
        self.assertEqual(67, vf2_execution._count_frames(source))
        plan = {"width": 320, "height": 180, "fps": 24}
        shot = {"id": "normalized", "source_in_frame": 0, "start_frame": 0,
                "end_frame": 67, "keep_audio": False}
        normalized, _ = vf2_execution._normalize_shot(plan, shot, source, False, self.root / "shots")
        self.assertEqual(67, vf2_execution._count_frames(normalized))

    def test_canvas_scene_contents_invalidate_cached_video(self):
        scene = self.root / "materials" / "stage.html"
        scene.write_text("<canvas></canvas>", encoding="utf-8")
        code = code2video.validate_scene(self.root, {
            "kind": "canvas", "title": "WebGL scene", "scene": "materials/stage.html",
            "variant": "wide",
        })
        plan = {"width": 320, "height": 180, "fps": 24}
        shot = {"code": code, "start_frame": 0, "end_frame": 24}
        first = vf2_execution._code_request(self.root, plan, shot, set())
        scene.write_text('<canvas id="updated"></canvas>', encoding="utf-8")
        self.assertNotEqual(first, vf2_execution._code_request(self.root, plan, shot, set()))

    def test_scene_music_projects_trimmed_audio_and_invalidates_only_the_changed_code_shot(self):
        path = self.root / "materials" / "score.wav"
        beat_sync._run(["-f", "lavfi", "-i", "sine=frequency=420:sample_rate=48000", "-t", "2.5", path])
        ws.update_manifest(self.pid, lambda manifest: manifest.setdefault("materials", {})
                           .setdefault("reference_audio", []).append(str(path)))
        audio = {"path": str(path), "role": "soundtrack", "beats_s": [0, .5, 1, 1.5, 2],
                 "downbeats_s": [.5, 1.5], "lyrics": [{"text": "Bring light", "words": [
                     {"text": "Bring", "start_s": .4, "end_s": .7},
                     {"text": "light", "start_s": 1, "end_s": 1.3},
                 ]}]}
        analyzed = tools._analyze_project_inputs(self.handler, {"audio": [audio]})
        self.assertEqual((2, 2), (analyzed["track_previews"][0]["downbeats"],
                                 analyzed["track_previews"][0]["timed_words"]))
        (self.root / "materials" / "stage.html").write_text("<canvas></canvas>")
        spec = self.cut(self.make_source())
        spec["soundtrack"] = {"path": str(path), "start_s": .5, "end_s": 2, "offset_s": .25}
        scene = spec["shots"][1]
        scene.update(end_s=1.75, music_reactive=True, music_actions=[{"id": "flare", "event": "lyric-word-0002"}],
                     code={"kind": "canvas", "title": "Signal", "scene": "materials/stage.html", "variant": "signal"})
        previous = vf2_plan.compile_plan(self.pid, spec)
        shot = previous["shots"][1]
        music = shot["music"]
        self.assertEqual((6, 42), (music["audio_start_frame"], music["audio_end_frame"]))
        self.assertEqual([6, 30], [event["frame"] for event in music["signals"]["downbeat"]])
        self.assertEqual([4, 18], [word["start_frame"] for word in music["lyrics"][0]["words"]])
        self.assertEqual((18, "provided"), (music["actions"][0]["frame"], music["actions"][0]["status"]))
        state = studio_vf2.snapshot(self.pid, sample=False)
        self.assertEqual(music["actions"], state["plan"]["shots"][1]["music_actions"])
        route_keys = [vf2_execution._shot_request(self.handler, self.root, previous, entry)
                      for entry in previous["shots"]]
        scene["music_actions"][0]["event"] = "downbeat-0002"
        updated = vf2_plan.compile_plan(self.pid, spec)
        new_keys = [vf2_execution._shot_request(self.handler, self.root, updated, entry)
                    for entry in updated["shots"]]
        self.assertEqual(route_keys[0], new_keys[0])
        self.assertNotEqual(route_keys[1], new_keys[1])
        self.assertEqual([18], [event["frame"] for event in shot["music"]["signals"]["vocal"]
                                if event["source"] == "lyric_words"])
        spec["shots"][0].update(end_event="lyric-word-0002", end_snap="downbeat")
        snapped = vf2_plan.compile_plan(self.pid, spec)["shots"][0]
        self.assertEqual((6, "downbeat-0001"), (snapped["end_frame"], snapped["end_snap"]["event"]))
        del spec["shots"][0]["end_event"], spec["shots"][0]["end_snap"]
        scene["music_actions"][0]["event"] = "downbeat-0001"
        with self.assertRaisesRegex(ValueError, "落在镜头内"):
            vf2_plan.compile_plan(self.pid, spec)

    def test_lyric_review_keeps_the_cut_and_addresses_repeated_words(self):
        audio = self.root / "materials" / "review-score.wav"
        beat_sync._run(["-f", "lavfi", "-i", "sine=frequency=420:sample_rate=48000", "-t", "1.5", audio])
        ws.update_manifest(self.pid, lambda manifest: manifest.setdefault("materials", {})
                           .setdefault("reference_audio", []).append(str(audio)))
        tools._analyze_project_inputs(self.handler, {"audio": [{
            "path": str(audio), "role": "soundtrack", "beats_s": [0, .5, 1],
            "lyrics": [{"text": "Go go now", "start_s": .1, "end_s": .85,
                        "words": [{"text": "Go", "start_s": .1, "end_s": .2}]}],
        }]})
        spec = self.cut(self.make_source())
        spec.update(captions=[], lyrics_captions="provided", caption_style="karaoke",
                    soundtrack={"path": str(audio), "start_s": 0, "end_s": 1},
                    impacts=[{"event": "beat-0002", "kind": "rebound"}])
        tools._vf2_plan(self.handler, {"plan": spec})
        for shot in spec["shots"]:
            tools._vf2_render_shot(self.handler, {"id": shot["id"]})
        base = tools._vf2_compose(self.handler, {})
        prepare = tools._vf2_lyric_review(self.handler, {"action": "prepare"})
        missing = prepare["lines"][0]["missing"]
        self.assertEqual([{"text_start": 3, "text": "go"}, {"text_start": 6, "text": "now"}], missing)

        new_word = {**missing[0], "line": 1, "decision": "add", "source_in_s": .3,
                    "source_out_s": .5, "evidence": "Confirmed fixture interval."}
        update = {"action": "apply", "base_id": base["id"], "decisions": [
            new_word, {**missing[1], "line": 1, "decision": "plain", "evidence": "Intentional gap."},
        ]}
        with self.assertRaisesRegex(ValueError, "已有高亮"):
            tools._vf2_lyric_review(self.handler, {**update, "decisions": [{**new_word, "text": "Go", "text_start": 0}]})
        self.assertEqual(base["id"], tools._vf2_compose(self.handler, {})["id"])

        edited = tools._vf2_lyric_review(self.handler, update)
        self.assertNotEqual(edited["id"], base["id"])
        self.assertEqual((base["shots"], base["frames"], base["cut_frames"]),
                         (edited["shots"], edited["frames"], edited["cut_frames"]))
        self.assertEqual(base["picture_fx"], edited["picture_fx"])
        report = json.loads((self.root / edited["lyric_review"]["files"]["lyric_evidence"]).read_text())
        self.assertTrue(report["audio"]["pcm_equal"] and report["audio"]["packets_equal"])
        self.assertEqual([[1, 0], [1, 3]], report["rendered_highlights"])
        self.assertEqual((1, 2, 1), (report["added"], report["total_highlights"],
                                     report["unhighlighted_suggestions"]))
        self.assertTrue(Path(base["video"]).is_file())
        self.assertEqual(edited["id"], tools._vf2_lyric_review(self.handler, update)["id"])
        self.assertEqual(edited["id"], tools._vf2_compose(self.handler, {})["id"])
        state = studio_vf2.snapshot(self.pid, sample=False)
        self.assertEqual(edited["lyric_review"]["files"]["comparison"], state["film"]["comparison"])
        self.assertEqual(2, len(state["plan"]["captions"][0]["words"]))
        unchanged = tools._vf2_lyric_review(self.handler, {
            "action": "apply", "base_id": edited["id"], "decisions": [update["decisions"][1]],
        })
        self.assertEqual("no_change", unchanged["status"])
        self.assertEqual(edited["id"], tools._vf2_compose(self.handler, {})["id"])
        self.assertEqual(unchanged["report"], studio_vf2.snapshot(self.pid, sample=False)["artifacts"]["未采用歌词复核"])

    def test_renderer_choice_matches_dispatch_and_hashed_catalog(self):
        scene = self.root / "materials/scene.html"
        scene.write_text("<canvas></canvas>", encoding="utf-8")
        catalog = self.root / "materials/renderers.json"
        catalog.write_text(json.dumps({"renderers": {"webgl": {"verified": False}}}), encoding="utf-8")
        shot = {"id": "web", "end_s": 1, "route": "code2video", "reason": "animated shaders",
                "code": {"kind": "canvas", "renderer": "webgl", "scene": "materials/scene.html",
                         "variant": "wide", "title": "Shader"},
                "tool_choice": {"renderer": "threejs", "build": "modeled elements",
                                "selection_reason": "needs frame control"}}
        spec = {"shots": [shot], "renderer_catalog": "materials/renderers.json"}
        with self.assertRaisesRegex(ValueError, "选择须与实际"):
            vf2_plan.compile_plan(self.pid, spec)
        shot["tool_choice"]["renderer"] = "webgl"
        with self.assertRaisesRegex(ValueError, "预检"):
            vf2_plan.compile_plan(self.pid, spec)
        catalog.write_text(json.dumps({"renderers": {"webgl": {"verified": True}}}), encoding="utf-8")
        plan = vf2_plan.compile_plan(self.pid, spec)
        self.assertEqual("webgl", plan["shots"][0]["tool_choice"]["renderer"])
        self.assertEqual("vf2-local-webgl", code2video.shot_backend(plan["shots"][0]["code"]))
        catalog.write_text("{}", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "清单已修改"):
            vf2_plan.load_current(self.pid, self.root)


if __name__ == "__main__":
    unittest.main()
