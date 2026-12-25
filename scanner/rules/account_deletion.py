"""Guideline 5.1.1(v) (Account Deletion): account sign-up code detected
without any visible in-app account deletion code anywhere in the project."""

import re

from ..models import Finding

GUIDELINE = "5.1.1"

SIGNUP_PATTERN = re.compile(
    r"\b(createUser|signUp|registerUser|createAccount)", re.IGNORECASE
)
DELETION_PATTERN = re.compile(
    r"\b(deleteAccount|deleteUser|removeAccount|delete\s+account)|user\??\.delete\b",
    re.IGNORECASE,
)


def check_account_deletion(source_files: dict):
    signup_hit = None
    for path, text in source_files.items():
        match = SIGNUP_PATTERN.search(text)
        if match:
            signup_hit = (path, text, match)
            break
    if not signup_hit:
        return []

    for text in source_files.values():
        if DELETION_PATTERN.search(text):
            return []

    path, text, match = signup_hit
    line_no = text.count("\n", 0, match.start()) + 1
    return [
        Finding(
            guideline=GUIDELINE,
            title="Account sign-up without in-app account deletion",
            confidence=0.5,
            evidence=f"{match.group(0)} found in {path}, but no account "
            "deletion logic found anywhere in the project.",
            fix="Apps that support account creation must let users start "
            "deletion of their account from within the app, per Guideline "
            "5.1.1(v). Add a discoverable 'Delete Account' option (a link to "
            "a web page alone is not enough unless it completes deletion).",
            file=path,
            line=line_no,
        )
    ]


def run(project):
    return check_account_deletion(project.source_files)
