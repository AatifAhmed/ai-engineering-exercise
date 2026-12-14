"""Smoke tests: the package imports and the CLI exposes the agreed interface."""

import subprocess
import sys

import pytest

import judge_audit
from judge_audit import cli

EXPECTED = ("variants", "run", "report", "validate")


def test_package_imports() -> None:
    assert judge_audit.__version__


def test_help_lists_all_subcommands(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        cli.main(["--help"])
    assert exc.value.code == 0
    out = capsys.readouterr().out
    for name in EXPECTED:
        assert name in out


def test_missing_subcommand_is_usage_error() -> None:
    with pytest.raises(SystemExit) as exc:
        cli.main([])
    assert exc.value.code == 2


def test_module_entry_point_runs_help() -> None:
    proc = subprocess.run(
        [sys.executable, "-m", "judge_audit.cli", "--help"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0 and "validate" in proc.stdout
