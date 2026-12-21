"""Hermes CLI entry point for the Fabric worker lane."""


def register(ctx):
    from .cli import configure, main

    ctx.register_cli_command(
        name="fabric",
        help="Run Hermes Kanban workers with Fabric and Capsule",
        setup_fn=configure,
        handler_fn=main,
    )
