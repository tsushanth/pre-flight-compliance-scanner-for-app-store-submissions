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


def test_missing_path_exits_two(capsys, tmp_path):
    missing = tmp_path / "nonexistent"
    assert main(["scan", str(missing)]) == 2
    captured = capsys.readouterr()
    assert captured.err.startswith("error: path not found:")
    assert captured.out == ""


@pytest.mark.parametrize("filename", ["Info.plist", "PrivacyInfo.xcprivacy"])
@pytest.mark.parametrize("content", [b"not a plist", b"<?xml version='1.0'?><plist><dict><key>a</key>"])
def test_malformed_plist_exits_two_naming_file(capsys, tmp_path, filename, content):
    (tmp_path / filename).write_bytes(content)
    assert main(["scan", str(tmp_path)]) == 2
    err = capsys.readouterr().err
    assert err.startswith("error:")
    assert filename in err
    assert "Traceback" not in err


def test_corrupt_ipa_exits_two(capsys, tmp_path):
    ipa = tmp_path / "App.ipa"
    ipa.write_bytes(b"this is not a zip file")
    assert main(["scan", str(ipa)]) == 2
    err = capsys.readouterr().err
    assert err.startswith("error:")
    assert "App.ipa" in err


def test_valid_empty_project_exit_code_unchanged(capsys, tmp_path):
    # An empty but existing directory still scans (missing privacy manifest finding).
    assert main(["scan", str(tmp_path), "--json"]) in (0, 1)
    assert capsys.readouterr().err == ""
