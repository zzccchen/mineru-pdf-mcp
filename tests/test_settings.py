"""Exercise a clean checkout without depending on the developer's local TOML."""

from dataclasses import replace
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import doctor
from mineru_backend import _mineru_environment
from pdf_settings import ROOT, load_settings


class SettingsTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.path = self.root / "config.local.toml"
        self.defaults = load_settings(self.root, {})

    def test_example_matches_clean_checkout(self):
        self.path.write_bytes((ROOT / "config.example.toml").read_bytes())
        self.assertEqual(load_settings(self.root, {}), self.defaults)
        self.assertEqual(self.defaults.model_dir, self.root / "models/mineru-4.3")
        self.assertEqual(self.defaults.output_dir, self.root / "output/markdown")
        self.assertEqual(self.defaults.cold_gib, 13)
        self.assertEqual(self.defaults.warm_gib, 3)
        self.assertEqual(self.defaults.idle_seconds, 300)
        self.assertFalse(self.defaults.model_dir.exists())
        self.assertFalse(self.defaults.output_dir.exists())

    def test_env_overrides_toml_relative_to_checkout_not_cwd(self):
        self.path.write_text(
            "model_dir = '相对 目录/models'\noutput_dir = 'from-file'\n"
            'cold_gib = 8.5\nwarm_gib = 2\nidle_seconds = 120\nmodel_source = "auto"\n',
            encoding="utf-8-sig",
        )
        settings = load_settings(self.root, {})
        self.assertEqual(settings.model_dir, self.root / "相对 目录/models")
        self.assertEqual(settings.output_dir, self.root / "from-file")
        self.assertEqual(settings.cold_gib, 8.5)
        self.assertEqual(settings.warm_gib, 2)
        self.assertEqual(settings.idle_seconds, 120)
        self.assertEqual(settings.model_source, "auto")
        overrides = {
            "PDF_MCP_MODEL_DIR": str(self.root / "weights"),
            "PDF_MCP_OUTPUT_DIR": "from-env",
            "PDF_MCP_COLD_GIB": "9.5",
            "PDF_MCP_WARM_GIB": "1.25",
            "PDF_MCP_IDLE_SECONDS": "0",
            "PDF_MCP_MODEL_SOURCE": "modelscope",
        }
        self.assertEqual(
            load_settings(self.root, overrides),
            replace(
                settings,
                model_dir=self.root / "weights",
                output_dir=self.root / "from-env",
                cold_gib=9.5,
                warm_gib=1.25,
                idle_seconds=0,
                model_source="modelscope",
            ),
        )

    def test_rejects_mistyped_or_unsafe_values(self):
        for text in (
            "invalid = ",
            "model_dr = 'weights'",
            "output_dir = ''",
            "model_dir = false",
            "cold_gib = inf",
            "cold_gib = nan",
            "warm_gib = -0.5",
            "warm_gib = true",
            "cold_gib = 2\nwarm_gib = 3",
            "idle_seconds = -1",
            "idle_seconds = 86401",
            "idle_seconds = 2.5",
            "model_source = 'unknown'",
        ):
            with self.subTest(text=text), self.assertRaises(ValueError):
                self.path.write_text(text, encoding="utf8")
                load_settings(self.root, {})

    def test_runtime_never_uses_download_source_or_remote_vlm(self):
        settings = replace(self.defaults, model_source="modelscope")
        with patch.dict(
            os.environ,
            {
                "MINERU_MODEL_SOURCE": "huggingface",
                "MINERU_MODEL_VLM_SERVER_URL": "https://example.invalid",
            },
        ):
            env = _mineru_environment(settings)
        self.assertEqual(env["MINERU_MODEL_BASE_DIR"], str(settings.model_dir))
        self.assertEqual(env["MINERU_MODEL_SOURCE"], "local")
        self.assertEqual(env["MINERU_MODEL_VLM_SERVER_URL"], "")
        self.assertEqual(env["HF_HUB_OFFLINE"], "1")

    @patch("doctor.subprocess.run")
    def test_proxy_opt_out_is_limited_to_model_download(self, run):
        settings = replace(self.defaults, model_source="modelscope")
        proxy = "http://proxy.example.invalid:3128"
        with patch.dict(os.environ, {"HTTPS_PROXY": proxy, "HF_HUB_OFFLINE": "1"}):
            doctor.download_models(settings)
            normal = run.call_args.kwargs["env"]
            self.assertEqual(normal["HTTPS_PROXY"], proxy)
            self.assertNotIn("HF_HUB_OFFLINE", normal)
            self.assertEqual(normal["MINERU_MODEL_SOURCE"], "modelscope")
            self.assertEqual(run.call_args.args[0][-2:], ["--source", "modelscope"])
            doctor.download_models(settings, direct=True)
            direct = run.call_args.kwargs["env"]
            self.assertNotIn("HTTPS_PROXY", direct)
            self.assertEqual(direct["NO_PROXY"], "*")
            self.assertEqual(os.environ["HTTPS_PROXY"], proxy)
            self.assertEqual(os.environ["HF_HUB_OFFLINE"], "1")
