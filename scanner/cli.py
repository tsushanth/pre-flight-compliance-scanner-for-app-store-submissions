"""argparse entry point: `python3 -m scanner.cli scan <path> [--out report.html]`"""

import argparse
import re
import sys
import zipfile
from pathlib import Path

from .models import Project
from .report import findings_to_html, findings_to_json, findings_to_sarif
from .rules import RULES

HIGH_CONFIDENCE_THRESHOLD = 0.6

# `// preflight:ignore` silences any finding; `// preflight:ignore 2.1` only 2.1.
# `ignore` must be followed by whitespace or end of line, and the id token runs
# to the next whitespace, so typos like `ignored`, `ignore-2.1` or `ignore 2.1-x`
# never act as a bare ignore.
SUPPRESS_PATTERN = re.compile(r"//\s*preflight:ignore(?:[ \t]+(\S+))?(?!\S)")


def confidence_value(text):
    """argparse type: a float in [0, 1]."""
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"invalid confidence value: {text!r}")
    if not 0.0 <= value <= 1.0:
        raise argparse.ArgumentTypeError(f"confidence must be between 0 and 1, got {text}")
    return value


def build_parser():
    parser = argparse.ArgumentParser(
        prog="scanner",
        description="Pre-Flight Compliance Scanner for App Store Submissions",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    scan_parser = subparsers.add_parser("scan", help="Scan an iOS app project for likely App Store rejection triggers")
    scan_parser.add_argument("path", help="Path to the app project directory (or a .ipa file)")
    scan_parser.add_argument("--out", help="Write an HTML report to this path", default=None)
    scan_parser.add_argument("--sarif", help="Write a SARIF 2.1.0 report to this path (GitHub code scanning)", default=None)
    scan_parser.add_argument("--json", action="store_true", help="Print findings as JSON instead of a table")
    scan_parser.add_argument(
        "--min-confidence",
        type=confidence_value,
        default=0.0,
        help="Only report findings with at least this confidence, 0 to 1 (default: 0.0)",
    )
    scan_parser.add_argument(
        "--fail-on",
        type=confidence_value,
        default=HIGH_CONFIDENCE_THRESHOLD,
        help=f"Exit non-zero if any reported finding has at least this confidence, 0 to 1 (default: {HIGH_CONFIDENCE_THRESHOLD})",
    )
    scan_parser.add_argument(
        "--include-tests",
        action="store_true",
        help="Also scan sources in test directories such as MyAppTests and MyAppUITests (skipped by default)",
    )

    return parser


def collect_findings(project):
    findings = []
    for rule in RULES:
        findings.extend(rule.run(project))
    findings = [f for f in findings if not is_suppressed(f, project)]
    findings.sort(key=lambda f: f.confidence, reverse=True)
    return findings


def is_suppressed(finding, project):
    """True if the finding's line carries a matching
    `// preflight:ignore [guideline]` comment, or the line above it holds
    nothing but such a comment (a trailing ignore on line N never silences
    line N+1). Findings without a line or outside the project's source files
    are never suppressed."""
    text = project.source_files.get(finding.file)
    if text is None or not finding.line:
        return False
    lines = text.splitlines()
    for line_no in (finding.line, finding.line - 1):
        if not 1 <= line_no <= len(lines):
            continue
        line = lines[line_no - 1]
        for match in SUPPRESS_PATTERN.finditer(line):
            if line_no != finding.line and line[: match.start()].strip():
                continue
            if match.group(1) in (None, finding.guideline):
                return True
    return False


TITLE_WIDTH = 50


def print_table(findings):
    if not findings:
        print("No likely rejection triggers found.")
        return

    header = f"{'GUIDELINE':<10}{'CONF':<6}{'TITLE':<{TITLE_WIDTH}}{'LOCATION'}"
    print(header)
    print("-" * len(header))
    for finding in findings:
        location = finding.file + (f":{finding.line}" if finding.line else "")
        title = finding.title
        if len(title) > TITLE_WIDTH - 1:
            title = title[: TITLE_WIDTH - 4] + "..."
        print(f"{finding.guideline:<10}{finding.confidence:<6.2f}{title:<{TITLE_WIDTH}}{location}")
        print(f"    evidence: {finding.evidence}")
        print(f"    fix:      {finding.fix}")
        print()


def sarif_base(path):
    """The scanned folder relative to the working directory (the repo root in
    CI), so SARIF paths resolve for GitHub annotations. Empty for an .ipa, or
    a folder outside the working directory."""
    target = Path(path).resolve()
    if not target.is_dir():
        return ""
    try:
        rel = target.relative_to(Path.cwd().resolve())
    except ValueError:
        return ""
    return "" if rel == Path(".") else rel.as_posix()


def run_scan(args):
    if not Path(args.path).exists():
        print(f"error: path not found: {args.path}", file=sys.stderr)
        return 2
    try:
        project = Project.load(args.path, include_tests=args.include_tests)
    except zipfile.BadZipFile as exc:
        print(f"error: not a valid .ipa file: {args.path}: {exc}", file=sys.stderr)
        return 2
    except (ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    findings = [f for f in collect_findings(project) if f.confidence >= args.min_confidence]

    if args.json:
        print(findings_to_json(findings))
    else:
        print_table(findings)

    if args.out:
        html_report = findings_to_html(findings, source=args.path)
        Path(args.out).write_text(html_report, encoding="utf-8")
        print(f"\nWrote HTML report to {args.out}")

    if args.sarif:
        sarif_report = findings_to_sarif(findings, base=sarif_base(args.path))
        Path(args.sarif).write_text(sarif_report, encoding="utf-8")
        print(f"\nWrote SARIF report to {args.sarif}", file=sys.stderr if args.json else sys.stdout)

    high_confidence_count = sum(1 for f in findings if f.confidence >= args.fail_on)
    return 1 if high_confidence_count else 0


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "scan":
        return run_scan(args)
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
