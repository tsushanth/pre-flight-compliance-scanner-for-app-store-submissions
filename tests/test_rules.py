"""For each rule module: one clean-fixture case (silent) and one
violation-fixture case (fires with the expected guideline id and a
confidence score in [0, 1])."""

from scanner.rules import (
    account_deletion,
    background_modes,
    deprecated_apis,
    guideline_2_1,
    guideline_4_3,
    iot_device,
    login_services,
    privacy_manifest,
    transport_security,
    ugc_moderation,
    usage_descriptions,
    usage_strings,
)
from scanner.report import findings_to_html


def assert_valid_finding(finding, expected_guideline):
    assert finding.guideline == expected_guideline
    assert 0.0 <= finding.confidence <= 1.0


# -- guideline_4_3: keyword stuffing -----------------------------------------


def test_guideline_4_3_clean():
    assert guideline_4_3.check_name_keyword_stuffing("Simple Todo List") is None
    assert guideline_4_3.check_name_keyword_stuffing("") is None


def test_guideline_4_3_violation():
    finding = guideline_4_3.check_name_keyword_stuffing(
        "SuperApp - Photo, Camera, Filters, Editor, Collage"
    )
    assert finding is not None
    assert_valid_finding(finding, "4.3")


# -- guideline_2_1: crash-prone patterns -------------------------------------


def test_guideline_2_1_clean():
    text = "let x = 5\nif let y = optionalValue {\n    print(y)\n}\n"
    assert guideline_2_1.scan_source("Clean.swift", text) == []


def test_guideline_2_1_violation():
    text = (
        "let url = URL(string: raw)!\n"
        "let data = try! JSONDecoder().decode(Foo.self, from: raw)\n"
    )
    findings = guideline_2_1.scan_source("Bad.swift", text)
    assert len(findings) == 2
    for finding in findings:
        assert_valid_finding(finding, "2.1")


def test_guideline_2_1_ignores_iuo_declaration():
    text = "private var centralManager: CBCentralManager!\n"
    assert guideline_2_1.scan_source("Decl.swift", text) == []


def test_guideline_2_1_ignores_strings_and_comments():
    text = 'print("Hello!")\n// wow!\nlet s = "say \\"hi!\\" now"\n'
    assert guideline_2_1.scan_source("Strings.swift", text) == []


def test_guideline_2_1_still_flags_code_around_strings_and_comments():
    text = (
        "let x = foo! // ok\n"
        'print("value: \\(user!.name)")\n'
    )
    findings = guideline_2_1.scan_source("Mixed.swift", text)
    assert len(findings) == 2
    assert findings[0].evidence == "let x = foo! // ok"


# -- privacy_manifest ---------------------------------------------------------


def test_privacy_manifest_presence_clean():
    assert privacy_manifest.check_manifest_presence(True) is None


def test_privacy_manifest_presence_violation():
    finding = privacy_manifest.check_manifest_presence(False)
    assert finding is not None
    assert_valid_finding(finding, "5.1.1")


def test_privacy_manifest_declared_reasons_clean():
    source_files = {"Foo.swift": "UserDefaults.standard.set(1, forKey: \"x\")"}
    manifest = {
        "NSPrivacyAccessedAPITypes": [
            {"NSPrivacyAccessedAPIType": "NSPrivacyAccessedAPICategoryUserDefaults"}
        ]
    }
    assert privacy_manifest.check_declared_reasons(source_files, manifest) == []


def test_privacy_manifest_declared_reasons_violation():
    source_files = {"Foo.swift": "UserDefaults.standard.set(1, forKey: \"x\")"}
    manifest = {"NSPrivacyAccessedAPITypes": []}
    findings = privacy_manifest.check_declared_reasons(source_files, manifest)
    assert len(findings) == 1
    assert_valid_finding(findings[0], "5.1.1")


def test_privacy_manifest_tracking_domains_clean():
    manifest = {"NSPrivacyTracking": True, "NSPrivacyTrackingDomains": ["ads.example.com"]}
    assert privacy_manifest.check_tracking_domains(manifest) is None


def test_privacy_manifest_tracking_disabled_clean():
    manifest = {"NSPrivacyTracking": False, "NSPrivacyTrackingDomains": []}
    assert privacy_manifest.check_tracking_domains(manifest) is None


def test_privacy_manifest_tracking_domains_violation():
    for manifest in ({"NSPrivacyTracking": True}, {"NSPrivacyTracking": True, "NSPrivacyTrackingDomains": []}):
        finding = privacy_manifest.check_tracking_domains(manifest)
        assert finding is not None
        assert_valid_finding(finding, "5.1.1")
        assert finding.file == "PrivacyInfo.xcprivacy"
        assert finding.confidence == 0.6


# -- usage_strings ------------------------------------------------------------


def test_usage_strings_clean():
    info_plist = {
        "NSCameraUsageDescription": "We use the camera so you can scan receipts.",
        "CFBundleName": "",
    }
    assert usage_strings.check_usage_strings(info_plist) == []


def test_usage_strings_empty_violation():
    findings = usage_strings.check_usage_strings({"NSCameraUsageDescription": ""})
    assert len(findings) == 1
    assert_valid_finding(findings[0], "5.1.1")
    assert findings[0].file == "Info.plist"
    assert "NSCameraUsageDescription" in findings[0].evidence


def test_usage_strings_placeholder_violation():
    info_plist = {
        "NSCameraUsageDescription": "TODO",
        "NSMicrophoneUsageDescription": "Placeholder text for the microphone prompt",
        "NSLocationWhenInUseUsageDescription": "Uses it",
    }
    findings = usage_strings.check_usage_strings(info_plist)
    assert len(findings) == 3
    for finding in findings:
        assert_valid_finding(finding, "5.1.1")


# -- iot_device ---------------------------------------------------------------


def test_iot_device_bluetooth_clean():
    source_files = {"Foo.swift": "import CoreBluetooth\nlet x = CBCentralManager()"}
    info_plist = {"NSBluetoothAlwaysUsageDescription": "We use Bluetooth to pair."}
    assert iot_device.check_bluetooth_usage(source_files, info_plist) is None


def test_iot_device_bluetooth_violation():
    source_files = {"Foo.swift": "import CoreBluetooth\nlet x = CBCentralManager()"}
    finding = iot_device.check_bluetooth_usage(source_files, {})
    assert finding is not None
    assert_valid_finding(finding, "2.5.6")


def test_iot_device_homekit_clean():
    entitlements = {"com.apple.developer.homekit": True}
    info_plist = {"NSHomeKitUsageDescription": "We use HomeKit to control accessories."}
    assert iot_device.check_homekit_entitlement(entitlements, info_plist) is None


def test_iot_device_homekit_violation():
    entitlements = {"com.apple.developer.homekit": True}
    finding = iot_device.check_homekit_entitlement(entitlements, {})
    assert finding is not None
    assert_valid_finding(finding, "2.5.6")


# -- ugc_moderation -------------------------------------------------------------


def test_ugc_moderation_clean():
    source_files = {
        "Chat.swift": "func sendMessage(_ text: String) {}",
        "Moderation.swift": "func report(user id: String) {}",
    }
    assert ugc_moderation.check_moderation(source_files) == []


def test_ugc_moderation_violation():
    source_files = {"Chat.swift": "func sendMessage(_ text: String) {}"}
    findings = ugc_moderation.check_moderation(source_files)
    assert len(findings) == 1
    assert_valid_finding(findings[0], "1.2")


def test_ugc_moderation_recognised_forms_clean():
    for moderation in (
        "func reportUser(id: String) {}",
        "func blockUser(id: String) {}",
        "func flagContent(id: String) {}",
        "func didBlockUser(id: String) {}",
        "struct ReportContentView: View {}",
        'Button("Report") { send() }',
    ):
        source_files = {
            "Chat.swift": "func sendMessage(_ text: String) {}",
            "Moderation.swift": moderation,
        }
        assert ugc_moderation.check_moderation(source_files) == [], moderation


def test_ugc_moderation_unrelated_words_still_flagged():
    for other in (
        "// block until done",
        "wait() // then reportUser",
        "let blockOperation = BlockOperation()",
        "func reportProgress() {}",
    ):
        source_files = {"Chat.swift": f"{other}\nfunc sendMessage(_ text: String) {{}}"}
        findings = ugc_moderation.check_moderation(source_files)
        assert len(findings) == 1, other
        assert_valid_finding(findings[0], "1.2")
        assert (findings[0].file, findings[0].line) == ("Chat.swift", 2)
        assert findings[0].confidence == 0.55


def test_ugc_moderation_ignores_ugc_in_comments_and_strings():
    source_files = {"Home.swift": '// sendMessage later\nprint("sendMessage")'}
    assert ugc_moderation.check_moderation(source_files) == []


# -- account_deletion -----------------------------------------------------------


def test_account_deletion_no_signup_clean():
    source_files = {"Home.swift": "func showHome() {}"}
    assert account_deletion.check_account_deletion(source_files) == []


def test_account_deletion_clean():
    source_files = {
        "Auth.swift": "Auth.auth().createUser(withEmail: email, password: pw)",
        "Settings.swift": "func deleteAccount() {}",
    }
    assert account_deletion.check_account_deletion(source_files) == []


def test_account_deletion_violation():
    source_files = {"Auth.swift": "import FirebaseAuth\nAuth.auth().createUser(withEmail: email, password: pw)"}
    findings = account_deletion.check_account_deletion(source_files)
    assert len(findings) == 1
    assert_valid_finding(findings[0], "5.1.1")
    assert "account deletion" in findings[0].title
    assert (findings[0].file, findings[0].line) == ("Auth.swift", 2)
    assert findings[0].confidence == 0.5


# -- usage_descriptions -----------------------------------------------------------

USAGE_SOURCE = {
    "Loc.swift": "import CoreLocation\nlet manager = CLLocationManager()\n",
    "Cam.swift": "// AVCaptureDevice is not used here\nlet store = CNContactStore()\n",
}


def test_usage_descriptions_clean():
    info_plist = {
        "NSLocationWhenInUseUsageDescription": "Shows nearby stores.",
        "NSContactsUsageDescription": "Lets you invite friends.",
    }
    assert usage_descriptions.check_usage_descriptions(USAGE_SOURCE, info_plist) == []


def test_usage_descriptions_location_needs_when_in_use_key():
    # Only the Always / legacy keys present: NSLocationWhenInUseUsageDescription is still required.
    info_plist = {
        "NSLocationAlwaysAndWhenInUseUsageDescription": "Shows nearby stores.",
        "NSLocationAlwaysUsageDescription": "Shows nearby stores.",
        "NSContactsUsageDescription": "Lets you invite friends.",
    }
    findings = usage_descriptions.check_usage_descriptions(USAGE_SOURCE, info_plist)
    assert len(findings) == 1
    assert_valid_finding(findings[0], "5.1.1")
    assert "NSLocationWhenInUseUsageDescription" in findings[0].evidence


def test_usage_descriptions_always_location_needs_both_keys():
    source = {"Loc.swift": "let manager = CLLocationManager()\nmanager.requestAlwaysAuthorization()\n"}
    findings = usage_descriptions.check_usage_descriptions(
        source, {"NSLocationWhenInUseUsageDescription": "Shows nearby stores."})
    assert len(findings) == 1
    assert_valid_finding(findings[0], "5.1.1")
    assert (findings[0].file, findings[0].line) == ("Loc.swift", 2)
    assert "NSLocationAlwaysAndWhenInUseUsageDescription" in findings[0].evidence

    both = {
        "NSLocationWhenInUseUsageDescription": "Shows nearby stores.",
        "NSLocationAlwaysAndWhenInUseUsageDescription": "Alerts you near a store.",
    }
    assert usage_descriptions.check_usage_descriptions(source, both) == []


def test_usage_descriptions_violation_missing():
    info_plist = {"NSContactsUsageDescription": "Lets you invite friends."}
    findings = usage_descriptions.check_usage_descriptions(USAGE_SOURCE, info_plist)
    assert len(findings) == 1
    assert_valid_finding(findings[0], "5.1.1")
    assert (findings[0].file, findings[0].line) == ("Loc.swift", 2)


def test_usage_descriptions_violation_blank():
    info_plist = {
        "NSLocationWhenInUseUsageDescription": "Shows nearby stores.",
        "NSContactsUsageDescription": "   ",
    }
    findings = usage_descriptions.check_usage_descriptions(USAGE_SOURCE, info_plist)
    assert len(findings) == 1
    assert_valid_finding(findings[0], "5.1.1")
    assert (findings[0].file, findings[0].line) == ("Cam.swift", 2)


# -- background_modes ----------------------------------------------------------

AUDIO_PLIST = {"UIBackgroundModes": ["audio"]}


def test_background_modes_clean():
    source = {"Player.swift": "try AVAudioSession.sharedInstance().setCategory(.playback)\n"}
    assert background_modes.check_background_modes(source, AUDIO_PLIST) == []


def test_background_modes_violation():
    source = {"App.swift": "// AVAudioSession is not used\nlet x = 1\n"}
    findings = background_modes.check_background_modes(source, AUDIO_PLIST)
    assert len(findings) == 1
    assert_valid_finding(findings[0], "2.5.4")
    assert findings[0].file == "Info.plist"
    assert findings[0].confidence == 0.5
    assert "audio" in findings[0].title


def test_background_modes_skips_ipa_and_unknown_modes():
    # No source files (an .ipa): nothing to check against.
    assert background_modes.check_background_modes({}, AUDIO_PLIST) == []
    source = {"App.swift": "let x = 1\n"}
    assert background_modes.check_background_modes(source, {"UIBackgroundModes": ["fetch"]}) == []
    assert background_modes.check_background_modes(source, {}) == []
# -- login_services -------------------------------------------------------------


def test_login_services_clean():
    source_files = {
        "Login.swift": "GIDSignIn.sharedInstance.signIn(withPresenting: vc)\n",
        "Apple.swift": "let request = ASAuthorizationAppleIDProvider().createRequest()\n",
    }
    assert login_services.check_login_services(source_files) == []


def test_login_services_ignores_comment_lines():
    source_files = {"Login.swift": "// TODO: maybe add GIDSignIn later\nlet x = 1\n"}
    assert login_services.check_login_services(source_files) == []


def test_login_services_violation():
    source_files = {
        "Login.swift": "import UIKit\nGIDSignIn.sharedInstance.signIn(withPresenting: vc)\n"
    }
    findings = login_services.check_login_services(source_files)
    assert len(findings) == 1
    assert_valid_finding(findings[0], "4.8")
    assert (findings[0].file, findings[0].line) == ("Login.swift", 2)
    assert findings[0].confidence == 0.6
    assert "Exemptions exist" in findings[0].fix
    html = findings_to_html(findings, source="app/")
    assert "4.8 Login Services" in html


def test_login_services_ignores_app_own_login_manager():
    source_files = {
        "LoginManager.swift": "class LoginManager {\n"
        "    func login(email: String, password: String) {}\n}\n"
    }
    assert login_services.check_login_services(source_files) == []


def test_login_services_flags_facebook_login():
    source_files = {
        "Login.swift": "import UIKit\nimport FacebookLogin\nlet m = LoginManager()\n"
    }
    findings = login_services.check_login_services(source_files)
    assert len(findings) == 1
    assert_valid_finding(findings[0], "4.8")
    assert (findings[0].file, findings[0].line) == ("Login.swift", 2)
    assert findings[0].confidence == 0.6


# -- deprecated_apis: UIWebView (ITMS-90809) ----------------------------------


def test_deprecated_apis_clean():
    source = {"Web.swift": "import WebKit\nlet w = WKWebView()\n"}
    assert deprecated_apis.check_uiwebview(source) == []


def test_deprecated_apis_ignores_comments():
    source = {"Old.swift": "// migrated from UIWebView\nlet w = WKWebView() // was UIWebView\n"}
    assert deprecated_apis.check_uiwebview(source) == []


def test_deprecated_apis_violation():
    source = {"Web.swift": "import UIKit\n// UIWebView is gone\nlet w = UIWebView()\nlet v: UIWebView = w\n"}
    findings = deprecated_apis.check_uiwebview(source)
    assert len(findings) == 1
    assert_valid_finding(findings[0], "2.5.1")
    assert (findings[0].file, findings[0].line) == ("Web.swift", 3)
    assert findings[0].confidence == 0.8
    assert "WKWebView" in findings[0].fix


# -- transport_security -------------------------------------------------------


def check_ats(ats):
    return transport_security.check_transport_security({"NSAppTransportSecurity": ats})


def test_transport_security_clean():
    assert transport_security.check_transport_security({}) == []
    assert check_ats({"NSAllowsArbitraryLoads": False}) == []
    assert check_ats({"NSExceptionDomains": {
        "example.com": {"NSExceptionAllowsInsecureHTTPLoads": False},
    }}) == []


def test_transport_security_ignores_malformed_values():
    for ats in (None, True, "yes", ["NSAllowsArbitraryLoads"]):
        assert check_ats(ats) == []
    assert check_ats({"NSExceptionDomains": ["example.com"]}) == []
    assert check_ats({"NSExceptionDomains": {"example.com": True}}) == []


def test_transport_security_arbitrary_loads_violation():
    findings = check_ats({"NSAllowsArbitraryLoads": True})
    assert len(findings) == 1
    assert_valid_finding(findings[0], "2.1")
    assert findings[0].file == "Info.plist"
    assert findings[0].confidence == 0.6
    assert "Justified use is allowed" in findings[0].fix


def test_transport_security_arbitrary_loads_overridden_by_sibling_key():
    for key in (
        "NSAllowsArbitraryLoadsInWebContent",
        "NSAllowsArbitraryLoadsForMedia",
        "NSAllowsLocalNetworking",
    ):
        for value in (True, False):  # the key's presence matters, not its value
            findings = check_ats({"NSAllowsArbitraryLoads": True, key: value})
            assert len(findings) == 1
            assert_valid_finding(findings[0], "2.1")
            assert findings[0].title == "ATS disabled only on older OS versions"
            assert findings[0].file == "Info.plist"
            assert findings[0].confidence == 0.4  # below the default --fail-on threshold
            assert key in findings[0].evidence
            assert check_ats({key: value}) == []


def test_transport_security_exception_domain_violation():
    findings = check_ats({"NSExceptionDomains": {
        "legacy.example.com": {"NSExceptionAllowsInsecureHTTPLoads": True},
        "ok.example.com": {"NSIncludesSubdomains": True},
    }})
    assert len(findings) == 1
    assert_valid_finding(findings[0], "2.1")
    assert findings[0].file == "Info.plist"
    assert findings[0].confidence == 0.4
    assert "legacy.example.com" in findings[0].title
