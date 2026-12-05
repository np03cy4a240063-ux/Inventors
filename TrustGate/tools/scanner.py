"""Orchestrator that runs all 4 TrustGate Phase 1 domain assessment tools."""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any

from tools.dns_checker import check_dns_records
from tools.domain_info import check_domain_info
from tools.ip_resolver import resolve_ip_addresses
from tools.subdomain_checker import discover_subdomains
from tools.validators import normalize_domain


def _derive_findings(
    domain_info: dict[str, Any],
    dns_info: dict[str, Any],
    subdomain_info: dict[str, Any],
    ip_info: dict[str, Any],
) -> list[dict[str, str]]:
    """Generate concise operational/security findings from the 4 tool results."""
    findings: list[dict[str, str]] = []

    # WHOIS / Expiry findings
    if domain_info["status"] != "ok" or not domain_info.get("data"):
        findings.append({
            "severity": "info",
            "category": "WHOIS",
            "title": "WHOIS details unavailable or redacted",
            "detail": domain_info.get("error") or "Registry did not return registration fields.",
        })
    else:
        data = domain_info["data"]
        days = data.get("days_until_expiry")
        state = data.get("expiry_state")
        if state == "Expired":
            findings.append({
                "severity": "high",
                "category": "WHOIS",
                "title": "Domain registration appears expired",
                "detail": f"Expiration date passed ({data.get('expiration_date')}).",
            })
        elif state == "Expiring Soon" and days is not None:
            findings.append({
                "severity": "medium",
                "category": "WHOIS",
                "title": f"Domain expires in {days} day(s)",
                "detail": f"Renewal is due on {data.get('expiration_date')}.",
            })
        elif state == "Valid" and days is not None:
            findings.append({
                "severity": "ok",
                "category": "WHOIS",
                "title": f"Domain registration valid ({days} days remaining)",
                "detail": f"Registrar: {data.get('registrar')}.",
            })

    # DNS findings (SPF / DMARC / AAAA / MX)
    dns_records = dns_info.get("records", {})
    txt_values = dns_records.get("TXT", {}).get("records", [])
    has_spf = any("v=spf1" in txt.lower() for txt in txt_values)
    if not has_spf:
        findings.append({
            "severity": "medium",
            "category": "DNS",
            "title": "No SPF record detected in TXT records",
            "detail": "An SPF policy (v=spf1) helps prevent email spoofing from this domain.",
        })
    else:
        findings.append({
            "severity": "ok",
            "category": "DNS",
            "title": "SPF record present",
            "detail": "Domain publishes a v=spf1 sender policy in DNS TXT.",
        })

    if dns_records.get("AAAA", {}).get("count", 0) == 0:
        findings.append({
            "severity": "info",
            "category": "DNS / IP",
            "title": "No IPv6 (AAAA) records found",
            "detail": "Domain currently resolves over IPv4 only or has no published AAAA record.",
        })

    # IP resolution findings
    if ip_info.get("status") != "ok":
        findings.append({
            "severity": "high",
            "category": "IP Resolution",
            "title": "Domain failed to resolve to an IP address",
            "detail": "Neither socket.getaddrinfo nor dnspython returned A/AAAA addresses.",
        })

    # Subdomain findings
    sub_count = subdomain_info.get("total_found", 0)
    if sub_count > 0:
        findings.append({
            "severity": "info",
            "category": "Subdomains",
            "title": f"{sub_count} subdomain(s) discovered",
            "detail": f"{subdomain_info.get('resolved_count', 0)} currently resolve to an IPv4 address.",
        })

    return findings


def run_full_assessment(raw_domain: str) -> dict[str, Any]:
    """Run all four domain assessment tools concurrently and return a unified report."""
    domain = normalize_domain(raw_domain)
    started = time.perf_counter()

    with ThreadPoolExecutor(max_workers=4) as pool:
        f_domain = pool.submit(check_domain_info, domain)
        f_dns = pool.submit(check_dns_records, domain)
        f_sub = pool.submit(discover_subdomains, domain)
        f_ip = pool.submit(resolve_ip_addresses, domain)

        domain_info = f_domain.result()
        dns_info = f_dns.result()
        subdomain_info = f_sub.result()
        ip_info = f_ip.result()

    duration_ms = round((time.perf_counter() - started) * 1000)
    findings = _derive_findings(domain_info, dns_info, subdomain_info, ip_info)

    tools_ok = sum(
        1
        for res in (domain_info, dns_info, subdomain_info, ip_info)
        if res.get("status") in ("ok", "no_records")
    )

    whois_data = domain_info.get("data") or {}
    return {
        "domain": domain,
        "scanned_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "duration_ms": duration_ms,
        "summary": {
            "tools_completed": tools_ok,
            "tools_total": 4,
            "expiry_state": whois_data.get("expiry_state", "Unavailable"),
            "days_until_expiry": whois_data.get("days_until_expiry"),
            "dns_records_count": dns_info.get("total_records", 0),
            "subdomains_count": subdomain_info.get("total_found", 0),
            "ip_addresses_count": len(ip_info.get("addresses", [])),
        },
        "findings": findings,
        "tools": {
            "domain_info": domain_info,
            "dns_records": dns_info,
            "subdomains": subdomain_info,
            "ip_resolution": ip_info,
        },
    }
