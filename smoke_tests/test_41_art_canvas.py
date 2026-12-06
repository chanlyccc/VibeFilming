"""Additive director workspace for incomplete, current, and revised VF2 projects."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from film import art_canvas, canvas_music_skills, workspace


class DirectorWorkspaceTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "new-cut"
        self.root.mkdir()

    def put(self, path, data):
        dest = self.root / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(json.dumps(data))

    def test_empty_project_has_all_layers_without_claiming_generation(self):
        self.put("manifest.json", {"brief": "<dialog>actual brief</dialog>"})
        model = art_canvas.board(self.root)
        self.assertEqual([f"L{i}" for i in range(6)], [layer[0] for layer in model["layers"]])
        self.assertEqual("待合成", model["layers"][5][3][-1]["status"])
        self.assertIn("&lt;dialog&gt;actual brief&lt;/dialog&gt;", art_canvas.render(model))
        self.assertIn("canvas.html", art_canvas.render(model))
        self.assertIn("../index.html", art_canvas.render(model, bundle=True))

    def test_provenance_and_rubric_must_match_the_actual_revision_and_source(self):
        self.put("source.mp4", {})
        self.put("director_plan.json", {"production": {"revision": "r1", "art_direction": {"path": "art.json"},
            "shots": [{"id": "a", "title":"过桥", "route": "reuse", "source": "source.mp4", "start_frame": 0, "end_frame": 15}]}})
        self.put("art.json", {"reviews": "review.json"})
        self.put("review.json", {"revision":"r1", "shots":{"a":{"source_sha256":"s", "passed":True}}})
        self.put("production/shot-techniques.json", {"revision":"r1", "shots":{"a":{"source_sha256":"s","layers":["threejs","canvas"]}}})
        self.put("shots/vf2/a/job.json", {"plan_revision":"r1", "path":"source.mp4", "sha256":"s"})
        with patch.object(art_canvas.vf2_plan, "load_current", return_value=True):
            live = art_canvas.board(self.root)
            self.assertEqual(["1 镜","1 镜"], [r["status"] for r in live["layers"][3][3][2:4]])
            self.assertEqual("1/1 镜通过", live["layers"][4][3][1]["status"])
            self.put("shots/vf2/a/job.json", {"plan_revision":"r1", "path":"source.mp4", "sha256":"changed"})
            revised = art_canvas.board(self.root)
            self.assertEqual("待审查", revised["layers"][4][3][1]["status"])
            self.assertEqual("未选用", revised["layers"][3][3][2]["status"])

    def test_instrumental_brief_carries_the_selected_skills_and_documents(self):
        ids=["vf2-mv-revision","vf2-scene-compositing","vf2-mv-art-direction"]
        context=dict(project=self.root.name, fps=30, revision="audio-a", sound={"path":"harbour.wav"},timeline=None,
                     clips=[dict(start=18,end=81,pivot=28,words=[],level="instrumental",text="弓弦渐强")], beats=[])
        request=dict(revision="audio-a",skills=ids,clip=0,words=[],mode="pass")
        with patch.object(workspace,"PROJECTS_ROOT",self.root.parent), patch.object(canvas_music_skills,"_context",return_value=context):
            doc=canvas_music_skills.prepare(self.root,request)
        self.assertEqual([],doc["cue"]["signs"])
        self.assertEqual(set(ids),{Path(p).parent.name for p in doc["methods"]})
        self.assertTrue(all((canvas_music_skills.REPO/p).is_file() for p in doc["method_references"]))
        self.assertIn("工程实现规格.md",{Path(p).name for p in doc["method_references"]})
        self.assertEqual(doc,json.loads((self.root/doc["request"]).read_text()))
