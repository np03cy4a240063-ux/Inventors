"""Website Assessment tools: HTTP Security Headers and Cookie Security Flags."""

from __future__ import annotations

import json
import sys
from typing import Any
from urllib.parse import urlparse

import requests

from tools.validators import normalize_web_target

SECURITY_HEADER_SPECS: tuple[dict[str, str], ...] = (
    {
        "header": "Content-Security-Policy",
        "severity": "high",
        "explanation": "Restricts scripts, styles, and resources the browser may load, reducing XSS impact.",
        "remediation": "Define a strict Content-Security-Policy header (e.g., default-src 'self').",
    },
    {
        "header": "X-Frame-Options",
        "severity": "medium",
        "explanation": "Prevents the page from being embedded in external iframes (clickjacking protection).",
        "remediation": "Set X-Frame-Options to DENY or SAMEORIGIN (or use CSP frame-ancestors).",
    },
    {
        "header": "X-Content-Type-Options",
        "severity": "medium",
        "explanation": "Prevents browsers from MIME-sniffing responses away from the declared Content-Type.",
        "remediation": "Set X-Content-Type-Options: nosniff.",
    },
    {
        "header": "Strict-Transport-Security",
        "severity": "medium",
        "explanation": "Instructs browsers to only communicate with the site over HTTPS (HSTS).",
        "remediation": "Serve the site over HTTPS and add Strict-Transport-Security: max-age=31536000; includeSubDomains.",
    },
    {
        "header": "Referrer-Policy",
        "severity": "low",
        "explanation": "Controls how much URL/referrer information is leaked when navigating to other sites.",
        "remediation": "Set Referrer-Policy: strict-origin-when-cross-origin or no-referrer.",
    },
    {
        "header": "Permissions-Policy",
        "severity": "low",
        "explanation": "Restricts access to sensitive browser APIs such as camera, microphone, and geolocation.",
        "remediation": "Configure Permissions-Policy to disable unused browser features.",
    },
)

DISCLOSURE_HEADERS: tuple[str, ...] = ("Server", "X-Powered-By", "X-AspNet-Version")


def fetch_http_target(raw_url: str, timeout: float = 8.0) -> tuple[dict[str, Any], requests.Response]:
    """Normalize target URL and execute a real HTTP GET request preserving redirects."""
    target = normalize_web_target(raw_url)
    response = requests.get(
        str(target["url"]),
        timeout=timeout,
        allow_redirects=True,
        headers={"User-Agent": "TrustGate-WebAssessment/1.0"},
    )
    return target, response


def _collect_raw_set_cookies(response: requests.Response) -> list[str]:
    """Collect raw Set-Cookie headers across redirect history and final response."""
    raw_cookies: list[str] = []
    for resp in [*response.history, response]:
        raw_headers = getattr(resp.raw, "headers", None)
        if raw_headers is not None and hasattr(raw_headers, "getlist"):
            raw_cookies.extend(raw_headers.getlist("Set-Cookie"))
        elif "Set-Cookie" in resp.headers:
            raw_cookies.append(resp.headers["Set-Cookie"])
    return raw_cookies


def parse_set_cookie_header(raw_header: str) -> dict[str, Any]:
    """Parse a single Set-Cookie header string for name and security attributes."""
    parts = [part.strip() for part in raw_header.split(";") if part.strip()]
    name_val = parts[0] if parts else ""
    cookie_name = name_val.split("=", 1)[0].strip() if "=" in name_val else name_val

    attrs: dict[str, str | bool] = {
        "httponly": False,
        "secure": False,
        "samesite": "Not Set",
        "path": "/",
    }
    for attr in parts[1:]:
        lower = attr.lower()
        if lower == "httponly":
            attrs["httponly"] = True
        elif lower == "secure":
            attrs["secure"] = True
        elif lower.startswith("samesite="):
            attrs["samesite"] = attr.split("=", 1)[1].strip()
        elif lower.startswith("path="):
            attrs["path"] = attr.split("=", 1)[1].strip()

    return {
        "name": cookie_name or "(unnamed)",
        "httponly": bool(attrs["httponly"]),
        "secure": bool(attrs["secure"]),
        "samesite": str(attrs["samesite"]),
        "path": str(attrs["path"]),
        "raw": raw_header,
    }


def analyze_security_headers(target: dict[str, Any], response: requests.Response) -> dict[str, Any]:
    """Inspect HTTP response security headers and server disclosure headers."""
    final_url = str(response.url)
    final_scheme = urlparse(final_url).scheme.lower()
    https_active = final_scheme == "https"
    headers = response.headers

    checks: list[dict[str, Any]] = []
    present_count = 0
    missing_count = 0

    for spec in SECURITY_HEADER_SPECS:
        name = spec["header"]
        value = headers.get(name)
        if value:
            status = "present"
            severity = "ok"
            present_count += 1
            if name == "X-Content-Type-Options" and value.strip().lower() != "nosniff":
                status = "weak"
                severity = "medium"
        else:
            status = "missing"
            missing_count += 1
            # HSTS is only transmitted by HTTPS servers; downgrade severity on plain HTTP local targets
            if name == "Strict-Transport-Security" and not https_active:
                severity = "info"
            else:
                severity = spec["severity"]

        checks.append({
            "header": name,
            "status": status,
            "value": value or "Not Present",
            "severity": severity,
            "explanation": spec["explanation"],
            "remediation": spec["remediation"],
        })

    disclosures: list[dict[str, str]] = []
    for d_name in DISCLOSURE_HEADERS:
        d_val = headers.get(d_name)
        if d_val:
            disclosures.append({
                "header": d_name,
                "value": d_val,
                "severity": "low",
                "explanation": f"Response reveals software details via the {d_name} header.",
                "remediation": f"Suppress or generalize the {d_name} header in web server configuration.",
            })

    redirects = [
        {"status_code": h.status_code, "url": str(h.url)}
        for h in response.history
    ]

    return {
        "tool": "HTTP Security Headers",
        "technology": "requests",
        "target_url": str(target["url"]),
        "final_url": final_url,
        "status": "ok",
        "http_status": response.status_code,
        "https_active": https_active,
        "redirect_count": len(redirects),
        "redirects": redirects,
        "present_count": present_count,
        "missing_count": missing_count,
        "headers": checks,
        "disclosures": disclosures,
    }


def analyze_cookie_security(target: dict[str, Any], response: requests.Response) -> dict[str, Any]:
    """Inspect Set-Cookie attributes (HttpOnly, Secure, SameSite) on HTTP responses."""
    raw_headers = _collect_raw_set_cookies(response)
    final_scheme = urlparse(str(response.url)).scheme.lower()
    https_active = final_scheme == "https"

    # Deduplicate by cookie name keeping the most recent Set-Cookie attribute state
    parsed_by_name: dict[str, dict[str, Any]] = {}
    for raw in raw_headers:
        parsed = parse_set_cookie_header(raw)
        parsed_by_name[parsed["name"]] = parsed

    cookies_report: list[dict[str, Any]] = []
    insecure_count = 0

    for cookie in parsed_by_name.values():
        issues: list[str] = []
        severity = "ok"

        if not cookie["httponly"]:
            issues.append("Missing HttpOnly flag (readable via document.cookie)")
            severity = "high" if "sess" in cookie["name"].lower() else "medium"

        if not cookie["secure"]:
            if https_active:
                issues.append("Missing Secure flag on HTTPS response")
                if severity == "ok":
                    severity = "medium"
            else:
                issues.append("Missing Secure flag (target served over plain HTTP)")
                if severity == "ok":
                    severity = "low"

        samesite_val = cookie["samesite"].lower()
        if samesite_val == "not set":
            issues.append("Missing SameSite attribute (CSRF risk)")
            if severity in ("ok", "low"):
                severity = "medium"
        elif samesite_val == "none" and not cookie["secure"]:
            issues.append("SameSite=None requires the Secure flag")
            if severity in ("ok", "low"):
                severity = "medium"

        if issues:
            insecure_count += 1

        cookies_report.append({
            "name": cookie["name"],
            "httponly": cookie["httponly"],
            "secure": cookie["secure"],
            "samesite": cookie["samesite"],
            "path": cookie["path"],
            "severity": severity,
            "issues": issues,
            "remediation": (
                "Set HttpOnly, Secure (over HTTPS), and SameSite=Lax or Strict on sensitive cookies."
                if issues
                else "Cookie attributes follow security best practices."
            ),
        })

    return {
        "tool": "Cookie Security Assessment",
        "technology": "requests",
        "target_url": str(target["url"]),
        "final_url": str(response.url),
        "status": "ok" if cookies_report else "no_cookies",
        "total_cookies": len(cookies_report),
        "insecure_count": insecure_count,
        "cookies": cookies_report,
    }


def check_security_headers(raw_url: str, timeout: float = 8.0) -> dict[str, Any]:
    """Run the HTTP Security Headers check independently against a URL."""
    try:
        target, response = fetch_http_target(raw_url, timeout=timeout)
    except ValueError:
        raise
    except requests.RequestException as exc:
        return {
            "tool": "HTTP Security Headers",
            "technology": "requests",
            "target_url": raw_url,
            "status": "unavailable",
            "error": f"HTTP request failed: {exc}",
            "headers": [],
            "disclosures": [],
        }
    return analyze_security_headers(target, response)


def check_cookie_security(raw_url: str, timeout: float = 8.0) -> dict[str, Any]:
    """Run the Cookie Security check independently against a URL."""
    try:
        target, response = fetch_http_target(raw_url, timeout=timeout)
    except ValueError:
        raise
    except requests.RequestException as exc:
        return {
            "tool": "Cookie Security Assessment",
            "technology": "requests",
            "target_url": raw_url,
            "status": "unavailable",
            "error": f"HTTP request failed: {exc}",
            "total_cookies": 0,
            "insecure_count": 0,
            "cookies": [],
        }
    return analyze_cookie_security(target, response)


if __name__ == "__main__":
    sample_url = sys.argv[1] if len(sys.argv) > 1 else "http://localhost/dvwa/"
    output = {
        "security_headers": check_security_headers(sample_url),
        "cookie_security": check_cookie_security(sample_url),
    }
    print(json.dumps(output, indent=2))
