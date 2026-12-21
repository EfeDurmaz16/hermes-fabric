import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import provider_config as cfg


class ProviderTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.home = root / "home"
        self.keys = root / "keys"
        self.keys.write_text("E2B_API_KEY=first-test\nDAYTONA_API_KEY=second-test\n")
        self.keys.chmod(0o600)
        for name in (
            "examples/hermes/relay.py",
            "examples/hermes/cloud.mjs",
            "examples/hermes/bridge.py",
            "packages/core/dist/index.js",
            "venv/bin/python",
            "venv/pyvenv.cfg",
            "bundle",
        ):
            p = root / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"\x1f\x8b")
        (root / "venv/bin/python").chmod(0o700)
        (root / "node_modules/.pnpm").mkdir(parents=True)
        self.enterContext(
            patch.dict(
                os.environ,
                {
                    k: str(root / v)
                    for k, v in zip(
                        cfg._FIELDS,
                        (
                            "examples/hermes",
                            "venv/bin/python",
                            "packages/core/dist/index.js",
                            "node_modules/.pnpm",
                            "bundle",
                            "keys",
                        ),
                        strict=True,
                    )
                },
            )
        )
        self.pin = self.enterContext(patch.object(cfg, "_pin"))

    def test_persist(self):
        values = cfg.save(self.home)
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(cfg.load(self.home), values)
        self.assertEqual(self.pin.call_count, 6)
        path = self.home / cfg._FILE
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertNotIn("first-test", path.read_text())
        self.keys.chmod(0o644)
        with self.assertRaises(PermissionError):
            cfg.load(self.home)

    def test_invalid_key_keeps_previous(self):
        cfg.save(self.home)
        before = (self.home / cfg._FILE).read_bytes()
        for text in (
            "E2B_API_KEY=only",
            "E2B_API_KEY=x\nDAYTONA_API_KEY=y\nDAYTONA_API_KEY=z",
        ):
            self.keys.write_text(text)
            with self.assertRaises(ValueError):
                cfg.save(self.home)
            self.assertEqual((self.home / cfg._FILE).read_bytes(), before)

    def test_wrong_pin(self):
        self.pin.side_effect = ValueError
        with self.assertRaises(ValueError):
            cfg.save(self.home)
