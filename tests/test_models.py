"""Project.load source discovery."""

from pathlib import Path

from scanner.models import Project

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
