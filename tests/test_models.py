"""Project.load on a .ipa must not leak its extraction directory."""

import plistlib
import tempfile
import zipfile
from pathlib import Path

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


SAMPLE_APP = Path(__file__).resolve().parent.parent / "sample_app"


def test_load_discovers_sources_outside_sources_dir(tmp_path):
    (tmp_path / "MyApp").mkdir()
    (tmp_path / "MyApp" / "ViewController.swift").write_text("class VC {}")
    (tmp_path / "Pods" / "Lib").mkdir(parents=True)
    (tmp_path / "Pods" / "Lib" / "X.swift").write_text("class X {}")
    (tmp_path / "DerivedData" / "Gen").mkdir(parents=True)
    (tmp_path / "DerivedData" / "Gen" / "Y.swift").write_text("class Y {}")

    project = Project.load(tmp_path)

    assert list(project.source_files) == [str(Path("MyApp") / "ViewController.swift")]


def test_load_sample_app_keeps_sources_paths():
    project = Project.load(SAMPLE_APP)
    assert sorted(project.source_files) == [
        "Sources/AccessoryPairing.swift",
        "Sources/ChatViewController.swift",
        "Sources/NetworkManager.swift",
    ]
