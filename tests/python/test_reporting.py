from pathlib import Path

from apex_engine.reporting.markdown import write_markdown_report


def test_report_build_fails_clearly_without_runs(tmp_path: Path) -> None:
    output = tmp_path / "report.md"
    empty_runs = tmp_path / "runs"
    empty_runs.mkdir()

    try:
        write_markdown_report("latest", output=output, artifact_root=empty_runs)
    except FileNotFoundError as error:
        assert "no completed runs found" in str(error)
    else:
        raise AssertionError("expected missing latest run to fail clearly")

