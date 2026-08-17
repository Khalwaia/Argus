"""Command-line interface for Argus."""

from typing import Annotated

import typer

from argus import __version__

app = typer.Typer(
    name="argus",
    help="Local-first orchestration for safe, parallel AI agent teams.",
    no_args_is_help=True,
    rich_markup_mode="markdown",
)


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(f"argus {__version__}")
        raise typer.Exit


@app.callback()
def cli(
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            callback=_version_callback,
            is_eager=True,
            help="Show the installed Argus version and exit.",
        ),
    ] = False,
) -> None:
    """Run the Argus command-line interface."""


def main() -> None:
    """Start the command-line application."""
    app()
