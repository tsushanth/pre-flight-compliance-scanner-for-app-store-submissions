"""Guideline 2.5.1 / ITMS-90809: deprecated UIWebView still referenced in source."""

import re

from ..models import Finding

GUIDELINE = "2.5.1"

UIWEBVIEW = re.compile(r"\bUIWebView\b")


def _first_code_match(text: str):
    """Return (line number, raw line) of the first UIWebView not after a `//`."""
    for line_no, line in enumerate(text.splitlines(), start=1):
        match = UIWEBVIEW.search(line)
        if match and "//" not in line[:match.start()]:
            return line_no, line
    return None


def check_uiwebview(source_files: dict):
    findings = []
    for path, text in source_files.items():
        hit = _first_code_match(text)
        if not hit:
            continue
        line_no, line = hit
        findings.append(Finding(
            guideline=GUIDELINE,
            title="Deprecated UIWebView referenced",
            confidence=0.8,
            evidence=f"{path}:{line_no}: {line.strip()} "
            "(uploads that reference UIWebView are rejected with ITMS-90809).",
            fix="Migrate to WKWebView (import WebKit) and remove every UIWebView reference, "
            "including in vendored libraries.",
            file=path,
            line=line_no,
        ))
    return findings


def run(project):
    return check_uiwebview(project.source_files)
