import base64, gzip, hashlib, json, plistlib, secrets, math
from copy import deepcopy
from datetime import datetime, timezone
from .seb_schema import DEFAULT_GUIDED, normalize_options
from urllib.parse import urlsplit
from django.conf import settings
from django.core import signing
from django.utils.crypto import constant_time_compare
from rest_framework.exceptions import PermissionDenied


def make_settings(delivery, options=None):
    base = settings.PUBLIC_ORIGIN
    quit_password = secrets.token_urlsafe(12)
    values = {
        "startURL": f"{base}/take/{delivery.id}",
        "sebConfigPurpose": 0,
        "startURLAppendQueryParameter": True,
        "examKeySalt": base64.b64encode(secrets.token_bytes(32)).decode(),
        "allowQuit": True,
        "hashedQuitPassword": hashlib.sha256(quit_password.encode()).hexdigest(),
        "hashedAdminPassword": hashlib.sha256(quit_password.encode()).hexdigest(),
        "quitURL": f"{base}/exam-exit/{delivery.id}",
        "quitURLConfirm": True,
        "browserWindowWebView": 3,
        "sendBrowserExamKey": True,
        "allowPreferencesWindow": False,
        "allowSwitchToApplications": False,
        "allowScreenSharing": False,
        "allowVideoCapture": False,
        "allowAudioCapture": False,
        "allowDownUploads": False,
        "enablePrintScreen": False,
        "enablePrivateClipboard": True,
        "enableJavaScript": True,
        "URLFilterEnable": True,
        "URLFilterEnableContentFilter": False,
        "urlFilterRegex": False,
        "URLFilterRules": [
            {
                "active": True,
                "regex": False,
                "action": 1,
                "expression": f"{base}/take/{delivery.id}*",
            },
            {
                "active": True,
                "regex": False,
                "action": 1,
                "expression": f"{base}/api/v1/*",
            },
            {
                "active": True,
                "regex": False,
                "action": 1,
                "expression": f"{base}/assets/*",
            },
            {
                "active": True,
                "regex": False,
                "action": 1,
                "expression": f"{base}/exam-exit/{delivery.id}",
            },
        ],
    }
    options = normalize_options(options or {})
    values.update(DEFAULT_GUIDED)
    values.update(options["settings"])
    values.update(options["advanced"])
    for modern, legacy in (("browserMediaCaptureCamera", "allowVideoCapture"), ("browserMediaCaptureMicrophone", "allowAudioCapture")):
        if modern not in options["settings"] and modern not in options["advanced"]:
            values[modern] = bool(values[legacy])
    from .question_system import requirements
    required = requirements(delivery.version.payload["questions"])
    if required["microphone"]:
        values.update(allowAudioCapture=True, browserMediaCaptureMicrophone=True)
    if required["camera"]:
        values.update(allowVideoCapture=True, browserMediaCaptureCamera=True)
    if required["file_upload"]:
        values.update(allowDownUploads=True, allowUploads=True, allowUploadsiOS=True, allowDownloads=False)
    if required["coding"]:
        values["URLFilterRules"].append({"active": True, "regex": False, "action": 1, "expression": f"{base}/code-editor.html"})
    values["URLFilterRules"] = (
        [
            {"active": True, "regex": False, "action": 0, "expression": url}
            for url in options["blocked_urls"]
        ]
        + values["URLFilterRules"]
        + [
            {"active": True, "regex": False, "action": 1, "expression": url}
            for url in options["allowed_urls"]
        ]
    )
    if "additionalResources" in values:
        values["additionalResources"] = [
            {
                **resource,
                "URL": resource["URL"].strip(),
                "identifier": str(index),
                "autoOpen": False,
                "resetSession": False,
                "additionalResources": [],
            }
            for index, resource in enumerate(values["additionalResources"])
        ]
    for resource in values.get("additionalResources", []):
        values["URLFilterRules"].append(
            {"active": True, "regex": False, "action": 1, "expression": resource["URL"]}
        )
    return values, quit_password


def canonical_settings(values):
    """Encode the SEB-JSON checksum representation, not ordinary escaped JSON."""

    def encode(value, root=False):
        if isinstance(value, dict):
            keys = sorted(value, key=lambda key: key.lower())
            if len({key.lower() for key in keys}) != len(keys):
                raise ValueError("SEB setting names must not differ only by case.")
            return (
                "{"
                + ",".join(
                    '"' + key + '":' + encode(value[key])
                    for key in keys
                    if not (root and key == "originatorVersion") and value[key] != {}
                )
                + "}"
            )
        if isinstance(value, list):
            return "[" + ",".join(encode(item) for item in value) + "]"
        if isinstance(value, bytes):
            value = base64.b64encode(value).decode("ascii")
        if isinstance(value, datetime):
            value = (
                (value if value.tzinfo else value.replace(tzinfo=timezone.utc))
                .astimezone(timezone.utc)
                .isoformat()
                .replace("+00:00", "Z")
            )
        if isinstance(value, str):
            return '"' + value + '"'
        if (
            type(value) not in (bool, int, float)
            or isinstance(value, float)
            and not math.isfinite(value)
        ):
            raise ValueError("Unsupported SEB plist value.")
        return json.dumps(value, separators=(",", ":"), allow_nan=False)

    return encode(values, root=True)


def config_key(values):
    return hashlib.sha256(canonical_settings(values).encode("utf-8")).hexdigest()


def regenerate(delivery, options, reset_password=False):
    previous = delivery.seb_settings
    values, password = make_settings(delivery, options)
    if not reset_password:
        for key in ("hashedQuitPassword", "hashedAdminPassword"):
            if key in previous:
                values[key] = previous[key]
    delivery.seb_settings = values
    delivery.seb_options = normalize_options(options)
    delivery.config_key = config_key(values)
    delivery.seb_config_revision += 1
    delivery.browser_keys = []
    return password if reset_password else None


def effective_preview(delivery):
    values = deepcopy(delivery.seb_settings)
    for key in (
        "hashedQuitPassword",
        "hashedAdminPassword",
        "examKeySalt",
        "configKeySalt",
    ):
        if key in values:
            values[key] = "[managed by ExaTest]"
    return values


def is_ready(delivery):
    return (
        not delivery.seb_required
        or bool(delivery.config_key and delivery.seb_settings)
        and (delivery.seb_verification_mode == "config" or bool(delivery.browser_keys))
    )


def config_bytes(delivery):
    values = dict(delivery.seb_settings)
    if "examKeySalt" in values:
        values["examKeySalt"] = base64.b64decode(values["examKeySalt"])
    return gzip.compress(b"plnd" + gzip.compress(plistlib.dumps(values)))


def launch_token(delivery):
    return signing.dumps(
        {"delivery_id": str(delivery.id), "revision": delivery.seb_config_revision},
        salt="seb-launch",
    )


def verify(request, delivery):
    if not delivery.seb_required:
        return
    proof = request.data.get("seb", {}) if isinstance(request.data, dict) else {}
    if isinstance(proof, str) and request.content_type.startswith("multipart/form-data"):
        try:
            proof = json.loads(proof)
        except (ValueError, TypeError):
            proof = None
    if not isinstance(proof, dict):
        raise PermissionDenied("Open this delivery in Safe Exam Browser to continue.")
    expected_url = f"{settings.PUBLIC_ORIGIN}/take/{delivery.id}"
    page = proof.get("url", "")
    if page != expected_url:
        raise PermissionDenied("Open this delivery in Safe Exam Browser to continue.")

    # JS proofs are hashed against the exam document. Header proofs are hashed
    # against the HTTP request URL; these URLs are not interchangeable.
    def matches(js_name, header_name, key):
        if js_name in proof:
            actual = proof[js_name]
            url = page
        else:
            actual = request.headers.get(header_name, "")
            url = settings.PUBLIC_ORIGIN + request.get_full_path()
        expected = hashlib.sha256((url + key).encode("utf-8")).hexdigest()
        return isinstance(actual, str) and constant_time_compare(actual, expected)

    if not is_ready(delivery) or not matches(
        "configKey", "X-SafeExamBrowser-ConfigKeyHash", delivery.config_key
    ):
        raise PermissionDenied(
            "SEB configuration is not approved. Reopen the latest test link in Safe Exam Browser."
        )
    if delivery.seb_verification_mode == "strict" and not any(
        matches("browserExamKey", "X-SafeExamBrowser-RequestHash", key)
        for key in delivery.browser_keys
    ):
        raise PermissionDenied(
            "This SEB client build is not approved for Strict verification. Ask your teacher to check the approved Browser Exam Keys."
        )
