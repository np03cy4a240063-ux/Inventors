"""Domain validation and normalization utilities for TrustGate."""

from __future__ import annotations

import ipaddress
import re
from urllib.parse import urlparse

_DOMAIN_LABEL_RE = re.compile(r"^(?!-)[A-Za-z0-9-]{1,63}(?<!-)$")


def normalize_domain(raw_input: str) -> str:
    """Extract and normalize a domain name from user input.

    Accepts bare domains (e.g. 'Example.COM'), URLs ('https://sub.example.com/login'),
    or host:port strings, returning lowercase ASCII (IDNA) without trailing dots.
    Raises ValueError if the input is empty, an IP address, or not a valid domain.
    """
    if not raw_input or not raw_input.strip():
        raise ValueError("Please enter a domain name.")

    cleaned = raw_input.strip()
    if "://" in cleaned:
        parsed = urlparse(cleaned)
        host = parsed.hostname or ""
    else:
        # Handle inputs like 'example.com/path' or 'example.com:8080'
        host = cleaned.split("/", 1)[0].split("?", 1)[0].split("#", 1)[0]
        if ":" in host:
            host = host.split(":", 1)[0]

    host = host.strip().rstrip(".").lower()
    if not host:
        raise ValueError("Could not extract a valid domain name from input.")

    # Reject raw IP addresses since these tools assess domain names
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        raise ValueError("Please enter a domain name (e.g., example.com), not an IP address.")

    try:
        ascii_host = host.encode("idna").decode("ascii")
    except UnicodeError as exc:
        raise ValueError(f"Invalid internationalized domain name: {host}") from exc

    if len(ascii_host) > 253 or "." not in ascii_host:
        raise ValueError(f"Invalid domain format: '{host}'. Expected a domain like 'example.com'.")

    labels = ascii_host.split(".")
    if any(not _DOMAIN_LABEL_RE.match(label) for label in labels):
        raise ValueError(f"Invalid characters in domain name: '{host}'.")

    # TLD must not be all-numeric
    if labels[-1].isdigit():
        raise ValueError(f"Invalid top-level domain in '{host}'.")

    return ascii_host


def _is_local_or_ip(host: str) -> bool:
    """Return True for localhost or raw IP addresses where HTTP default makes sense."""
    if host in ("localhost", "localhost.localdomain"):
        return True
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


def normalize_web_target(raw_input: str) -> dict[str, object]:
    """Validate and normalize an HTTP/HTTPS web target URL (including localhost/DVWA)."""
    if not raw_input or not raw_input.strip():
        raise ValueError("Please enter a website URL (e.g., http://localhost/dvwa/).")

    cleaned = raw_input.strip()
    if "://" not in cleaned:
        host_part = cleaned.split("/", 1)[0].split(":", 1)[0].strip().lower()
        default_scheme = "http" if _is_local_or_ip(host_part) else "https"
        cleaned = f"{default_scheme}://{cleaned}"

    parsed = urlparse(cleaned)
    scheme = (parsed.scheme or "").lower()
    if scheme not in ("http", "https"):
        raise ValueError("Only http:// and https:// URLs are supported for website assessment.")

    hostname = (parsed.hostname or "").strip().rstrip(".").lower()
    if not hostname:
        raise ValueError("Could not extract a valid hostname from the URL.")

    if not _is_local_or_ip(hostname):
        try:
            ascii_host = hostname.encode("idna").decode("ascii")
        except UnicodeError as exc:
            raise ValueError(f"Invalid hostname in URL: '{hostname}'.") from exc
        labels = ascii_host.split(".")
        if len(ascii_host) > 253 or "." not in ascii_host or any(not _DOMAIN_LABEL_RE.match(lbl) for lbl in labels):
            raise ValueError(f"Invalid hostname in URL: '{hostname}'.")
        hostname = ascii_host

    try:
        port = parsed.port
    except ValueError as exc:
        raise ValueError("Invalid port number in URL.") from exc

    path = parsed.path or "/"
    netloc = f"{hostname}:{port}" if port else hostname
    normalized_url = f"{scheme}://{netloc}{path}"
    if parsed.query:
        normalized_url = f"{normalized_url}?{parsed.query}"

    return {
        "url": normalized_url,
        "scheme": scheme,
        "hostname": hostname,
        "port": port or (443 if scheme == "https" else 80),
    }
