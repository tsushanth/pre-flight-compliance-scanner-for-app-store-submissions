"""Guideline 5.1.1 / ITMS-90683: privacy-sensitive APIs used without a
non-empty Info.plist purpose string."""

import re

from ..models import Finding

GUIDELINE = "5.1.1"

# (label, source pattern, required Info.plist key). Since iOS 11 every location
# user needs NSLocationWhenInUseUsageDescription; apps that request Always
# authorization also need NSLocationAlwaysAndWhenInUseUsageDescription. The
# legacy NSLocationAlwaysUsageDescription key satisfies neither.
PERMISSIONS = (
    ("Camera", re.compile(r"\bAVCaptureDevice\b|\bUIImagePickerController\b"),
     "NSCameraUsageDescription"),
    ("Microphone",
     re.compile(r"\bAVAudioRecorder\b|\.playAndRecord\b|\.setCategory\(\s*\.record\b|Category\.record\b"),
     "NSMicrophoneUsageDescription"),
    ("Location", re.compile(r"\bCLLocationManager\b"), "NSLocationWhenInUseUsageDescription"),
    ("Always location", re.compile(r"\brequestAlwaysAuthorization\b"),
     "NSLocationAlwaysAndWhenInUseUsageDescription"),
    ("Photo library", re.compile(r"\bPHPhotoLibrary\b"), "NSPhotoLibraryUsageDescription"),
    ("Contacts", re.compile(r"\bCNContactStore\b"), "NSContactsUsageDescription"),
)


def _has_purpose_string(info_plist: dict, key) -> bool:
    value = info_plist.get(key)
    return isinstance(value, str) and bool(value.strip())


def _first_match(source_files: dict, pattern):
    """Return (path, line, token) of the first match not on a `//` comment line."""
    for path, text in source_files.items():
        for match in pattern.finditer(text):
            line_start = text.rfind("\n", 0, match.start()) + 1
            if text[line_start:match.start()].lstrip().startswith("//"):
                continue
            return path, text.count("\n", 0, match.start()) + 1, match.group(0)
    return None


def check_usage_descriptions(source_files: dict, info_plist: dict):
    findings = []
    for label, pattern, key in PERMISSIONS:
        if _has_purpose_string(info_plist, key):
            continue
        hit = _first_match(source_files, pattern)
        if not hit:
            continue
        path, line_no, token = hit
        state = "blank" if key in info_plist else "missing"
        findings.append(Finding(
            guideline=GUIDELINE,
            title=f"{label} API used without a purpose string",
            confidence=0.7,
            evidence=f"{token} used in {path} but {key} is {state} in Info.plist "
            "(upload is rejected with ITMS-90683).",
            fix=f"Add a non-empty {key} to Info.plist explaining why the app needs {label.lower()} access.",
            file=path,
            line=line_no,
        ))
    return findings


def run(project):
    return check_usage_descriptions(project.source_files, project.info_plist)
