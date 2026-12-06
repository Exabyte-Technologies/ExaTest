"""Teacher-editable SEB settings, based on the official Config Keys specification.

This is a deliberately explicit registry: unknown client settings never silently
pretend to work. Platform support is displayed to teachers, not used as proof
of a client's build or authenticity.
"""

from copy import deepcopy
from urllib.parse import urlsplit
import fnmatch
import json
from django.conf import settings
from rest_framework.exceptions import ValidationError

SPEC_URL = (
    "https://safeexambrowser.org/developer/documents/SEB-Specification-ConfigKeys.pdf"
)
ALL = ["Windows", "macOS", "iOS/iPadOS"]
DESKTOP = ["Windows", "macOS"]
SCHEMA = {}


def option(
    key,
    label,
    kind="boolean",
    *,
    default=None,
    group="Advanced",
    platforms=None,
    values=None,
    minimum=None,
    maximum=None,
    help="",
    guided=False,
):
    SCHEMA[key] = dict(
        key=key,
        label=label,
        type=kind,
        default=default,
        group=group,
        platforms=platforms or ALL,
        values=values,
        minimum=minimum,
        maximum=maximum,
        help=help,
        guided=guided,
    )


option(
    "browserWindowAllowReload",
    "Allow reloading the exam",
    default=True,
    group="Navigation",
    guided=True,
)
option(
    "allowBrowsingBackForward",
    "Allow back and forward navigation",
    default=False,
    group="Navigation",
    guided=True,
)
option(
    "enablePrivateClipboard",
    "Keep the clipboard inside SEB",
    default=True,
    group="Writing tools",
    platforms=DESKTOP,
    help="Turning this off changes clipboard isolation; it does not guarantee access to another app's clipboard.",
    guided=True,
)
option(
    "allowSpellCheck",
    "Allow spell checking",
    default=False,
    group="Writing tools",
    guided=True,
)
option(
    "allowAudioCapture",
    "Allow microphone access",
    default=False,
    group="Media",
    help="The operating system may also require microphone permission.",
    guided=True,
)
option(
    "allowVideoCapture",
    "Allow camera access",
    default=False,
    group="Media",
    help="Enables recovery QR scanning where supported. Also maps to camera capture on modern macOS/iPad clients. Operating-system permission and HTTPS are required.",
    guided=True,
)
option("browserMediaCaptureCamera", "Modern Apple camera capture", default=False, group="Media", platforms=["macOS", "iOS/iPadOS"], help="Advanced override for modern Apple SEB clients; otherwise follows Allow camera access.")
option("browserMediaCaptureMicrophone", "Modern Apple microphone capture", default=False, group="Media", platforms=["macOS", "iOS/iPadOS"], help="Advanced override; otherwise follows Allow microphone access.")
option(
    "showTaskBar", "Show the SEB taskbar", default=True, group="Display", guided=True
)
option("showTime", "Show the clock", default=True, group="Display", guided=True)
option(
    "showReloadButton",
    "Show the reload button",
    default=False,
    group="Display",
    guided=True,
)
option(
    "allowedDisplaysMaxNumber",
    "Maximum connected displays",
    "integer",
    default=1,
    minimum=1,
    maximum=3,
    platforms=DESKTOP,
    group="Display",
    guided=True,
)
option(
    "allowQuit",
    "Allow supervisor-assisted quitting",
    default=True,
    group="Quitting",
    help="The generated supervisor password is still required for manual quitting.",
    guided=True,
)
option(
    "quitURLConfirm",
    "Confirm before exiting after submission",
    default=True,
    group="Quitting",
    guided=True,
)

for key, label, default, platforms in [
    ("enableZoomPage", "Allow page zoom", True, ALL),
    ("enableZoomText", "Allow text zoom", True, ALL),
    ("allowDictionaryLookup", "Allow dictionary lookup", False, ["macOS", "iOS/iPadOS"]),
    ("allowDictation", "Allow dictation", False, ["macOS", "iOS/iPadOS"]),
    ("allowSiri", "Allow Siri", False, ["macOS", "iOS/iPadOS"]),
    ("allowAirPlay", "Allow AirPlay", False, ["macOS", "iOS/iPadOS"]),
    ("allowDisplayMirroring", "Allow display mirroring", False, DESKTOP),
    ("allowScreenSharing", "Allow screen sharing", False, DESKTOP),
    (
        "allowSwitchToApplications",
        "Allow switching to permitted applications",
        False,
        DESKTOP,
    ),
    ("enableRightMouse", "Enable the context menu", False, DESKTOP),
    ("enablePrintScreen", "Allow Print Screen", False, ["Windows"]),
    ("allowVirtualMachine", "Allow virtual machines", False, DESKTOP),
    ("allowWlan", "Show Wi-Fi controls", False, DESKTOP),
    ("showInputLanguage", "Show keyboard language", False, DESKTOP),
    ("showMenuBar", "Show menu bar", False, ["macOS"]),
    ("enableBrowserWindowToolbar", "Show browser toolbar", False, ALL),
    ("newBrowserWindowAllowReload", "Allow reloading additional windows", True, ALL),
    (
        "newBrowserWindowNavigation",
        "Allow navigation in additional windows",
        False,
        ALL,
    ),
    ("blockPopUpWindows", "Block pop-up windows", True, ALL),
    ("enableLogging", "Enable client logging", True, ALL),
    ("createNewDesktop", "Create a separate exam desktop", True, ["Windows"]),
    ("enableAltTab", "Allow Alt-Tab", False, ["Windows"]),
    ("enableAltF4", "Allow Alt-F4", False, ["Windows"]),
    ("enableCtrlEsc", "Allow Ctrl-Esc", False, ["Windows"]),
    ("enableEsc", "Allow Escape", False, ["Windows"]),
    ("enableStartMenu", "Allow Start menu", False, ["Windows"]),
    ("touchOptimized", "Optimize for touch", False, ["Windows"]),
    ("forceAppFolderInstall", "Require installation in Applications", True, ["macOS"]),
    ("allowedDisplayBuiltin", "Allow the built-in display", True, DESKTOP),
]:
    option(key, label, default=default, platforms=platforms)
option(
    "browserWindowShowURL",
    "Show the page URL",
    "integer",
    default=0,
    values=[0, 1, 2, 3],
    help="0 never, 1 on load errors, 2 before the page title, 3 always.",
)
option(
    "logLevel",
    "Client log level",
    "integer",
    default=2,
    values=[0, 1, 2, 3, 4],
    help="0 errors, 1 warnings, 2 information, 3 debug, 4 verbose.",
)
option(
    "browserViewMode",
    "Browser window mode",
    "integer",
    default=0,
    values=[0, 1, 2],
    help="0 window, 1 fullscreen, 2 touch mode.",
)
option(
    "mainBrowserWindowPositioning",
    "Main window positioning",
    "integer",
    default=1,
    values=[0, 1, 2],
    platforms=DESKTOP,
)
for key, label in [
    ("mainBrowserWindowWidth", "Main window width"),
    ("mainBrowserWindowHeight", "Main window height"),
    ("newBrowserWindowByLinkWidth", "Additional window width"),
    ("newBrowserWindowByLinkHeight", "Additional window height"),
]:
    option(key, label, "dimension", default="100%", platforms=DESKTOP)
option(
    "taskBarHeight",
    "Taskbar height",
    "integer",
    default=40,
    minimum=24,
    maximum=120,
    platforms=["Windows"],
)
option(
    "additionalResources",
    "Additional web resources",
    "resources",
    default=[],
    platforms=["Windows"],
    help="Array of {active, title, URL} objects. Web resources only; no embedded files or application deployment.",
)

PROTECTED = {
    "startURLAppendQueryParameter",
    "startURL",
    "quitURL",
    "sebConfigPurpose",
    "examKeySalt",
    "configKeySalt",
    "originatorVersion",
    "browserWindowWebView",
    "sendBrowserExamKey",
    "enableJavaScript",
    "enableSebBrowser",
    "allowPreferencesWindow",
    "hashedQuitPassword",
    "hashedAdminPassword",
    "URLFilterEnable",
    "URLFilterEnableContentFilter",
    "URLFilterRules",
    "urlFilterRegex",
    "allowDownUploads",
    "allowDownloads",
    "allowUploads",
    "allowUploadsiOS",
    "removeBrowserProfile",
    "removeLocalStorage",
    "sebServerURL",
    "sebServerFallback",
    "sebMode",
}
DEFAULT_GUIDED = {
    key: value["default"] for key, value in SCHEMA.items() if value["guided"]
}


def validate_value(key, value):
    spec = SCHEMA.get(key)
    if key in PROTECTED:
        raise ValidationError(
            {key: f"{key} is managed by ExaTest and cannot be overridden."}
        )
    if not spec:
        raise ValidationError(
            {
                key: f"{key} is not a supported SEB setting. See the supported settings reference."
            }
        )
    kind = spec["type"]
    valid = (
        type(value) is bool
        if kind == "boolean"
        else (
            type(value) is int
            if kind == "integer"
            else (
                isinstance(value, str)
                if kind == "dimension"
                else isinstance(value, list)
            )
        )
    )
    if not valid:
        raise ValidationError({key: f"{key} must use type {kind}."})
    if spec["values"] is not None and value not in spec["values"]:
        raise ValidationError({key: f"Choose one of {spec['values']}."})
    if kind == "integer" and (
        spec["minimum"] is not None
        and value < spec["minimum"]
        or spec["maximum"] is not None
        and value > spec["maximum"]
    ):
        raise ValidationError(
            {key: f"Value must be between {spec['minimum']} and {spec['maximum']}."}
        )
    if kind == "dimension":
        import re

        if (
            not re.fullmatch(r"(?:[1-9]\d{0,3}|100)%?", value)
            or value.endswith("%")
            and int(value[:-1]) > 100
        ):
            raise ValidationError(
                {
                    key: "Enter positive pixels (up to 9999) or a percentage from 1% to 100%."
                }
            )
    if kind == "resources":
        if len(value) > 20:
            raise ValidationError({key: "At most 20 web resources are supported."})
        for item in value:
            if (
                not isinstance(item, dict)
                or set(item) - {"active", "title", "URL"}
                or type(item.get("active", True)) is not bool
                or not isinstance(item.get("title"), str)
                or not item["title"].strip()
                or len(item["title"]) > 100
            ):
                raise ValidationError(
                    {
                        key: "Each resource needs a title and URL; active is an optional boolean."
                    }
                )
            validate_url(item.get("URL"))
    return deepcopy(value)


def validate_url(value, blocked=False):
    if not isinstance(value, str) or not value.strip() or len(value) > 2048:
        raise ValidationError(
            "Website rules need a web URL of at most 2,048 characters."
        )
    if any(ord(c) < 32 or c == "\\" for c in value):
        raise ValidationError(
            "Website rules cannot contain control characters or backslashes."
        )
    value = value.strip()
    try:
        parsed = urlsplit(value)
        hostname = parsed.hostname
        if (
            parsed.scheme not in ("http", "https")
            or not hostname
            or parsed.username
            or parsed.password
            or parsed.fragment
            or parsed.port is not None
            and not 1 <= parsed.port <= 65535
        ):
            raise ValueError()
    except ValueError:
        raise ValidationError(
            "Website rules must use http:// or https:// and cannot contain credentials or fragments."
        )
    if blocked and fnmatch.fnmatchcase(
        urlsplit(settings.PUBLIC_ORIGIN).hostname.lower(), hostname.lower()
    ):
        raise ValidationError(
            "A blocked website rule cannot match the ExaTest host; exam resources must remain accessible."
        )
    return value


def normalize_options(options):
    if not isinstance(options, dict) or set(options) - {
        "settings",
        "advanced",
        "allowed_urls",
        "blocked_urls",
    }:
        raise ValidationError(
            "SEB options must contain settings, advanced, allowed_urls, or blocked_urls."
        )
    result = {"settings": {}, "advanced": {}, "allowed_urls": [], "blocked_urls": []}
    for section in ("settings", "advanced"):
        values = options.get(section, {})
        if not isinstance(values, dict) or len(values) > len(SCHEMA):
            raise ValidationError(
                f"{section} must be an object of supported SEB settings."
            )
        for key, value in values.items():
            if section == "settings" and key in SCHEMA and not SCHEMA[key]["guided"]:
                raise ValidationError(
                    {key: "Use the advanced editor for this setting."}
                )
            result[section][key] = validate_value(key, value)
    for name in ("allowed_urls", "blocked_urls"):
        rules = options.get(name, [])
        if not isinstance(rules, list) or len(rules) > 50:
            raise ValidationError(
                "At most 50 allowed and 50 blocked website rules are supported."
            )
        result[name] = list(
            dict.fromkeys(
                validate_url(value, name == "blocked_urls") for value in rules
            )
        )
    if len(json.dumps(result, ensure_ascii=False)) > 65536:
        raise ValidationError("SEB options exceed the 64 KB limit.")
    return result


def schema_data():
    return {
        "version": 1,
        "source": SPEC_URL,
        "settings": list(SCHEMA.values()),
        "protected_keys": sorted(PROTECTED),
        "defaults": {
            "settings": deepcopy(DEFAULT_GUIDED),
            "advanced": {},
            "allowed_urls": [],
            "blocked_urls": [],
        },
    }
