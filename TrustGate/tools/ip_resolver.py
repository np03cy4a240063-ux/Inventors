"""Tool 4: IP Address Resolution using Python socket and dnspython."""

from __future__ import annotations

import ipaddress
import json
import socket
import sys
from typing import Any

import dns.exception
import dns.resolver
import dns.reversename

from tools.validators import normalize_domain


def _classify_ip(ip_str: str) -> str:
    """Classify an IP address as Public, Private, Loopback, or Reserved."""
    try:
        addr = ipaddress.ip_address(ip_str)
    except ValueError:
        return "Unknown"
    if addr.is_loopback:
        return "Loopback"
    if addr.is_private:
        return "Private"
    if addr.is_reserved or addr.is_multicast or addr.is_link_local:
        return "Reserved"
    return "Public"


def _reverse_ptr(ip_str: str, resolver: dns.resolver.Resolver) -> str | None:
    """Perform reverse DNS PTR lookup with dnspython to avoid mutating global socket timeout."""
    try:
        rev_name = dns.reversename.from_address(ip_str)
        answer = resolver.resolve(rev_name, "PTR")
        for rdata in answer:
            return str(rdata.target).rstrip(".")
    except Exception:
        return None
    return None


def resolve_ip_addresses(raw_domain: str, timeout: float = 3.0) -> dict[str, Any]:
    """Resolve IPv4 and IPv6 addresses via both socket and dnspython, plus reverse PTR."""
    domain = normalize_domain(raw_domain)

    socket_ipv4: list[str] = []
    socket_ipv6: list[str] = []
    socket_error: str | None = None

    try:
        addr_info = socket.getaddrinfo(domain, None)
        for family, _, _, _, sockaddr in addr_info:
            ip = sockaddr[0]
            if family == socket.AF_INET and ip not in socket_ipv4:
                socket_ipv4.append(ip)
            elif family == socket.AF_INET6 and ip not in socket_ipv6:
                socket_ipv6.append(ip)
    except socket.gaierror as exc:
        socket_error = f"Socket resolution failed: {exc}"
    except Exception as exc:
        socket_error = f"Unexpected socket error: {exc}"

    resolver = dns.resolver.Resolver()
    resolver.timeout = timeout
    resolver.lifetime = timeout + 2.0

    dns_ipv4: list[str] = []
    dns_ipv6: list[str] = []
    dns_errors: list[str] = []

    for rtype, bucket in (("A", dns_ipv4), ("AAAA", dns_ipv6)):
        try:
            answer = resolver.resolve(domain, rtype)
            for rdata in answer:
                ip = str(rdata)
                if ip not in bucket:
                    bucket.append(ip)
        except (dns.resolver.NoAnswer, dns.resolver.NXDOMAIN):
            continue
        except dns.exception.Timeout:
            dns_errors.append(f"{rtype} query timed out")
        except Exception as exc:
            dns_errors.append(f"{rtype} query error: {exc}")

    # Merge unique IPs while recording which method(s) resolved each one
    merged: dict[str, dict[str, Any]] = {}
    for version, s_list, d_list in (
        ("IPv4", socket_ipv4, dns_ipv4),
        ("IPv6", socket_ipv6, dns_ipv6),
    ):
        for ip in s_list + d_list:
            if ip not in merged:
                sources = []
                if ip in s_list:
                    sources.append("socket")
                if ip in d_list:
                    sources.append("dnspython")
                merged[ip] = {
                    "ip": ip,
                    "version": version,
                    "scope": _classify_ip(ip),
                    "sources": sources,
                    "ptr": _reverse_ptr(ip, resolver),
                }

    resolved_list = list(merged.values())
    status = "ok" if resolved_list else "no_records"

    return {
        "tool": "IP Address Resolution",
        "technology": "socket + dnspython",
        "domain": domain,
        "status": status,
        "ipv4_count": sum(1 for item in resolved_list if item["version"] == "IPv4"),
        "ipv6_count": sum(1 for item in resolved_list if item["version"] == "IPv6"),
        "addresses": resolved_list,
        "socket_summary": {
            "ipv4": socket_ipv4,
            "ipv6": socket_ipv6,
            "error": socket_error,
        },
        "dnspython_summary": {
            "ipv4": dns_ipv4,
            "ipv6": dns_ipv6,
            "errors": dns_errors,
        },
    }


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "example.com"
    print(json.dumps(resolve_ip_addresses(target), indent=2))
