"""Privacy manifest gaps: PrivacyInfo.xcprivacy presence, plus a check that
"required reason" APIs used in source are actually declared with a reason."""

import re

from ..models import Finding

GUIDELINE = "5.1.1"

# A small slice of Apple's "required reason" API categories -- enough to
# demonstrate the source-vs-manifest cross-check without cataloguing all of
# Apple's required-reason API list.
API_PATTERNS = {
    "UserDefaults": re.compile(r"\bUserDefaults\b"),
}
API_CATEGORY = {
    "UserDefaults": "NSPrivacyAccessedAPICategoryUserDefaults",
}

# Apple's required-reason API categories and the reason codes approved for each.
# Apple may add codes; keep this table in sync with its current list:
# https://developer.apple.com/documentation/bundleresources/describing-use-of-required-reason-api
APPROVED_REASONS = {
    "NSPrivacyAccessedAPICategoryFileTimestamp": ("DDA9.1", "C617.1", "3B52.1", "0A2A.1"),
    "NSPrivacyAccessedAPICategorySystemBootTime": ("35F9.1", "8FFB.1", "3D61.1"),
    "NSPrivacyAccessedAPICategoryDiskSpace": ("85F4.1", "E174.1", "7D9E.1", "B728.1"),
    "NSPrivacyAccessedAPICategoryActiveKeyboards": ("3EC4.1", "54BD.1"),
    "NSPrivacyAccessedAPICategoryUserDefaults": ("CA92.1", "1C8F.1", "C56D.1", "AC6B.1"),
}


def _declared_entries(manifest: dict):
    """The well-formed (dict) NSPrivacyAccessedAPITypes entries."""
    entries = manifest.get("NSPrivacyAccessedAPITypes")
    if not isinstance(entries, list):
        return []
    return [entry for entry in entries if isinstance(entry, dict)]


def check_manifest_presence(present: bool):
    if present:
        return None
    return Finding(
        guideline=GUIDELINE,
        title="Missing PrivacyInfo.xcprivacy",
        confidence=0.7,
        evidence="No PrivacyInfo.xcprivacy file found in the app bundle.",
        fix="Add a PrivacyInfo.xcprivacy file declaring data collection "
        "and any required-reason API usage.",
        file="PrivacyInfo.xcprivacy",
    )


def check_declared_reasons(source_files: dict, manifest: dict):
    declared_types = {
        entry.get("NSPrivacyAccessedAPIType")
        for entry in _declared_entries(manifest)
        if isinstance(entry.get("NSPrivacyAccessedAPIType"), str)
    }

    findings = []
    for api_name, pattern in API_PATTERNS.items():
        category = API_CATEGORY[api_name]
        if category in declared_types:
            continue
        for path, text in source_files.items():
            match = pattern.search(text)
            if not match:
                continue
            line_no = text.count("\n", 0, match.start()) + 1
            findings.append(
                Finding(
                    guideline=GUIDELINE,
                    title=f"{api_name} used without a declared privacy-manifest reason",
                    confidence=0.6,
                    evidence=f"{api_name} is used in source but "
                    f"{category} is not declared in PrivacyInfo.xcprivacy.",
                    fix=f"Add an NSPrivacyAccessedAPITypes entry for {category} "
                    "with an approved reason code, or remove the API usage.",
                    file=path,
                    line=line_no,
                )
            )
            break  # one finding per undeclared API is enough signal
    return findings


def check_reason_codes(manifest: dict):
    """Validate each declared entry; at most one finding per entry."""
    findings = []
    for entry in _declared_entries(manifest):
        category = entry.get("NSPrivacyAccessedAPIType")
        reasons = entry.get("NSPrivacyAccessedAPITypeReasons")
        confidence = 0.7
        if not isinstance(category, str) or category not in APPROVED_REASONS:
            confidence = 0.4  # may be a category newer than our table
            title = "Unknown required-reason API category"
            evidence = f"NSPrivacyAccessedAPIType is {category!r}, not a known category."
            fix = "Use a category name from Apple's current required-reason API list."
        elif not isinstance(reasons, list) or not reasons:
            title = "Required-reason API declared without a reason code"
            evidence = f"{category} has no NSPrivacyAccessedAPITypeReasons values."
            fix = (
                f"Add a reason code for {category} that matches your usage, "
                "from Apple's current required-reason API list."
            )
        else:
            bad = [str(code) for code in reasons if code not in APPROVED_REASONS[category]]
            if not bad:
                continue
            title = "Reason code not approved for its API category"
            evidence = f"{category} declares {', '.join(bad)}, not approved for that category."
            fix = (
                f"Replace {', '.join(bad)} with a code listed for {category} "
                "in Apple's current required-reason API list."
            )
        findings.append(
            Finding(
                guideline=GUIDELINE,
                title=title,
                confidence=confidence,
                evidence=evidence,
                fix=fix,
                file="PrivacyInfo.xcprivacy",
            )
        )
    return findings


def check_tracking_domains(manifest: dict):
    if manifest.get("NSPrivacyTracking") is not True:
        return None
    if manifest.get("NSPrivacyTrackingDomains"):
        return None
    return Finding(
        guideline=GUIDELINE,
        title="NSPrivacyTracking enabled without NSPrivacyTrackingDomains",
        confidence=0.6,
        evidence="PrivacyInfo.xcprivacy sets NSPrivacyTracking to true but "
        "lists no NSPrivacyTrackingDomains.",
        fix="List every domain used for tracking in NSPrivacyTrackingDomains, "
        "or set NSPrivacyTracking to false if the app does not track.",
        file="PrivacyInfo.xcprivacy",
    )


def run(project):
    absence = check_manifest_presence(project.privacy_manifest_present)
    if absence:
        return [absence]
    findings = []
    tracking = check_tracking_domains(project.privacy_manifest)
    if tracking:
        findings.append(tracking)
    findings.extend(check_declared_reasons(project.source_files, project.privacy_manifest))
    findings.extend(check_reason_codes(project.privacy_manifest))
    return findings
