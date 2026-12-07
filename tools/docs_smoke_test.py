#!/usr/bin/env python3
"""Read-only HTTP checks of built public docs and their scoped security headers."""
import argparse
import base64
import hashlib
import json
import re
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, build_opener, urlopen


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def run(origin):
    def read(path, expected=200):
        try:
            with urlopen(origin + path, timeout=30) as r:
                data = r.read()
                status = r.status
                headers = r.headers
        except HTTPError as r:
            data = r.read()
            status = r.code
            headers = r.headers
        assert status == expected, (path, status)
        return data, headers

    try:
        build_opener(NoRedirect).open(origin + "/docs", timeout=30)
        raise AssertionError("/docs must redirect to /docs/")
    except HTTPError as response:
        assert response.code == 308
        assert response.headers["Location"] == "/docs/"
        response.close()

    home, _ = read("/docs/")
    assert b"ExaTest documentation</title>" in home and b'id="root"' not in home
    index = json.loads(read("/docs/search-index.json")[0])
    for page in index:
        data, headers = read(page["url"])
        html = data.decode()
        assert 'id="content"' in html
        assert html.count("<!--Start of Tawk.to Script-->") == 1
        assert re.search(r"<!--End of Tawk.to Script-->\s*</body>", html)
        inline = re.search(
            r'<script type="text/javascript">([\s\S]*?)</script>', html
        ).group(1)
        digest = base64.b64encode(hashlib.sha256(inline.encode()).digest()).decode()
        policies = headers.get_all("Content-Security-Policy", [])
        assert len(policies) == 1, (page["url"], policies)
        policy = policies[0]
        assert "'sha256-" + digest + "'" in policy
        assert "frame-ancestors 'self'" in policy
        assert "script-src 'self' 'sha256-" in policy and "unsafe-eval" not in policy
    for path in ["/", "/login", "/help", "/take/example", "/api/v1/health"]:
        data, headers = read(path)
        assert b"Tawk_API" not in data and b"embed.tawk.to" not in data
        assert "tawk.to" not in headers["Content-Security-Policy"]
        assert "frame-ancestors 'none'" in headers["Content-Security-Policy"]
        assert "frame-src 'self'" in headers["Content-Security-Policy"]
    missing, _ = read("/docs/no-such-guide/", 404)
    assert b"Page not found" in missing and b'id="root"' not in missing
    missing_asset, _ = read("/docs/assets/no-such-file.js", 404)
    assert b'id="root"' not in missing_asset
    for file, kind in [
        ("favicon.svg", "image/svg+xml"),
        ("favicon.ico", "image/"),
        ("apple-touch-icon.png", "image/png"),
        ("docs/assets/screens/proctor.webp", "image/webp"),
        ("docs/assets/lifecycle.svg", "image/svg+xml"),
        ("docs/assets/docs.css", "text/css"),
        ("docs/assets/docs.js", "text/javascript"),
        ("docs/search-index.json", "application/json"),
    ]:
        data, headers = read("/" + file)
        assert len(data) > 100 and headers["Content-Type"].startswith(kind)
    root = read("/")[0].decode()
    scripts = re.findall(r'<script[^>]*src="([^"]+)"', root)
    for script in scripts:
        body, _ = read(script)
        assert b"embed.tawk.to" not in body
    return {
        "passed": True,
        "pages": len(index),
        "docs_redirect_and_static_routing": True,
        "docs_only_tawk": True,
        "csp_hashes": True,
        "same_origin_docs_framing": True,
        "app_framing_restricted": True,
        "docs_404": True,
        "favicon_and_visual_assets": True,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    args = parser.parse_args()
    print(json.dumps(run(args.origin.rstrip("/")), indent=2))
