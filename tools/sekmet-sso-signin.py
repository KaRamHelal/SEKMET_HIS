#!/usr/bin/env python3
"""Sign one managed SEKMET profile into one SSO application through its real flow.

Odoo, OpenMRS, SENAITE and Superset each create a Keycloak user, and map its
roles from the token, only at that user's first sign-in. The release lifecycle
therefore performs exactly that sign-in through each public URL and the
Keycloak provider it redirects to, then reads the application's own session
identity back (HIS-0020 D211, D217). The password arrives only through
SRX_SIGNIN_PASSWORD and is never printed.
"""
from __future__ import annotations

import html.parser
import http.cookiejar
import json
import os
from pathlib import Path
import sys
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parent.parent


def _configured_env() -> dict[str, str]:
    values: dict[str, str] = {}
    primary = Path(os.environ.get("SRX_PRIMARY_ROOT", str(ROOT)))
    for candidate in (ROOT / "deploy/golden.env", primary / "deploy/site.env"):
        if not candidate.is_file():
            continue
        for line in candidate.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            values[k.strip()] = v.strip()
    return values


# application -> (public URL override var, hostname var, fallback host, sign-in path)
APPLICATIONS = {
    "odoo": ("ODOO_PUBLIC_URL", "ODOO_HOSTNAME", "sekmet-erp.example.org", "/web/login"),
    "openmrs": ("O3_PUBLIC_URL", "O3_HOSTNAME", "sekmet-clinical.example.org", "/openmrs/oauth2login"),
    "senaite": ("SENAITE_PUBLIC_URL", "SENAITE_HOSTNAME", "sekmet-lims.example.org", "/"),
    "superset": ("SUPERSET_PUBLIC_URL", "SUPERSET_HOSTNAME", "sekmet-analytics.example.org", "/login/keycloak"),
}


class LoginForm(html.parser.HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.action: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag == "form" and values.get("id") == "kc-form-login":
            self.action = values.get("action")


class KeepRedirects(urllib.request.HTTPRedirectHandler):
    # Redirects are followed explicitly so every hop stays bounded and visible.
    def redirect_request(self, *args, **kwargs):
        return None


def fail(application: str, profile: str, reason: str) -> None:
    print(f"SEKMET_SSO_SIGNIN=FAIL application={application} profile={profile} reason={reason}", file=sys.stderr)
    raise SystemExit(1)


def main() -> None:
    if len(sys.argv) != 4 or sys.argv[1] not in APPLICATIONS:
        raise SystemExit(f"usage: sekmet-sso-signin.py {{{'|'.join(APPLICATIONS)}}} <profile> <username>")
    application, profile, username = sys.argv[1:]
    password = os.environ.pop("SRX_SIGNIN_PASSWORD", "")
    if not password:
        fail(application, profile, "password-absent")
    expected_email = os.environ.get("SRX_SIGNIN_EXPECTED_LOGIN", "")
    variable, host_var, fallback_host, start = APPLICATIONS[application]
    cfg = _configured_env()
    scheme = os.environ.get("SERVER_SCHEME") or cfg.get("SERVER_SCHEME", "https")
    configured_host = os.environ.get(host_var) or cfg.get(host_var, fallback_host)
    base = (os.environ.get(variable) or f"{scheme}://{configured_host}").rstrip("/")
    host = urllib.parse.urlparse(base).netloc

    opener = urllib.request.build_opener(
        urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()), KeepRedirects
    )
    opener.addheaders = [("User-Agent", "srx-his-release-lifecycle")]

    def fetch(url: str, data: bytes | None = None, headers: dict[str, str] | None = None) -> tuple[int, str, str]:
        for _ in range(15):
            request = urllib.request.Request(url, data=data, headers=headers or {})
            try:
                with opener.open(request, timeout=60) as response:
                    return response.status, url, response.read().decode("utf-8", "replace")
            except urllib.error.HTTPError as error:
                location = error.headers.get("Location")
                if error.code in (301, 302, 303, 307, 308) and location:
                    url = urllib.parse.urljoin(url, urllib.parse.quote(location, safe=":/?&=%#+@,;~"))
                    data = None
                    continue
                return error.code, url, error.read().decode("utf-8", "replace")
            except urllib.error.URLError as error:
                fail(application, profile, f"unreachable-{type(error.reason).__name__}")
        fail(application, profile, "redirect-loop")
        raise AssertionError

    _, landed, page = fetch(base + start)
    auth_host = urllib.parse.urlparse(landed).netloc
    if auth_host == host:
        fail(application, profile, "did-not-redirect-to-keycloak")
    form = LoginForm()
    form.feed(page)
    if not form.action:
        fail(application, profile, "keycloak-login-form-absent")
    _, landed, page = fetch(
        form.action,
        urllib.parse.urlencode({"username": username, "password": password, "credentialId": ""}).encode(),
    )
    del password
    if urllib.parse.urlparse(landed).netloc == auth_host:
        after = LoginForm()
        after.feed(page)
        fail(application, profile, "keycloak-rejected-credentials" if after.action else "keycloak-required-action")

    identity = readback(application, base, fetch)
    if identity not in {username, expected_email}:
        fail(application, profile, "session-identity-mismatch")
    print(f"SEKMET_SSO_SIGNIN=PASS application={application} profile={profile} login={identity}")


def readback(application: str, base: str, fetch) -> str:
    """Return the identity the application's own session reports."""
    if application == "odoo":
        _, _, body = fetch(
            base + "/web/session/get_session_info",
            json.dumps({"jsonrpc": "2.0", "method": "call", "params": {}}).encode(),
            {"Content-Type": "application/json"},
        )
        info = json.loads(body).get("result") or {}
        return info.get("username") if info.get("uid") else ""
    if application == "openmrs":
        _, _, body = fetch(base + "/openmrs/ws/rest/v1/session", headers={"Accept": "application/json"})
        info = json.loads(body)
        return (info.get("user") or {}).get("username", "") if info.get("authenticated") else ""
    if application == "senaite":
        _, _, body = fetch(base + "/@@API/senaite/v1/users/current", headers={"Accept": "application/json"})
        items = json.loads(body).get("items") or [{}]
        return items[0].get("username", "")
    _, _, body = fetch(base + "/api/v1/me/", headers={"Accept": "application/json"})
    return (json.loads(body).get("result") or {}).get("username", "")


if __name__ == "__main__":
    main()
