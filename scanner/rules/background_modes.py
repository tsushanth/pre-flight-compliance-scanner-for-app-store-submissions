"""Guideline 2.5.4: UIBackgroundModes declared in Info.plist with no matching
API use in the app's source."""

import re

from ..models import Finding
from .usage_descriptions import _first_match

GUIDELINE = "2.5.4"

# Background mode -> source pattern that justifies it. Modes not listed here
# are skipped.
MODE_APIS = {
    "audio": ("AVAudioSession", "AVAudioPlayer", "AVPlayer"),
    "location": ("CLLocationManager",),
    "bluetooth-central": ("CBCentralManager",),
    "voip": ("PushKit", "CXProvider"),
}
MODE_EVIDENCE = {
    mode: re.compile("|".join(rf"\b{api}\b" for api in apis))
    for mode, apis in MODE_APIS.items()
}


def check_background_modes(source_files: dict, info_plist: dict):
    # An .ipa has no source to check against, so stay silent.
    if not source_files:
        return []
    modes = info_plist.get("UIBackgroundModes")
    if not isinstance(modes, list):
        return []
    findings = []
    for mode in dict.fromkeys(m for m in modes if isinstance(m, str)):
        pattern = MODE_EVIDENCE.get(mode)
        if pattern is None or _first_match(source_files, pattern):
            continue
        findings.append(Finding(
            guideline=GUIDELINE,
            title=f"Background mode '{mode}' declared but not used",
            confidence=0.5,
            evidence=f"UIBackgroundModes lists '{mode}' but no matching API "
            f"({', '.join(MODE_APIS[mode])}) was found in the source.",
            fix=f"Remove '{mode}' from UIBackgroundModes, or make sure the feature that needs it ships in this build.",
            file="Info.plist",
        ))
    return findings


def run(project):
    return check_background_modes(project.source_files, project.info_plist)
