"""Route an existing one-goal Fabric v0.5 preview without running a planner."""

import re


def preview(call, repo, goal, primary, plan, model, files) -> str:
    """Return only the checked routed digest. Fabric rechecks inputs on approval."""
    if (
        not re.fullmatch(r"[0-9a-f]{64}", plan or "")
        or not re.fullmatch(r"fab1[a-z2-7]{52}", primary or "")
        or not model
        or not files
        or len(set(files)) != len(files)
        or not goal.strip()
        or len(goal.splitlines()) != 1
    ):
        raise ValueError(
            "Expected one goal, explicit files, model, plan and Capsule node"
        )
    result = call(
        repo,
        "run",
        "--from-plan",
        plan,
        "--capsule-auto",
        primary,
        "--eligible-goal",
        "1",
        "--replay-safe",
    )
    expected = {
        "primary": primary,
        "model": model,
        "goal_indices": [0],
        "max_starts": 1,
        "replay_safe": True,
    }
    digest = result.get("digest")
    if (
        result.get("submitted") is not False
        or result.get("goals") != [goal]
        or result.get("model") != model
        or result.get("scope") != {"goals": [sorted(files)]}
        or not set(files).issubset(result.get("files", []))
        or result.get("automatic") != expected
        or "capsule" in result
        or not re.fullmatch(r"[0-9a-f]{64}", digest or "")
        or digest == plan
    ):
        raise ValueError("Fabric preview differs from approved card inputs or route")
    return digest
