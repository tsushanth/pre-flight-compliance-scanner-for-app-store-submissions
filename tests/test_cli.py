"""CLI threshold flags: --min-confidence filtering and --fail-on exit codes."""

import json
from pathlib import Path

import pytest

from scanner.cli import main

SAMPLE_APP = str(Path(__file__).resolve().parent.parent / "sample_app")
FORCE_UNWRAP_TITLE = "Force-unwrapped optional can crash at runtime"


def scan_json(capsys, *extra):
    code = main(["scan", SAMPLE_APP, "--json", *extra])
    return code, json.loads(capsys.readouterr().out)


def test_default_behaviour_unchanged(capsys):
    code, findings = scan_json(capsys)
    assert code == 1
    assert any(f["title"] == FORCE_UNWRAP_TITLE for f in findings)


def test_min_confidence_filters_low_confidence_findings(capsys):
    code, findings = scan_json(capsys, "--min-confidence", "0.6")
    assert findings
    assert all(f["confidence"] >= 0.6 for f in findings)
    assert not any(f["title"] == FORCE_UNWRAP_TITLE for f in findings)
    assert code == 1


def test_fail_on_one_exits_zero(capsys):
    code, findings = scan_json(capsys, "--fail-on", "1.0")
    assert findings
    assert code == 0


@pytest.mark.parametrize("flag", ["--min-confidence", "--fail-on"])
@pytest.mark.parametrize("value", ["-0.1", "1.5", "abc"])
def test_out_of_range_value_is_argparse_error(capsys, flag, value):
    with pytest.raises(SystemExit) as excinfo:
        main(["scan", SAMPLE_APP, flag, value])
    assert excinfo.value.code == 2
    assert "confidence" in capsys.readouterr().err
