"""Tool 2: DNS Record Checker using dnspython."""

from __future__ import annotations

import json
import sys
from typing import Any

import dns.exception
import dns.resolver

from tools.validators import normalize_domain

RECORD_TYPES = ("A", "AAAA", "MX", "TXT", "NS", "CNAME")


def _format_rdata(rtype: str, rdata: Any) -> str:
    """Format a dnspython record object into a clean human-readable string."""
    if rtype == "MX":
        return f"{rdata.preference} {str(rdata.exchange).rstrip('.')}"
    if rtype == "TXT":
        parts = [part.decode("utf-8", errors="replace") if isinstance(part, bytes) else str(part) for part in rdata.strings]
        return "".join(parts)
    if rtype in ("NS", "CNAME"):
        return str(rdata.target).rstrip(".")
    return str(rdata).rstrip(".")


def check_dns_records(
    raw_domain: str,
    record_types: tuple[str, ...] = RECORD_TYPES,
    timeout: float = 4.0,
) -> dict[str, Any]:
    """Query A, AAAA, MX, TXT, NS, and CNAME DNS records for a domain."""
    domain = normalize_domain(raw_domain)

    resolver = dns.resolver.Resolver()
    resolver.timeout = timeout
    resolver.lifetime = timeout + 2.0

    results: dict[str, dict[str, Any]] = {}
    total_records = 0
    nxdomain_hit = False

    for rtype in record_types:
        try:
            answer = resolver.resolve(domain, rtype)
            values = [_format_rdata(rtype, rdata) for rdata in answer]
            ttl = answer.rrset.ttl if answer.rrset is not None else None
            total_records += len(values)
            results[rtype] = {
                "status": "found",
                "count": len(values),
                "ttl": ttl,
                "records": values,
                "message": f"{len(values)} record(s) found",
            }
        except dns.resolver.NoAnswer:
            results[rtype] = {
                "status": "no_records",
                "count": 0,
                "ttl": None,
                "records": [],
                "message": "No records found",
            }
        except dns.resolver.NXDOMAIN:
            nxdomain_hit = True
            results[rtype] = {
                "status": "nxdomain",
                "count": 0,
                "ttl": None,
                "records": [],
                "message": "Domain does not exist (NXDOMAIN)",
            }
        except dns.resolver.NoNameservers:
            results[rtype] = {
                "status": "unavailable",
                "count": 0,
                "ttl": None,
                "records": [],
                "message": "No nameservers could answer query",
            }
        except dns.exception.Timeout:
            results[rtype] = {
                "status": "timeout",
                "count": 0,
                "ttl": None,
                "records": [],
                "message": "DNS query timed out",
            }
        except Exception as exc:
            results[rtype] = {
                "status": "error",
                "count": 0,
                "ttl": None,
                "records": [],
                "message": f"Query error: {exc}",
            }

    overall_status = "nxdomain" if nxdomain_hit and total_records == 0 else ("ok" if total_records > 0 else "no_records")

    return {
        "tool": "DNS Record Checker",
        "technology": "dnspython",
        "domain": domain,
        "status": overall_status,
        "total_records": total_records,
        "records": results,
    }


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "example.com"
    print(json.dumps(check_dns_records(target), indent=2))
