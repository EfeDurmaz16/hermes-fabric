import subprocess
import tempfile
import unittest
from pathlib import Path

from workspace import Workspace


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name) / "repo"
        self.state = Path(temp.name) / "state"
        self.repo.mkdir()
        self.git("init", "-q")
        (self.repo / "task.py").write_text("a")
        self.commit()

    def git(self, *args):
        subprocess.run(["git", "-C", str(self.repo), *args], check=True)

    def commit(self):
        self.git("add", ".")
        self.git(
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.org",
            "commit",
            "-qm",
            "fixture",
        )

    def test_loss_and_corruption(self):
        (self.repo / "task.py").write_text("dirty")
        with self.assertRaises(RuntimeError), Workspace(self.repo, self.state) as w:
            self.assertEqual((w.path / "task.py").read_text(), "a")
            (w.path / "task.py").write_text("edit")
            (w.path / ".env").write_text("excluded")
            digest = w.save()
            (w.path / "task.py").write_text("lost")
            raise RuntimeError("loss")
        self.assertFalse(w.path.exists())
        with Workspace(self.repo, self.state) as restored:
            self.assertEqual((restored.path / "task.py").read_text(), "edit")
            self.assertFalse((restored.path / ".env").exists())
            self.assertEqual(restored.save(), digest)
        w.file.write_text(w.file.read_text().replace("edit", "oops"))
        with self.assertRaises(ValueError), Workspace(self.repo, self.state):
            pass

    def test_head_change(self):
        with Workspace(self.repo, self.state) as w:
            w.save()
        (self.repo / "task.py").write_text("b")
        self.commit()
        with self.assertRaises(ValueError), Workspace(self.repo, self.state):
            pass

    def test_unsafe_content_and_links(self):
        with Workspace(self.repo, self.state) as w:
            path = w.path / "task.py"
            path.write_text("API_KEY='fixture'")
            with self.assertRaises(ValueError):
                w.save()
            path.unlink()
            path.symlink_to(self.repo / "task.py")
            with self.assertRaises(ValueError):
                w.save()
            self.assertFalse(w.file.exists())

    def test_allowlist(self):
        (self.repo / ".env").write_text("fixture")
        self.commit()
        with Workspace(self.repo, self.state, ["task.py"]) as w:
            self.assertFalse((w.path / ".env").exists())
            self.assertEqual(w.names, ["task.py"])
        with (
            self.assertRaises(ValueError),
            Workspace(self.repo, self.state, ["missing"]),
        ):
            pass
