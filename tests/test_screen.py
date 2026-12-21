import unittest

from workspace import _check_path


class ScreenTests(unittest.TestCase):
    def test_private_paths(self):
        for name in (
            "config/.env.production",
            "SeCrEt.txt",
            "cloud/CREDENTIALS",
            "a.pem",
            "a.key",
            "a.sqlite3",
            "card.DB",
            "id_rsa",
            "id_ed25519",
            "home/.netrc",
            "project/.npmrc",
            ".aws/config",
            ".kube/config",
            "auth.p12",
        ):
            with self.subTest(name=name), self.assertRaises(ValueError):
                _check_path(name)

    def test_regular_paths(self):
        _check_path("docs/example.txt")
