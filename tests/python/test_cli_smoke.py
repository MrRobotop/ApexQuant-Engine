from apex_engine.cli import app
from typer.testing import CliRunner


def test_cli_help() -> None:
    result = CliRunner().invoke(app, ["--help"])

    assert result.exit_code == 0
    assert "Apex Trading Engine" in result.output


def test_cli_version() -> None:
    result = CliRunner().invoke(app, ["--version"])

    assert result.exit_code == 0
    assert "Apex Trading Engine 0.1.0" in result.output

