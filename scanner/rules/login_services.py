"""Guideline 4.8 (Login Services): third-party login SDKs (Google, Facebook)
used with no Sign in with Apple option anywhere in the project."""

import re

from ..models import Finding
from .guideline_2_1 import _strip_comments_and_strings

GUIDELINE = "4.8"

THIRD_PARTY_LOGIN_PATTERN = re.compile(
    r"\b(GIDSignIn|GoogleSignIn|FBSDKLoginKit|FBSDKLoginManager|FacebookLogin"
    r"|FBSDKLoginButton|FBLoginButton)\b"
)
APPLE_LOGIN_PATTERN = re.compile(
    r"\b(ASAuthorizationAppleIDProvider|SignInWithAppleButton|ASAuthorizationAppleIDButton)\b"
)


def check_login_services(source_files: dict):
    first_hit = None
    for path, text in source_files.items():
        for line_no, raw_line in enumerate(text.splitlines(), start=1):
            line = _strip_comments_and_strings(raw_line)
            if APPLE_LOGIN_PATTERN.search(line):
                return []
            if first_hit is None:
                match = THIRD_PARTY_LOGIN_PATTERN.search(line)
                if match:
                    first_hit = (path, line_no, match.group(0))
    if first_hit is None:
        return []

    path, line_no, token = first_hit
    return [
        Finding(
            guideline=GUIDELINE,
            title="Third-party login without Sign in with Apple",
            confidence=0.6,
            evidence=f"{token} found in {path}, but no Sign in with Apple "
            "(ASAuthorizationAppleIDProvider / SignInWithAppleButton) found "
            "anywhere in the project.",
            fix="Offer Sign in with Apple (or another login option meeting "
            "Guideline 4.8's privacy requirements) alongside third-party "
            "login. Exemptions exist (e.g. company-only accounts, education "
            "apps, clients for a specific third-party service); ignore this "
            "if one applies.",
            file=path,
            line=line_no,
        )
    ]


def run(project):
    return check_login_services(project.source_files)
