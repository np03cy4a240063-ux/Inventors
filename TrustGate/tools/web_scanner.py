"""Orchestrator for TrustGate Website Assessment workflow (DVWA / web apps)."""

from __future__ import annotations

import socket
import time
from datetime import datetime, timezone
from typing import Any

import requests

from tools.validators import normalize_web_target
from tools.web_checker import (
    analyze_cookie_security,
    analyze_security_headers,
    fetch_http_target,
)


def _resolve_target_host_ips(hostname: str) -> list[str]:
    """Resolve the web target hostname to IP address(es) via socket."""
    ips: list[str] = []
    try:
        for _, _, _, _, sockaddr in socket.getaddrinfo(hostname, None):
            ip = sockaddr[0]
            if ip not in ips:
                ips.append(ip)
    except socket.gaierror:
        return []
    return ips


def _derive_web_findings(
    headers_res: dict[str, Any],
    cookies_res: dict[str, Any],
) -> list[dict[str, str]]:
    """Convert security header and cookie checks into prioritized findings."""
    findings: list[dict[str, str]] = []

    if not headers_res.get("https_active"):
        findings.append({
            "severity": "medium",
            "category": "Transport",
            "title": "Target served over unencrypted HTTP",
            "detail": f"Final URL is {headers_res.get('final_url')}. Enable HTTPS in production deployments.",
        })
    else:
        findings.append({
            "severity": "ok",
            "category": "Transport",
            "title": "HTTPS active on target",
            "detail": f"Final response served over HTTPS ({headers_res.get('final_url')}).",
        })

    for item in headers_res.get("headers", []):
        if item["status"] in ("missing", "weak") and item["severity"] in ("high", "medium", "low"):
            findings.append({
                "severity": item["severity"],
                "category": "Headers",
                "title": f"{item['header']} is {item['status']}",
                "detail": f"{item['explanation']} Remediation: {item['remediation']}",
            })

    for disc in headers_res.get("disclosures", []):
        findings.append({
            "severity": disc["severity"],
            "category": "Disclosure",
            "title": f"{disc['header']} header exposed ({disc['value']})",
            "detail": disc["remediation"],
        })

    for cookie in cookies_res.get("cookies", []):
        if cookie.get("issues"):
            findings.append({
                "severity": cookie["severity"],
                "category": "Cookies",
                "title": f"Cookie '{cookie['name']}' missing security attributes",
                "detail": "; ".join(cookie["issues"]) + f". Remediation: {cookie['remediation']}",
            })
        else:
            findings.append({
                "severity": "ok",
                "category": "Cookies",
                "title": f"Cookie '{cookie['name']}' has secure attributes",
                "detail": "HttpOnly, Secure, and SameSite are configured.",
            })

    return findings


def run_web_assessment(raw_url: str, timeout: float = 8.0) -> dict[str, Any]:
    """Execute HTTP Security Headers and Cookie Security checks for a web target."""
    target = normalize_web_target(raw_url)
    started = time.perf_counter()

    resolved_ips = _resolve_target_host_ips(str(target["hostname"]))

    try:
        normalized, response = fetch_http_target(str(target["url"]), timeout=timeout)
    except requests.RequestException as exc:
        raise ValueError(f"Could not connect to '{target['url']}': {exc}") from exc

    headers_res = analyze_security_headers(normalized, response)
    cookies_res = analyze_cookie_security(normalized, response)
    findings = _derive_web_findings(headers_res, cookies_res)
    duration_ms = round((time.perf_counter() - started) * 1000)

    high_cnt = sum(1 for f in findings if f["severity"] == "high")
    med_cnt = sum(1 for f in findings if f["severity"] == "medium")
    low_cnt = sum(1 for f in findings if f["severity"] == "low")

    return {
        "assessment_type": "web",
        "domain": str(normalized["url"]),
        "target_url": str(normalized["url"]),
        "hostname": str(normalized["hostname"]),
        "resolved_ips": resolved_ips,
        "scanned_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "duration_ms": duration_ms,
        "summary": {
            "tools_completed": 2,
            "tools_total": 2,
            "http_status": headers_res["http_status"],
            "https_active": headers_res["https_active"],
            "headers_present": headers_res["present_count"],
            "headers_missing": headers_res["missing_count"],
            "cookies_count": cookies_res["total_cookies"],
            "insecure_cookies_count": cookies_res["insecure_count"],
            "findings_high": high_cnt,
            "findings_medium": med_cnt,
            "findings_low": low_cnt,
        },
        "findings": findings,
        "tools": {
            "security_headers": headers_res,
            "cookie_security": cookies_res,
        },
    }
