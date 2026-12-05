"""Tool 1: Domain Information and Expiry checker using python-whois."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from typing import Any

import whois

from tools.validators import normalize_domain


def _first_item(value: Any) -> Any:
    """Return the first non-empty element if value is a list/tuple/set."""
    if isinstance(value, (list, tuple, set)):
        for item in value:
            if item is not None and str(item).strip():
                return item
        return None
    return value


def _to_list(value: Any) -> list[str]:
    """Normalize a string or collection into a deduplicated sorted list of strings."""
    if not value:
        return []
    items = value if isinstance(value, (list, tuple, set)) else [value]
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        text = str(item).strip()
        if text and text.lower() not in seen:
            seen.add(text.lower())
            result.append(text)
    return result


def _parse_datetime(value: Any) -> datetime | None:
    """Parse WHOIS date fields which may be datetime, list of datetimes, or strings."""
    candidate = _first_item(value)
    if candidate is None:
        return None
    if isinstance(candidate, datetime):
        if candidate.tzinfo is None:
            return candidate.replace(tzinfo=timezone.utc)
        return candidate.astimezone(timezone.utc)

    text = str(candidate).strip()
    for fmt in (
        "%Y-%m-%d %H:%M:%S%z",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%dT%H:%M:%SZ",
        "%Y-%m-%dT%H:%M:%S%z",
        "%Y-%m-%d",
        "%d-%b-%Y",
    ):
        try:
            dt = datetime.strptime(text, fmt)
            return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
        except ValueError:
            continue
    return None


def check_domain_info(raw_domain: str) -> dict[str, Any]:
    """Query WHOIS registration details and calculate expiry status for a domain."""
    domain = normalize_domain(raw_domain)
    now = datetime.now(timezone.utc)

    try:
        record = whois.whois(domain)
    except Exception as exc:
        return {
            "tool": "Domain Information & Expiry",
            "technology": "python-whois",
            "domain": domain,
            "status": "unavailable",
            "error": f"WHOIS lookup failed: {exc}",
            "data": None,
        }

    if not record or not any(record.get(k) for k in ("domain_name", "registrar", "creation_date", "expiration_date", "name_servers")):
        return {
            "tool": "Domain Information & Expiry",
            "technology": "python-whois",
            "domain": domain,
            "status": "no_records",
            "error": "No WHOIS registration data was returned for this domain.",
            "data": None,
        }

    created_dt = _parse_datetime(record.get("creation_date"))
    expires_dt = _parse_datetime(record.get("expiration_date"))
    updated_dt = _parse_datetime(record.get("updated_date"))

    days_until_expiry: int | None = None
    expiry_state = "Unknown"
    if expires_dt is not None:
        days_until_expiry = (expires_dt - now).days
        if days_until_expiry < 0:
            expiry_state = "Expired"
        elif days_until_expiry <= 30:
            expiry_state = "Expiring Soon"
        else:
            expiry_state = "Valid"

    domain_age_days: int | None = (now - created_dt).days if created_dt else None

    registrar = _first_item(record.get("registrar"))
    org = _first_item(record.get("org"))
    country = _first_item(record.get("country"))
    registered_name = _first_item(record.get("domain_name"))

    return {
        "tool": "Domain Information & Expiry",
        "technology": "python-whois",
        "domain": domain,
        "status": "ok",
        "error": None,
        "data": {
            "registered_domain": str(registered_name).lower() if registered_name else domain,
            "registrar": str(registrar) if registrar else "Unavailable",
            "organization": str(org) if org else "Redacted / Unavailable",
            "country": str(country) if country else "Unavailable",
            "creation_date": created_dt.strftime("%Y-%m-%d %H:%M UTC") if created_dt else "Unavailable",
            "expiration_date": expires_dt.strftime("%Y-%m-%d %H:%M UTC") if expires_dt else "Unavailable",
            "updated_date": updated_dt.strftime("%Y-%m-%d %H:%M UTC") if updated_dt else "Unavailable",
            "days_until_expiry": days_until_expiry,
            "expiry_state": expiry_state,
            "domain_age_days": domain_age_days,
            "domain_statuses": _to_list(record.get("status")),
            "name_servers": sorted(ns.lower() for ns in _to_list(record.get("name_servers"))),
            "emails": _to_list(record.get("emails")),
        },
    }


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "example.com"
    print(json.dumps(check_domain_info(target), indent=2))
