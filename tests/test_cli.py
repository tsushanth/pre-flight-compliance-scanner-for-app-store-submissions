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


def test_sarif_writes_report_honouring_min_confidence(capsys, tmp_path, monkeypatch):
    monkeypatch.chdir(Path(SAMPLE_APP).parent)
    out = tmp_path / "out.sarif"
    code, findings = scan_json(capsys, "--sarif", str(out), "--min-confidence", "0.6")
    assert code == 1
    sarif = json.loads(out.read_text(encoding="utf-8"))
    assert sarif["version"] == "2.1.0"
    results = sarif["runs"][0]["results"]
    assert len(results) == len(findings)
    for result, finding in zip(results, findings):
        assert result["ruleId"] == finding["guideline"]
        loc = result["locations"][0]["physicalLocation"]
        assert loc["artifactLocation"]["uri"] == f"sample_app/{finding['file']}"
        if finding["line"]:
            assert loc["region"]["startLine"] == finding["line"]
    assert not any(FORCE_UNWRAP_TITLE in r["message"]["text"] for r in results)


def test_sarif_paths_relative_when_scanning_cwd(capsys, tmp_path, monkeypatch):
    monkeypatch.chdir(SAMPLE_APP)
    out = tmp_path / "out.sarif"
    main(["scan", ".", "--json", "--sarif", str(out)])
    uris = [r["locations"][0]["physicalLocation"]["artifactLocation"]["uri"]
            for r in json.loads(out.read_text(encoding="utf-8"))["runs"][0]["results"]]
    assert uris and not any(u.startswith(("/", "./", "sample_app")) for u in uris)


def test_try_bang_in_test_target_reported_only_with_include_tests(capsys, tmp_path):
    (tmp_path / "MyAppTests").mkdir()
    (tmp_path / "MyAppTests" / "FooTests.swift").write_text("let data = try! load()\n")

    def scan(*extra):
        code = main(["scan", str(tmp_path), "--json", *extra])
        findings = json.loads(capsys.readouterr().out)
        return code, [(f["file"], f["line"]) for f in findings if f["guideline"] == "2.1"]

    assert scan()[1] == []
    assert scan("--include-tests") == (1, [(str(Path("MyAppTests") / "FooTests.swift"), 1)])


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
