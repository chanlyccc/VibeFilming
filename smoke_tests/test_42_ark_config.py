"""Verify single-key routing without making outbound model requests."""
import json
import os
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

import llmcore
from film import film_sdk, music_agent


class ArkRoutingTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.ark = {"api_key": "project-fixture", "api_base": "https://ark.invalid/api/v3",
                    "models": {"vlm": "fixture-vision", "text": "fixture-text"}}
        path = self.root / "config.json"
        path.write_text(json.dumps({"ark": self.ark}))
        self._start(patch.dict(os.environ, {}, clear=True))
        self._start(patch.object(film_sdk, "CONFIG_JSON", path))

    def _start(self, patcher):
        value = patcher.start()
        self.addCleanup(patcher.stop)
        return value

    def test_shared_bearer_and_catalog_endpoint(self):
        for key in ("project-fixture", "env-fixture"):
            if key == "env-fixture":
                os.environ.update(ARK_API_KEY=key, ARK_API_BASE="https://override.invalid/v3/")
            agent = llmcore._runtime_config_from_json({"ark": self.ark})["native_oai_config"]
            self.assertEqual(key, agent["apikey"])
            self.assertEqual(agent["apibase"], film_sdk.get_ark_base())
            for route in ("/files", "/chat/completions", "/responses", "/images/generations",
                          "/contents/generations/tasks"):
                header = film_sdk._ark_auth_headers("POST", agent["apibase"] + route, b"{}")
                self.assertEqual("Bearer " + key, header["Authorization"])

    def test_template_placeholder_is_not_a_credential(self):
        template = json.loads((Path(__file__).resolve().parents[1] / "vibefilming.config.example.json").read_text())
        self.assertNotIn("native_oai_config", llmcore._runtime_config_from_json(template))
        with patch.object(film_sdk, "_load_json_config", return_value=template):
            self.assertFalse(music_agent.capabilities()["ark_vision_configured"])
            with self.assertRaises(RuntimeError):
                film_sdk._ark_auth_headers("POST", "https://example.invalid", b"")

    def test_explicit_legacy_music_request_uses_selected_provider_only(self):
        os.environ.update(VF_DIRECTOR_API_KEY="independent-fixture", VF_DIRECTOR_MODEL="other-vlm",
                          VF_DIRECTOR_BASE_URL="https://other.invalid/v1")
        music_agent.save(self.root/"library.json", {"shots": []})
        music_agent.save(self.root/"project.json", {"source": "synthetic.mp4"})
        self._start(patch.object(music_agent, "vision_prompt", return_value={}))
        self._start(patch.object(music_agent, "import_evidence"))
        for ark, base, key, model in (
            (True, self.ark["api_base"], "project-fixture", "fixture-vision"),
            (False, "https://other.invalid/v1", "independent-fixture", "other-vlm"),
        ):
            result = {"choices": [{"message": {"content": "{}"}}]}
            with patch("urllib.request.urlopen", return_value=BytesIO(json.dumps(result).encode())) as send:
                music_agent.call_vision(self.root, project_ark=ark)
            request = send.call_args.args[0]
            self.assertEqual(base + "/chat/completions", request.full_url)
            self.assertEqual("Bearer " + key, request.get_header("Authorization"))
            self.assertEqual(model, json.loads(request.data)["model"])
