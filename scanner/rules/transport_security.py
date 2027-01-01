"""Guideline 2.1: App Transport Security exceptions in Info.plist that may need
a justification at App Review."""

from ..models import Finding

GUIDELINE = "2.1"

# If any of these is present, whatever its value, iOS 10+ and macOS 10.12+
# ignore NSAllowsArbitraryLoads and treat it as false.
OVERRIDING_KEYS = (
    "NSAllowsArbitraryLoadsInWebContent",
    "NSAllowsArbitraryLoadsForMedia",
    "NSAllowsLocalNetworking",
)


def check_transport_security(info_plist: dict):
    ats = info_plist.get("NSAppTransportSecurity")
    if not isinstance(ats, dict):
        return []
    findings = []
    overriding = [key for key in OVERRIDING_KEYS if key in ats]
    if ats.get("NSAllowsArbitraryLoads") is True and overriding:
        findings.append(Finding(
            guideline=GUIDELINE,
            title="ATS disabled only on older OS versions",
            confidence=0.4,
            evidence="NSAppTransportSecurity sets NSAllowsArbitraryLoads to true, but iOS 10+ and macOS 10.12+ "
            f"ignore it because {', '.join(overriding)} is also present.",
            fix="Remove NSAllowsArbitraryLoads if you do not support iOS 9 or macOS 10.11. "
            "Justified use is allowed: if you keep it, explain the reason in the App Review notes.",
            file="Info.plist",
        ))
    elif ats.get("NSAllowsArbitraryLoads") is True:
        findings.append(Finding(
            guideline=GUIDELINE,
            title="App Transport Security disabled for all connections",
            confidence=0.6,
            evidence="NSAppTransportSecurity sets NSAllowsArbitraryLoads to true.",
            fix="Remove NSAllowsArbitraryLoads and use HTTPS, or add a narrow NSExceptionDomains entry. "
            "Justified use is allowed (e.g. a web browser): explain the reason in the App Review notes.",
            file="Info.plist",
        ))
    domains = ats.get("NSExceptionDomains")
    if not isinstance(domains, dict):
        return findings
    for domain, settings in domains.items():
        if not isinstance(settings, dict) or settings.get("NSExceptionAllowsInsecureHTTPLoads") is not True:
            continue
        findings.append(Finding(
            guideline=GUIDELINE,
            title=f"Insecure HTTP allowed for '{domain}'",
            confidence=0.4,
            evidence=f"NSExceptionDomains sets NSExceptionAllowsInsecureHTTPLoads to true for '{domain}'.",
            fix=f"Serve '{domain}' over HTTPS and remove the exception. Justified use is allowed: "
            "if HTTP is unavoidable, explain the reason in the App Review notes.",
            file="Info.plist",
        ))
    return findings


def run(project):
    return check_transport_security(project.info_plist)
