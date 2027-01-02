"""Data model for the scanner: a Finding (a single rejection-risk hit) and a
Project (parsed view of the on-disk app being scanned)."""

import json
import plistlib
import shutil
import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from xml.parsers.expat import ExpatError

SOURCE_SUFFIXES = (".swift", ".m", ".h")

# Vendored or generated directories whose sources are not the app's own code.
EXCLUDED_DIRS = {"Pods", "Carthage", ".build", "build", "DerivedData", ".git", "node_modules"}

# Nested bundles carry their own Info.plist / privacy manifest, not the app's.
EMBEDDED_BUNDLE_SUFFIXES = {".framework", ".appex", ".bundle", ".xctest"}

# Info.plist keys that mark a source folder as an extension, App Clip,
# watchOS or macOS target rather than the iOS app itself.
OTHER_TARGET_PLIST_KEYS = {
    "NSExtension", "NSAppClip",
    "WKApplication", "WKWatchKitApp", "WKWatchOnly", "WKCompanionAppBundleIdentifier",
    "LSMinimumSystemVersion",
}
# Folder names Xcode's templates use for non-iOS targets.
OTHER_PLATFORM_DIRS = {"macOS", "tvOS", "watchOS", "visionOS"}
WATCH_DIR_MARKERS = ("Watch App", "WatchKit")

GUIDELINES_PATH = Path(__file__).parent / "ruleset" / "guidelines.json"


def is_test_source(rel_path: Path) -> bool:
    """True if a parent directory is named like an Xcode test target: Tests,
    UITests, MyAppTests, MyAppUITests. Case-sensitive, so Contests is not.
    `rel_path` must be relative to the scan root."""
    return any(part.endswith("Tests") for part in rel_path.parts[:-1])


@dataclass
class Finding:
    guideline: str
    title: str
    confidence: float  # 0.0 - 1.0
    evidence: str
    fix: str
    file: str = ""
    line: int = 0


@dataclass
class Project:
    root: Path
    info_plist: dict = field(default_factory=dict)
    entitlements: dict = field(default_factory=dict)
    privacy_manifest_present: bool = False
    privacy_manifest: dict = field(default_factory=dict)
    source_files: dict = field(default_factory=dict)  # relative path -> text

    @classmethod
    def load(cls, path, include_tests=False):
        """Load a Project from a directory, or from a .ipa file (unzipped
        in a temp dir and pointed at the first Payload/*.app bundle).
        Sources in test directories are skipped unless `include_tests`.

        For a .ipa, all data is read eagerly and the temp dir is deleted
        before returning; `root` is then the original .ipa path."""
        p = Path(path)

        if p.is_file() and p.suffix == ".ipa":
            tmp_dir = Path(tempfile.mkdtemp(prefix="scanner_ipa_"))
            try:
                with zipfile.ZipFile(p) as zf:
                    zf.extractall(tmp_dir)
                app_dirs = sorted((tmp_dir / "Payload").glob("*.app")) if (tmp_dir / "Payload").exists() else []
                if not app_dirs:
                    raise ValueError(f"No .app bundle found inside {path}")
                project = cls._load_dir(app_dirs[0], include_tests)
            finally:
                shutil.rmtree(tmp_dir, ignore_errors=True)
            project.root = p
            return project

        return cls._load_dir(p, include_tests)

    @classmethod
    def _load_dir(cls, root: Path, include_tests=False):
        info_plist = _load_plist(_find_file(root, ("Info.plist",)))
        entitlements = _load_plist(_find_file(root, ("entitlements.plist", "*.entitlements")))

        privacy_path = _find_file(root, ("PrivacyInfo.xcprivacy",))
        privacy_present = privacy_path is not None
        privacy_manifest = _load_plist(privacy_path) if privacy_present else {}

        source_files = {}
        for source_path in sorted(root.rglob("*")):
            if source_path.suffix not in SOURCE_SUFFIXES or not source_path.is_file():
                continue
            rel_path = source_path.relative_to(root)
            if any(part in EXCLUDED_DIRS for part in rel_path.parts[:-1]):
                continue
            if not include_tests and is_test_source(rel_path):
                continue
            source_files[str(rel_path)] = source_path.read_text(encoding="utf-8", errors="replace")

        return cls(
            root=root,
            info_plist=info_plist,
            entitlements=entitlements,
            privacy_manifest_present=privacy_present,
            privacy_manifest=privacy_manifest,
            source_files=source_files,
        )


def _find_file(root: Path, patterns):
    """Return the shallowest file under root (root itself first) matching any
    pattern. Ties at the same depth prefer a folder named after the project
    (an .xcodeproj stem or the root folder name), then pattern order and
    sorted path. Skips vendored dirs, test targets, embedded bundles
    (frameworks, extensions), extension / App Clip / watchOS / macOS target
    folders and local Swift packages in source, so their plists are not mistaken for the app's own. Returns
    None if nothing matches."""
    app_names = _app_target_names(root)
    extension_dirs = {}
    candidates = []
    for index, pattern in enumerate(patterns):
        for path in root.rglob(pattern):
            if not path.is_file():
                continue
            rel = path.relative_to(root)
            if any(
                d in EXCLUDED_DIRS or "Tests" in d or Path(d).suffix in EMBEDDED_BUNDLE_SUFFIXES
                for d in rel.parts[:-1]
            ):
                continue
            if any(
                _is_extension_dir(root.joinpath(*rel.parts[:i]), extension_dirs)
                for i in range(1, len(rel.parts))
            ):
                continue
            name_rank = 0 if len(rel.parts) == 1 or rel.parts[-2] in app_names else 1
            candidates.append((len(rel.parts), name_rank, index, str(rel), path))
    return min(candidates)[-1] if candidates else None


def _app_target_names(root: Path) -> set:
    """Likely names of the main app target: .xcodeproj stems and the root folder name."""
    names = {root.name}
    for proj in root.rglob("*.xcodeproj"):
        rel = proj.relative_to(root)
        if not any(d in EXCLUDED_DIRS for d in rel.parts[:-1]):
            names.add(proj.stem)
    return names


def _is_extension_dir(folder: Path, cache: dict) -> bool:
    """True if folder belongs to a target other than the iOS app: an app
    extension, App Clip, watchOS / macOS / tvOS / visionOS target, or a
    local Swift package (has its own Package.swift)."""
    if folder not in cache:
        plist = _safe_load_plist(folder / "Info.plist")
        cache[folder] = (
            any(key in plist for key in OTHER_TARGET_PLIST_KEYS)
            or folder.name in OTHER_PLATFORM_DIRS
            or any(marker in folder.name for marker in WATCH_DIR_MARKERS)
            or (folder / "Package.swift").is_file()
        )
    return cache[folder]


def _safe_load_plist(path: Path) -> dict:
    try:
        data = _load_plist(path) if path.is_file() else {}
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def _load_plist(path) -> dict:
    if path is None or not path.exists():
        return {}
    try:
        with open(path, "rb") as f:
            return plistlib.load(f)
    except (plistlib.InvalidFileException, ExpatError, ValueError) as exc:
        raise ValueError(f"could not parse {path}: {exc}") from exc


def load_guidelines() -> dict:
    """Static reference data: guideline id -> {title, text, rejection_rate}."""
    with open(GUIDELINES_PATH, encoding="utf-8") as f:
        return json.load(f)
