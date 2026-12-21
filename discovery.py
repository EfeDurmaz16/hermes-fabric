"""Fabric authority slot estimates. These neither reserve slots nor grant access."""

import re
import subprocess


def _slots(value):
    if type(value) is int and 0 <= value <= 65535:
        return value
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,5}", value):
        return _slots(int(value))
    return None


def _row(node, reachable, limit, free):
    limit = _slots(limit)
    free = _slots(free)
    return {
        "node": node,
        "reachable": reachable,
        "configured_slots": limit,
        "capacity_known": reachable
        and free is not None
        and limit is not None
        and free <= limit,
        "available_slots": free
        if reachable and free is not None and limit is not None and free <= limit
        else 0,
    }


def discover(call):
    """Probe already paired workers only. Local authority errors propagate."""
    facts = {
        fact["name"]: fact["value"] for fact in call(None, "doctor")["report"]["facts"]
    }
    rows = [
        _row(
            "local",
            True,
            facts.get("authority.runner_slots"),
            facts.get("authority.estimated_available_slots"),
        )
    ]
    seen = set()
    for peer in call(None, "node", "ls")["peers"]:
        node = peer["node"]
        if not re.fullmatch(r"fab1[a-z2-7]{52}", node) or node in seen:
            continue
        seen.add(node)
        try:
            status = call(None, "connect", node)
        except (RuntimeError, subprocess.TimeoutExpired, ValueError):
            status = {}
        reachable = status.get("node") == node and status.get("reachable") is True
        rows.append(
            _row(
                node,
                reachable,
                status.get("configured_slots") if reachable else None,
                status.get("estimated_available_slots")
                if status.get("cordoned") is False
                else 0,
            )
        )
    return rows
