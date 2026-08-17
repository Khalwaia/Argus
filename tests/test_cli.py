"""Tests for the Argus command-line interface."""

from pytest import MonkeyPatch
from typer.testing import CliRunner

from argus import __version__
from argus import cli as cli_module
from argus.cli import app

runner = CliRunner()


def test_help_describes_argus() -> None:
    result = runner.invoke(app, ["--help"])

    assert result.exit_code == 0
    assert "Local-first orchestration" in result.stdout


def test_version_reports_package_version() -> None:
    result = runner.invoke(app, ["--version"])

    assert result.exit_code == 0
    assert result.stdout.strip() == f"argus {__version__}"


def test_main_starts_application(monkeypatch: MonkeyPatch) -> None:
    called = False

    def fake_app() -> None:
        nonlocal called
        called = True

    monkeypatch.setattr(cli_module, "app", fake_app)

    cli_module.main()

    assert called
