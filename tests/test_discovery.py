import unittest
from unittest.mock import Mock

from discovery import discover

NODE = "fab1" + "a" * 52


def probe(free, status):
    facts = [
        {"name": "authority.runner_slots", "value": "3"},
        {"name": "authority.estimated_available_slots", "value": free},
        {"name": "private", "value": "secret"},
    ]
    peer = {"node": NODE, "addrs": ["secret"]}
    call = Mock(
        side_effect=[
            {"report": {"facts": facts}},
            {"peers": [peer, peer, {"node": "--pair"}]},
            status,
        ]
    )
    rows = discover(call)
    call.assert_called_with(None, "connect", NODE)
    return rows


class DiscoveryTests(unittest.TestCase):
    def test_capacity(self):
        rows = probe(
            "2",
            {
                "node": NODE,
                "reachable": True,
                "cordoned": False,
                "configured_slots": 4,
                "estimated_available_slots": 1,
                "detail": "secret",
            },
        )
        self.assertEqual([r["available_slots"] for r in rows], [2, 1])
        self.assertNotIn("secret", str(rows))

    def test_unreachable(self):
        local, peer = probe("unknown", RuntimeError("secret"))
        self.assertFalse(peer["reachable"])
        self.assertFalse(local["capacity_known"])
        self.assertEqual(local["available_slots"] + peer["available_slots"], 0)

    def test_cordoned_or_invalid(self):
        for override in (
            {"cordoned": True},
            {"node": "wrong"},
            {"estimated_available_slots": True},
        ):
            local, peer = probe(
                "4",
                {
                    "node": NODE,
                    "reachable": True,
                    "cordoned": False,
                    "configured_slots": 4,
                    "estimated_available_slots": 1,
                    **override,
                },
            )
            self.assertEqual(local["available_slots"] + peer["available_slots"], 0)
