"""Project.load on a .ipa must not leak its extraction directory."""

import plistlib
import tempfile
import zipfile

import pytest

from scanner.models import Project


@pytest.fixture
def isolated_tmp(tmp_path, monkeypatch):
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(scratch))
    return scratch


def _make_ipa(path, with_app=True):
    with zipfile.ZipFile(path, "w") as zf:
        if with_app:
            zf.writestr("Payload/Demo.app/Info.plist", plistlib.dumps({"CFBundleName": "Demo"}))
            zf.writestr("Payload/Demo.app/Sources/App.swift", "print(1)")
        else:
            zf.writestr("readme.txt", "no app here")
    return path


def test_ipa_temp_dir_removed_after_load(tmp_path, isolated_tmp):
    ipa = _make_ipa(tmp_path / "Demo.ipa")
    project = Project.load(ipa)
    assert list(isolated_tmp.glob("scanner_ipa_*")) == []
    assert project.info_plist["CFBundleName"] == "Demo"
    assert project.source_files == {"Sources/App.swift": "print(1)"}
    assert project.root == ipa


def test_ipa_temp_dir_removed_when_no_app(tmp_path, isolated_tmp):
    ipa = _make_ipa(tmp_path / "Empty.ipa", with_app=False)
    with pytest.raises(ValueError):
        Project.load(ipa)
    assert list(isolated_tmp.glob("scanner_ipa_*")) == []
