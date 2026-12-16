"""Usage-description strings: flag Info.plist *UsageDescription values that
are empty, very short, or obvious placeholders."""

import re

from ..models import Finding

GUIDELINE = "5.1.1"
MIN_LENGTH = 10
PLACEHOLDER_PATTERN = re.compile(r"\b(todo|tbd|fixme|placeholder|lorem ipsum)\b", re.IGNORECASE)


def check_usage_strings(info_plist: dict):
    findings = []
    for key, value in info_plist.items():
        if not key.endswith("UsageDescription") or not isinstance(value, str):
            continue
        text = value.strip()
        if text and len(text) >= MIN_LENGTH and not PLACEHOLDER_PATTERN.search(text):
            continue
        findings.append(
            Finding(
                guideline=GUIDELINE,
                title="Empty or placeholder usage-description string",
                confidence=0.6,
                evidence=f"{key} = {value!r}",
                fix=f"Replace the {key} value with a sentence that explains the specific "
                "benefit the user gets from granting this permission.",
                file="Info.plist",
            )
        )
    return findings


def run(project):
    return check_usage_strings(project.info_plist)
