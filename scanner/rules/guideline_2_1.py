"""Guideline 2.1 (App Completeness): static heuristics for crash-prone
patterns -- force unwraps and unhandled `try!` -- since we have no runtime
to actually reproduce a crash."""

import re

from ..models import Finding

GUIDELINE = "2.1"

TRY_BANG_PATTERN = re.compile(r"\btry!\s")
# Matches a force-unwrap `!` following an identifier/`)`/`]`, but not `!=`/`!==`.
FORCE_UNWRAP_PATTERN = re.compile(r"[A-Za-z0-9_\)\]]!(?!=)")
# Implicitly-unwrapped-optional type declarations (e.g. `var x: Foo!`) are an
# idiomatic pattern, not a force-unwrap-at-use-site crash risk -- skip them.
IUO_DECLARATION_PATTERN = re.compile(r"\b(var|let)\s+\w+\s*:\s*[\w<>\[\].]+!\s*$")


def _strip_comments_and_strings(line):
    """Blank out `//` comments and double-quoted string contents so `!` in
    prose (e.g. `print("Done!")`) isn't mistaken for a force-unwrap. Code
    inside `\\( )` interpolations is kept so real unwraps there still match."""
    out = []
    in_string = False
    interp_depth = 0  # paren depth inside a `\( )` interpolation
    i = 0
    while i < len(line):
        ch = line[i]
        if in_string and interp_depth == 0:
            if ch == "\\" and line[i + 1:i + 2] == "(":
                out.append("\\(")
                interp_depth = 1
                i += 2
                continue
            if ch == "\\":
                out.append("  ")
                i += 2
                continue
            if ch == '"':
                in_string = False
                out.append(ch)
            else:
                out.append(" ")
            i += 1
            continue
        if interp_depth:
            if ch == "(":
                interp_depth += 1
            elif ch == ")":
                interp_depth -= 1
        elif ch == '"':
            in_string = True
        elif line.startswith("//", i):
            break
        out.append(ch)
        i += 1
    return "".join(out)


def scan_source(filename, text):
    findings = []
    for line_no, raw_line in enumerate(text.splitlines(), start=1):
        line = _strip_comments_and_strings(raw_line)
        if IUO_DECLARATION_PATTERN.search(line):
            continue
        if TRY_BANG_PATTERN.search(line):
            findings.append(
                Finding(
                    guideline=GUIDELINE,
                    title="Unhandled `try!` can crash at runtime",
                    confidence=0.6,
                    evidence=raw_line.strip(),
                    fix="Replace `try!` with `try?` or a `do/catch` that "
                    "handles the error instead of trapping.",
                    file=filename,
                    line=line_no,
                )
            )
        elif FORCE_UNWRAP_PATTERN.search(line):
            findings.append(
                Finding(
                    guideline=GUIDELINE,
                    title="Force-unwrapped optional can crash at runtime",
                    confidence=0.5,
                    evidence=raw_line.strip(),
                    fix="Use optional binding (`if let`/`guard let`) or "
                    "nil-coalescing instead of force-unwrapping with `!`.",
                    file=filename,
                    line=line_no,
                )
            )
    return findings


def run(project):
    findings = []
    for path, text in project.source_files.items():
        findings.extend(scan_source(path, text))
    return findings
