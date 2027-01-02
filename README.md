# Pre-Flight Compliance Scanner (Local MVP)

A CLI tool that statically scans an iOS app's source, `Info.plist`,
entitlements, and privacy manifest for patterns that commonly get App Store
submissions rejected — before you submit. Each finding includes the Apple
Review Guideline it maps to, a confidence score, the evidence line, and a
suggested fix.

This is a local MVP: no server, no App Store Connect API calls, no account
system. See `plan.md` for the full scope and rationale.

## What it checks

| Guideline | Check |
|---|---|
| 4.3 Spam | App display name stuffed with search keywords |
| 2.1 App Completeness | Force-unwrapped optionals and unhandled `try!` (crash-prone patterns) |
| 2.1 App Completeness | App Transport Security exceptions in `Info.plist` that may need a justification in the review notes: `NSAllowsArbitraryLoads`, or insecure HTTP allowed for a domain (justified use is allowed) |
| 5.1.1 Data Collection | Missing `PrivacyInfo.xcprivacy`, or a required-reason API (e.g. `UserDefaults`) used without a declared reason |
| 5.1.1 Data Collection | `Info.plist` `*UsageDescription` strings that are empty, under 10 characters, or placeholders (TODO, TBD, FIXME, placeholder, lorem ipsum) |
| 2.5.4 Background Services | `UIBackgroundModes` entries (audio, location, bluetooth-central, voip) with no matching API in source; skipped when there is no source (e.g. an `.ipa`) |
| 2.5.1 Software Requirements | Deprecated `UIWebView` referenced in source (ITMS-90809); suggests migrating to `WKWebView` |
| 2.5.6 Hardware/Accessory Use | Bluetooth or HomeKit APIs used without the matching `Info.plist` usage-description string |
| 1.2 User-Generated Content | Chat/comment/upload features found with no report/block/moderation logic anywhere in the project |
| 5.1.1(v) Account Deletion | Account sign-up code (`createUser`, `signUp`, `registerUser`, `createAccount`) with no in-app account deletion code anywhere in the project |
| 4.8 Login Services | Google/Facebook login SDKs used with no Sign in with Apple anywhere in the project (exemptions exist, so some findings are false positives) |

All detection is static pattern-matching over source/config text — there's
no binary disassembly, no code signing validation, and no LLM call involved.

## Requirements

Python 3.9+, standard library only. No `pip install` needed to run the
scanner. `pytest` is only required to run the test suite.

## Usage

Scan the included synthetic fixture app and print a findings table:

```sh
python3 -m scanner.cli scan sample_app/
```

The command exits non-zero if any high-confidence (≥ 0.6) finding is
present, so it's usable as a CI gate without any extra wiring.

Exit codes: `0` no failing findings, `1` at least one finding at or above
the `--fail-on` threshold, `2` the scan could not run (path not found,
malformed `Info.plist`/`.xcprivacy`/entitlements plist, or a corrupt `.ipa`).
In the `2` case a single `error: ...` line naming the file is printed to stderr.

Tune strictness with two flags (each takes a value from 0 to 1):

```sh
# Hide findings below 0.6 confidence (e.g. the 0.5 force-unwrap heuristic)
python3 -m scanner.cli scan sample_app/ --min-confidence 0.6

# Only fail the build on findings at or above 0.7 confidence (default: 0.6)
python3 -m scanner.cli scan sample_app/ --fail-on 0.7
```

`--min-confidence` (default 0.0) filters findings out of the table, JSON and
HTML output. `--fail-on` sets the exit-code threshold and only counts the
findings that are still reported after filtering.

Sources under a directory whose name is or ends with `Tests` (`Tests`,
`MyAppTests`, `MyAppUITests`; case-sensitive) are skipped, because test code
does not ship in the app. If your app ships code from such a directory, or you
want to scan the tests too, add `--include-tests`:

```sh
python3 -m scanner.cli scan path/to/MyApp --include-tests
```

To silence a finding you have reviewed, add a `preflight:ignore` comment on
the flagged line, or on its own line just above it (a trailing comment only
covers its own line). Add a guideline id to silence
only that guideline:

```swift
let url = URL(string: "https://example.com")!  // preflight:ignore 2.1

// preflight:ignore
let image = UIImage(named: "logo")!
```

This works only for findings in source files that have a line number.
Suppressions stay visible in the source, so code review can catch misuse.

Print findings as JSON instead of a table:

```sh
python3 -m scanner.cli scan sample_app/ --json
```

Write a SARIF 2.1.0 file for GitHub code scanning, so findings show up as
inline pull request annotations (`--min-confidence` applies here too):

```sh
python3 -m scanner.cli scan sample_app/ --sarif results.sarif
```

Run it from the repository root: file paths in the SARIF are prefixed with
the scanned folder relative to the current directory, which is what GitHub
needs to place annotations. Upload the file with
`github/codeql-action/upload-sarif`. Findings at 0.6 confidence or above are
reported as errors, lower ones as warnings.

Generate the static HTML "dashboard" view and open it in a browser:

```sh
python3 -m scanner.cli scan sample_app/ --out report.html
open report.html
```

You can also point it at a `.ipa` file — it will be unzipped to a temp
directory and scanned in place:

```sh
python3 -m scanner.cli scan MyApp.ipa
```

## Proving the detections are real, not noise

Copy `sample_app/` somewhere, fix each flagged issue (de-stuff the app name,
replace `try!`/force-unwraps with safe unwrapping, declare the
`UserDefaults` reason in `PrivacyInfo.xcprivacy`, add the Bluetooth/HomeKit
usage-description strings, add report/block methods), and re-scan — the
finding count drops to zero. This is the actual proof that the rules detect
meaningful issues rather than firing unconditionally.

## Running the tests

```sh
python3 -m pytest tests/
```

Each rule module has one test asserting it stays silent on a clean snippet
and one asserting it fires correctly on a known-bad snippet, plus a smoke
test for the JSON/HTML report rendering.

## Layout

```
scanner/
├── cli.py                 # argparse entry point (`scan <path> [--out report.html] [--json]`)
├── models.py               # Finding + Project (parses Info.plist/entitlements/xcprivacy/source)
├── report.py                # findings -> JSON / static HTML
├── ruleset/guidelines.json  # static Apple guideline reference data
└── rules/                   # one module per rejection-trigger category
sample_app/                  # synthetic fixture iOS project used for the demo
tests/                        # pytest suite
```
