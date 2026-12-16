"""CLI threshold flags: --min-confidence filtering and --fail-on exit codes."""

import json
from pathlib import Path

import pytest

from scanner.cli import collect_findings, is_suppressed, main
from scanner.models import Finding, Project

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


def _project(source):
    return Project(root=Path("."), source_files={"App.swift": source})


def _finding(guideline, line, file="App.swift"):
    return Finding(guideline=guideline, title="t", confidence=0.5, evidence="", fix="", file=file, line=line)


def test_trailing_ignore_with_matching_id_suppresses_2_1():
    project = _project("let x = foo!  // preflight:ignore 2.1\n")
    assert not [f for f in collect_findings(project) if f.guideline == "2.1"]


def test_ignore_on_line_above_without_id_suppresses():
    project = _project("// preflight:ignore\nlet x = foo!\nlet y = bar!\n")
    lines = [f.line for f in collect_findings(project) if f.guideline == "2.1"]
    assert lines == [3]


def test_trailing_ignore_does_not_suppress_next_line():
    project = _project("let a = x! // preflight:ignore\nlet b = y!\n")
    assert [f.line for f in collect_findings(project) if f.guideline == "2.1"] == [2]
    assert is_suppressed(_finding("2.1", 1), project)
    assert not is_suppressed(_finding("2.1", 2), project)


def test_indented_comment_only_line_above_suppresses():
    project = _project("    // preflight:ignore 2.1\n    let b = y!\n")
    assert is_suppressed(_finding("2.1", 2), project)


def test_mismatched_id_does_not_suppress():
    project = _project("let x = foo!  // preflight:ignore 4.3\n")
    assert [f.line for f in collect_findings(project) if f.guideline == "2.1"] == [1]
    assert not is_suppressed(_finding("2.1", 1), project)
    assert is_suppressed(_finding("4.3", 1), project)


def test_ignore_text_in_string_or_prefix_id_does_not_suppress():
    project = _project('let s = "preflight:ignore"; let x = foo!\nlet y = bar! // preflight:ignore 2.10\n')
    assert [f.line for f in collect_findings(project) if f.guideline == "2.1"] == [1, 2]


@pytest.mark.parametrize(
    "comment",
    ["preflight:ignored", "preflight:ignore-2.1", "preflight:ignore:2.1", "preflight:ignore 2.1-x"],
)
def test_typoed_ignore_does_not_suppress(comment):
    project = _project(f"let x = foo!  // {comment}\n// {comment}\nlet y = bar!\n")
    assert [f.line for f in collect_findings(project) if f.guideline == "2.1"] == [1, 3]
    assert not is_suppressed(_finding("4.3", 1), project)


def test_bare_ignore_with_trailing_whitespace_still_suppresses():
    project = _project("let x = foo!  // preflight:ignore \t\n")
    assert not [f for f in collect_findings(project) if f.guideline == "2.1"]


def test_findings_without_line_or_outside_sources_are_never_suppressed():
    project = _project("// preflight:ignore\n")
    assert not is_suppressed(_finding("2.1", 0), project)
    assert not is_suppressed(_finding("2.1", 2, file="Info.plist"), project)
