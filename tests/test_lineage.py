import tempfile
import unittest
from pathlib import Path

from lineage import parent_patch, publish


class ParentResults(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder = self.root / "fabric-results" / ("a" * 64) / "1"
        self.folder.mkdir(parents=True)
        self.patch = self.folder / "result.patch"
        self.patch.write_bytes(b"sample")
        self.result = f"Review {self.patch} (workspace sha256 {'b' * 64})"
        publish(self.folder, "board", "p", "head", b"sample", "b" * 64)

    def test_bound_to_completed_delivery(self):
        self.assertEqual(
            parent_patch(self.root, "board", "p", self.result, "head"), b"sample"
        )
        for db, card, head in [
            ("other", "p", "head"),
            ("board", "q", "head"),
            ("board", "p", "new"),
        ]:
            with (
                self.subTest(db=db, card=card, head=head),
                self.assertRaises(ValueError),
            ):
                parent_patch(self.root, db, card, self.result, head)

    def test_reject_replaced_patch(self):
        self.patch.write_bytes(b"different")
        with self.assertRaises(ValueError):
            parent_patch(self.root, "board", "p", self.result, "head")

    def test_reject_link(self):
        target = self.patch.rename(self.root / "external")
        self.patch.symlink_to(target)
        with self.assertRaises(ValueError):
            parent_patch(self.root, "board", "p", self.result, "head")
