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


def test_load_skips_test_directories_unless_included(tmp_path):
    # The root's own path contains a Tests folder, which must not matter.
    root = tmp_path / "Tests" / "MyAppTests"
    shipped = ["Contests/A.swift", "LatestNews/B.swift", "MyApp/FooTests.swift", "tests/C.swift"]
    test_code = ["MyApp/Tests/D.swift", "MyAppTests/Helpers/E.swift", "MyAppUITests/F.swift", "UITests/G.swift"]
    for rel in shipped + test_code:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text("class X {}")

    assert sorted(Project.load(root).source_files) == shipped
    assert sorted(Project.load(root, include_tests=True).source_files) == sorted(shipped + test_code)


def test_load_sample_app_keeps_sources_paths():
    project = Project.load(SAMPLE_APP)
    assert sorted(project.source_files) == [
        "Sources/AccessoryPairing.swift",
        "Sources/ChatViewController.swift",
        "Sources/NetworkManager.swift",
    ]


def _write_plist(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(plistlib.dumps(data))


def test_load_finds_plists_in_nested_target_folder(tmp_path):
    _write_plist(tmp_path / "App" / "Info.plist", {"CFBundleName": "App"})
    _write_plist(tmp_path / "App" / "App.entitlements", {"com.apple.developer.homekit": True})
    _write_plist(tmp_path / "App" / "PrivacyInfo.xcprivacy", {"NSPrivacyTracking": False})

    project = Project.load(tmp_path)

    assert project.info_plist == {"CFBundleName": "App"}
    assert project.entitlements == {"com.apple.developer.homekit": True}
    assert project.privacy_manifest_present is True
    assert project.privacy_manifest == {"NSPrivacyTracking": False}


def test_load_ignores_plists_in_excluded_and_test_dirs(tmp_path):
    for folder in ("Pods/Lib", "build/Gen", "AppTests", "App/Lib.framework"):
        _write_plist(tmp_path / folder / "Info.plist", {"CFBundleName": folder})
        _write_plist(tmp_path / folder / "PrivacyInfo.xcprivacy", {})
        _write_plist(tmp_path / folder / "X.entitlements", {"k": folder})

    project = Project.load(tmp_path)

    assert project.info_plist == {}
    assert project.entitlements == {}
    assert project.privacy_manifest_present is False


def test_load_prefers_root_and_shallowest_plist(tmp_path):
    _write_plist(tmp_path / "Info.plist", {"CFBundleName": "Root"})
    _write_plist(tmp_path / "App" / "Info.plist", {"CFBundleName": "Nested"})
    _write_plist(tmp_path / "App" / "Ext" / "Info.plist", {"CFBundleName": "Deep"})

    assert Project.load(tmp_path).info_plist == {"CFBundleName": "Root"}


def test_load_prefers_app_target_over_extension_targets(tmp_path):
    (tmp_path / "MyApp.xcodeproj").mkdir()
    _write_plist(tmp_path / "MyApp" / "Info.plist", {"CFBundleName": "MyApp"})
    _write_plist(tmp_path / "MyApp" / "MyApp.entitlements", {"k": "app"})
    # Sorts before "MyApp" alphabetically but is not named after the project.
    _write_plist(tmp_path / "Companion" / "Info.plist", {"CFBundleName": "Companion"})
    _write_plist(tmp_path / "Companion" / "Companion.entitlements", {"k": "companion"})
    _write_plist(tmp_path / "AppWidget" / "Info.plist", {"NSExtension": {}})
    _write_plist(tmp_path / "AppWidget" / "AppWidget.entitlements", {"k": "widget"})
    _write_plist(tmp_path / "AppWidget" / "PrivacyInfo.xcprivacy", {"NSPrivacyTracking": False})
    _write_plist(tmp_path / "AppClip" / "Info.plist", {"NSAppClip": {}})
    _write_plist(tmp_path / "AppClip" / "PrivacyInfo.xcprivacy", {})

    project = Project.load(tmp_path)

    assert project.info_plist == {"CFBundleName": "MyApp"}
    assert project.entitlements == {"k": "app"}
    # Only extension / App Clip targets have a manifest: the app has none.
    assert project.privacy_manifest_present is False


def test_load_ignores_local_packages_and_other_platform_targets(tmp_path):
    (tmp_path / "Packages" / "MyKit").mkdir(parents=True)
    (tmp_path / "Packages" / "MyKit" / "Package.swift").write_text("// swift-tools-version:5.9")
    _write_plist(tmp_path / "Packages" / "MyKit" / "Sources" / "MyKit" / "PrivacyInfo.xcprivacy", {})
    _write_plist(tmp_path / "MyApp Watch App" / "PrivacyInfo.xcprivacy", {})
    _write_plist(tmp_path / "Watch" / "Info.plist", {"WKApplication": True})
    _write_plist(tmp_path / "Watch" / "Watch.entitlements", {"k": "watch"})
    _write_plist(tmp_path / "Mac" / "Info.plist", {"LSMinimumSystemVersion": "13.0"})
    _write_plist(tmp_path / "macOS" / "PrivacyInfo.xcprivacy", {})
    _write_plist(tmp_path / "tvOS" / "Info.plist", {"CFBundleName": "TV"})

    project = Project.load(tmp_path)

    # The app generates its Info.plist and has no manifest of its own.
    assert project.info_plist == {}
    assert project.entitlements == {}
    assert project.privacy_manifest_present is False


def test_load_still_finds_app_plists_next_to_other_targets(tmp_path):
    (tmp_path / "Packages" / "MyKit").mkdir(parents=True)
    (tmp_path / "Packages" / "MyKit" / "Package.swift").write_text("// swift-tools-version:5.9")
    _write_plist(tmp_path / "Watch" / "Info.plist", {"WKApplication": True})
    _write_plist(tmp_path / "Shop" / "Info.plist", {"CFBundleName": "Shop"})
    _write_plist(tmp_path / "Shop" / "PrivacyInfo.xcprivacy", {"NSPrivacyTracking": False})

    project = Project.load(tmp_path)

    assert project.info_plist == {"CFBundleName": "Shop"}
    assert project.privacy_manifest == {"NSPrivacyTracking": False}


def test_load_sample_app_reads_root_plists():
    project = Project.load(SAMPLE_APP)
    assert project.info_plist == plistlib.loads((SAMPLE_APP / "Info.plist").read_bytes())
    assert project.entitlements == plistlib.loads((SAMPLE_APP / "entitlements.plist").read_bytes())
    assert project.privacy_manifest_present is True
