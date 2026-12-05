"""Tool 3: Subdomain Discovery using Subfinder / Sublist3r with CT (crt.sh) & DNS fallback."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

import dns.exception
import dns.resolver
import requests

from tools.validators import normalize_domain

COMMON_SUBDOMAINS = (
    "www",
    "mail",
    "webmail",
    "smtp",
    "pop",
    "imap",
    "ftp",
    "api",
    "dev",
    "staging",
    "test",
    "admin",
    "portal",
    "vpn",
    "ns1",
    "ns2",
    "blog",
    "shop",
    "app",
    "cdn",
    "docs",
    "status",
    "auth",
    "login",
    "sso",
    "m",
    "mobile",
    "beta",
    "db",
    "git",
    "ci",
    "monitor",
    "dashboard",
    "support",
    "assets",
)


def _run_subfinder(domain: str, timeout: int = 20) -> tuple[list[str], str | None]:
    """Run ProjectDiscovery subfinder if installed on PATH."""
    binary = shutil.which("subfinder")
    if not binary:
        return [], "subfinder binary not found on PATH"

    try:
        proc = subprocess.run(
            [binary, "-d", domain, "-silent", "-timeout", "10"],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        found = [
            line.strip().lower().rstrip(".")
            for line in proc.stdout.splitlines()
            if line.strip() and domain in line.lower()
        ]
        if proc.returncode != 0 and not found:
            err = proc.stderr.strip() or f"subfinder exited with code {proc.returncode}"
            return [], err
        return sorted(set(found)), None
    except subprocess.TimeoutExpired:
        return [], "subfinder timed out"
    except Exception as exc:
        return [], f"subfinder execution error: {exc}"


def _run_sublist3r(domain: str) -> tuple[list[str], str | None]:
    """Run Sublist3r Python module if installed in the environment."""
    try:
        import sublist3r  # type: ignore[import-not-found]
    except ImportError:
        return [], "sublist3r package not installed"

    try:
        found = sublist3r.main(
            domain,
            threads=10,
            savefile=None,
            ports=None,
            silent=True,
            verbose=False,
            enable_bruteforce=False,
            engines=None,
        )
        cleaned = sorted({str(item).strip().lower().rstrip(".") for item in (found or []) if domain in str(item).lower()})
        return cleaned, None
    except Exception as exc:
        return [], f"sublist3r error: {exc}"


def _query_crtsh(domain: str, timeout: float = 10.0) -> tuple[list[str], str | None]:
    """Query crt.sh Certificate Transparency logs for passive subdomain discovery."""
    url = f"https://crt.sh/?q=%25.{domain}&output=json"
    try:
        resp = requests.get(
            url,
            timeout=timeout,
            headers={"User-Agent": "TrustGate-DomainAssessment/1.0"},
        )
        if resp.status_code != 200:
            return [], f"crt.sh returned HTTP {resp.status_code}"
        entries = resp.json()
    except requests.Timeout:
        return [], "crt.sh request timed out"
    except Exception as exc:
        return [], f"crt.sh lookup unavailable: {exc}"

    discovered: set[str] = set()
    for entry in entries:
        raw_names = str(entry.get("name_value", ""))
        for line in raw_names.splitlines():
            name = line.strip().lower().rstrip(".")
            if name.startswith("*."):
                name = name[2:]
            if name == domain or name.endswith(f".{domain}"):
                discovered.add(name)

    return sorted(discovered), None


def _resolve_single_subdomain(candidate: str, timeout: float = 2.0) -> tuple[str, list[str]]:
    """Resolve A records for a single candidate hostname."""
    resolver = dns.resolver.Resolver()
    resolver.timeout = timeout
    resolver.lifetime = timeout + 1.0
    try:
        answer = resolver.resolve(candidate, "A")
        ips = [str(rdata) for rdata in answer]
        return candidate, ips
    except Exception:
        return candidate, []


def _wordlist_dns_scan(domain: str, max_workers: int = 12) -> dict[str, list[str]]:
    """Check common subdomains using concurrent dnspython A-record lookups."""
    candidates = [f"{prefix}.{domain}" for prefix in COMMON_SUBDOMAINS]
    resolved: dict[str, list[str]] = {}
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = [pool.submit(_resolve_single_subdomain, host) for host in candidates]
        for fut in as_completed(futures):
            host, ips = fut.result()
            if ips:
                resolved[host] = ips
    return resolved


def discover_subdomains(raw_domain: str, max_resolve: int = 30) -> dict[str, Any]:
    """Discover subdomains via Subfinder/Sublist3r when available, plus CT & DNS checks."""
    domain = normalize_domain(raw_domain)

    sources_map: dict[str, set[str]] = {}
    resolved_ips: dict[str, list[str]] = {}
    engines_status: list[dict[str, str]] = []

    def add_hosts(hosts: list[str], source_name: str) -> None:
        for host in hosts:
            if host == domain or not host.endswith(f".{domain}"):
                continue
            sources_map.setdefault(host, set()).add(source_name)

    # 1. Try Subfinder CLI if installed
    sf_hosts, sf_err = _run_subfinder(domain)
    if sf_err is None:
        add_hosts(sf_hosts, "subfinder")
        engines_status.append({"engine": "Subfinder", "status": "ok", "detail": f"Found {len(sf_hosts)} candidate(s)"})
    else:
        engines_status.append({"engine": "Subfinder", "status": "unavailable", "detail": sf_err})

    # 2. Try Sublist3r if installed (skip if subfinder already produced results)
    if not sf_hosts:
        sl_hosts, sl_err = _run_sublist3r(domain)
        if sl_err is None:
            add_hosts(sl_hosts, "sublist3r")
            engines_status.append({"engine": "Sublist3r", "status": "ok", "detail": f"Found {len(sl_hosts)} candidate(s)"})
        else:
            engines_status.append({"engine": "Sublist3r", "status": "unavailable", "detail": sl_err})

    # 3. Passive CT log lookup (crt.sh)
    ct_hosts, ct_err = _query_crtsh(domain)
    if ct_err is None:
        add_hosts(ct_hosts, "crt.sh")
        engines_status.append({"engine": "Certificate Transparency (crt.sh)", "status": "ok", "detail": f"Found {len(ct_hosts)} candidate(s)"})
    else:
        engines_status.append({"engine": "Certificate Transparency (crt.sh)", "status": "unavailable", "detail": ct_err})

    # 4. Active common subdomain DNS check (dnspython)
    dns_hits = _wordlist_dns_scan(domain)
    for host, ips in dns_hits.items():
        add_hosts([host], "dns_wordlist")
        resolved_ips[host] = ips
    engines_status.append({
        "engine": "DNS Common Wordlist (dnspython)",
        "status": "ok",
        "detail": f"Resolved {len(dns_hits)} of {len(COMMON_SUBDOMAINS)} common prefixes",
    })

    # Resolve A records for passive entries that weren't resolved by wordlist (capped for responsiveness)
    unresolved = [host for host in sorted(sources_map) if host not in resolved_ips][:max_resolve]
    if unresolved:
        with ThreadPoolExecutor(max_workers=10) as pool:
            for host, ips in pool.map(_resolve_single_subdomain, unresolved):
                if ips:
                    resolved_ips[host] = ips

    subdomains_list = [
        {
            "subdomain": host,
            "sources": sorted(sources_map[host]),
            "ips": resolved_ips.get(host, []),
            "resolves": host in resolved_ips,
        }
        for host in sorted(sources_map)
    ]

    return {
        "tool": "Subdomain Discovery",
        "technology": "Subfinder / Sublist3r + crt.sh + dnspython",
        "domain": domain,
        "status": "ok" if subdomains_list else "no_records",
        "total_found": len(subdomains_list),
        "resolved_count": sum(1 for item in subdomains_list if item["resolves"]),
        "engines": engines_status,
        "subdomains": subdomains_list,
    }


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "example.com"
    print(json.dumps(discover_subdomains(target), indent=2))
