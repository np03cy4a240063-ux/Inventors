"""Unit tests for TrustGate Phase 1 Domain Assessment tools and Flask API."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import dns.exception
import dns.resolver
import pytest

import app as flask_app_module
from database import db
from tools import dns_checker, domain_info, ip_resolver, subdomain_checker, web_checker
from tools.validators import normalize_domain, normalize_web_target


def test_normalize_domain_variants():
    assert normalize_domain("Example.COM") == "example.com"
    assert normalize_domain("https://Sub.Example.com:8443/login?next=/") == "sub.example.com"
    assert normalize_domain("example.com.") == "example.com"

    with pytest.raises(ValueError):
        normalize_domain("")
    with pytest.raises(ValueError):
        normalize_domain("127.0.0.1")
    with pytest.raises(ValueError):
        normalize_domain("not_a_domain")


def test_domain_info_valid_and_expired():
    now = datetime.now(timezone.utc)
    mock_record = {
        "domain_name": ["EXAMPLE.COM", "example.com"],
        "registrar": "Example Registrar Inc.",
        "org": "Example Org",
        "country": "US",
        "creation_date": now - timedelta(days=400),
        "expiration_date": [now + timedelta(days=120), now + timedelta(days=120)],
        "updated_date": now - timedelta(days=10),
        "status": ["clientTransferProhibited"],
        "name_servers": ["NS1.EXAMPLE.COM", "ns2.example.com"],
        "emails": ["admin@example.com"],
    }

    with patch("tools.domain_info.whois.whois", return_value=mock_record):
        res = domain_info.check_domain_info("example.com")

    assert res["status"] == "ok"
    assert res["data"]["registrar"] == "Example Registrar Inc."
    assert res["data"]["expiry_state"] == "Valid"
    assert res["data"]["days_until_expiry"] >= 119
    assert res["data"]["name_servers"] == ["ns1.example.com", "ns2.example.com"]


def test_domain_info_handles_failure():
    with patch("tools.domain_info.whois.whois", side_effect=RuntimeError("WHOIS timeout")):
        res = domain_info.check_domain_info("example.com")
    assert res["status"] == "unavailable"
    assert "WHOIS timeout" in res["error"]


def test_dns_checker_handles_records_and_errors():
    class FakeAnswer(list):
        def __init__(self, items, ttl=300):
            super().__init__(items)
            self.rrset = SimpleNamespace(ttl=ttl)

    def fake_resolve(domain, rtype):
        if rtype == "A":
            return FakeAnswer(["93.184.216.34"], ttl=3600)
        if rtype == "MX":
            return FakeAnswer([SimpleNamespace(preference=10, exchange="mail.example.com.")])
        if rtype == "TXT":
            return FakeAnswer([SimpleNamespace(strings=[b"v=spf1 -all"])])
        if rtype == "AAAA":
            raise dns.resolver.NoAnswer()
        if rtype == "NS":
            raise dns.exception.Timeout()
        raise dns.resolver.NoAnswer()

    mock_resolver = MagicMock()
    mock_resolver.resolve.side_effect = fake_resolve

    with patch("tools.dns_checker.dns.resolver.Resolver", return_value=mock_resolver):
        res = dns_checker.check_dns_records("example.com")

    assert res["status"] == "ok"
    assert res["total_records"] == 3
    assert res["records"]["A"]["records"] == ["93.184.216.34"]
    assert res["records"]["MX"]["records"] == ["10 mail.example.com"]
    assert res["records"]["TXT"]["records"] == ["v=spf1 -all"]
    assert res["records"]["AAAA"]["status"] == "no_records"
    assert res["records"]["NS"]["status"] == "timeout"


def test_ip_resolver_merges_socket_and_dnspython():
    socket_entries = [
        (2, 1, 6, "", ("93.184.216.34", 0)),   # socket.AF_INET
        (23, 1, 6, "", ("2606:2800:220:1::", 0, 0, 0)),  # socket.AF_INET6
    ]

    def fake_resolve(name, rtype):
        if rtype == "A":
            return ["93.184.216.34"]
        if rtype == "AAAA":
            return []
        if rtype == "PTR":
            return [SimpleNamespace(target="host.example.com.")]
        raise dns.resolver.NoAnswer()

    mock_resolver = MagicMock()
    mock_resolver.resolve.side_effect = fake_resolve

    with (
        patch("tools.ip_resolver.socket.getaddrinfo", return_value=socket_entries),
        patch("tools.ip_resolver.dns.resolver.Resolver", return_value=mock_resolver),
    ):
        res = ip_resolver.resolve_ip_addresses("example.com")

    assert res["status"] == "ok"
    assert res["ipv4_count"] == 1
    assert res["ipv6_count"] == 1
    ipv4_row = next(item for item in res["addresses"] if item["ip"] == "93.184.216.34")
    assert ipv4_row["sources"] == ["socket", "dnspython"]
    assert ipv4_row["ptr"] == "host.example.com"


def test_subdomain_discovery_with_mocked_engines():
    with (
        patch("tools.subdomain_checker._run_subfinder", return_value=(["api.example.com"], None)),
        patch("tools.subdomain_checker._query_crtsh", return_value=(["www.example.com", "api.example.com"], None)),
        patch("tools.subdomain_checker._wordlist_dns_scan", return_value={"www.example.com": ["93.184.216.34"]}),
        patch("tools.subdomain_checker._resolve_single_subdomain", return_value=("api.example.com", ["93.184.216.35"])),
    ):
        res = subdomain_checker.discover_subdomains("example.com")

    assert res["status"] == "ok"
    assert res["total_found"] == 2
    by_name = {item["subdomain"]: item for item in res["subdomains"]}
    assert by_name["api.example.com"]["sources"] == ["crt.sh", "subfinder"]
    assert by_name["www.example.com"]["ips"] == ["93.184.216.34"]


def test_auth_protection_overview_and_api_assess(tmp_path: Path, monkeypatch):
    test_db = tmp_path / "test_trustgate.db"
    monkeypatch.setattr(db, "DB_PATH", test_db)
    db.init_db()

    fake_report = {
        "domain": "example.com",
        "scanned_at": "2026-11-28 18:00:00 UTC",
        "duration_ms": 125,
        "summary": {
            "tools_completed": 4,
            "tools_total": 4,
            "expiry_state": "Valid",
            "days_until_expiry": 200,
            "dns_records_count": 4,
            "subdomains_count": 2,
            "ip_addresses_count": 1,
        },
        "findings": [
            {"severity": "high", "category": "WHOIS", "title": "Sample High", "detail": "Test"},
            {"severity": "medium", "category": "DNS", "title": "Sample Medium", "detail": "Test"},
        ],
        "tools": {},
    }

    client = flask_app_module.app.test_client()

    # Unauthenticated requests are redirected for HTML and 401 for API
    assert client.get("/").status_code == 302
    assert "/login" in client.get("/").headers["Location"]
    assert client.get("/assess").status_code == 302
    assert client.post("/api/assess", json={"domain": "example.com"}).status_code == 401
    assert client.post("/api/tools/dns_records", json={"domain": "example.com"}).status_code == 401
    assert client.get("/api/history").status_code == 401

    # Invalid registration fails cleanly (including whitespace-only password)
    bad_reg = client.post(
        "/register",
        data={
            "username": "ab",
            "email": "not-an-email",
            "password": "        ",
            "confirm_password": "        ",
        },
    )
    assert bad_reg.status_code == 400

    # Valid registration signs user in and redirects to overview
    reg_resp = client.post(
        "/register",
        data={
            "username": "apekshya",
            "email": "apekshya@example.com",
            "password": "StrongPassword123",
            "confirm_password": "StrongPassword123",
        },
        follow_redirects=True,
    )
    assert reg_resp.status_code == 200
    assert b"Security Assessment Overview" in reg_resp.data
    assert b"apekshya" in reg_resp.data

    # Input validation still returns 400 when authenticated
    assert client.post("/api/assess", json={"domain": "127.0.0.1"}).status_code == 400

    # Authenticated scan saves to SQLite and updates overview stats
    with patch("app.run_full_assessment", return_value=fake_report):
        ok_resp = client.post("/api/assess", json={"domain": "example.com"})
        assert ok_resp.status_code == 200
        payload = ok_resp.get_json()
        assert payload["domain"] == "example.com"
        scan_id = payload["scan_id"]

    hist_resp = client.get(f"/api/history/{scan_id}")
    assert hist_resp.status_code == 200
    assert hist_resp.get_json()["domain"] == "example.com"

    overview_api = client.get("/api/overview").get_json()
    assert overview_api["stats"]["total_scans"] == 1
    assert overview_api["stats"]["unique_targets"] == 1
    assert overview_api["stats"]["total_high_findings"] == 1
    assert overview_api["stats"]["total_medium_findings"] == 1

    # Open saved report in /assess?scan_id=... and check single-tool API routes
    assess_preload = client.get(f"/assess?scan_id={scan_id}")
    assert assess_preload.status_code == 200
    assert b"example.com" in assess_preload.data
    assert client.post("/api/tools/nonexistent", json={"domain": "example.com"}).status_code == 404

    with patch("app.check_dns_records", return_value={"domain": "example.com", "status": "ok"}):
        tool_resp = client.post("/api/tools/dns_records", json={"domain": "example.com"})
        assert tool_resp.status_code == 200
        assert tool_resp.get_json()["status"] == "ok"

    # Website assessment API saves web workflow separately and updates overview stats
    fake_web_report = {
        "assessment_type": "web",
        "domain": "http://localhost/dvwa/",
        "target_url": "http://localhost/dvwa/",
        "hostname": "localhost",
        "resolved_ips": ["127.0.0.1"],
        "scanned_at": "2026-12-06 02:00:00 UTC",
        "duration_ms": 40,
        "summary": {
            "tools_completed": 2,
            "tools_total": 2,
            "http_status": 200,
            "https_active": False,
            "headers_present": 0,
            "headers_missing": 6,
            "cookies_count": 2,
            "insecure_cookies_count": 2,
            "findings_high": 1,
            "findings_medium": 3,
            "findings_low": 2,
        },
        "findings": [
            {"severity": "high", "category": "Headers", "title": "CSP missing", "detail": "Test"},
        ],
        "tools": {
            "security_headers": {"headers": [], "disclosures": [], "target_url": "http://localhost/dvwa/", "final_url": "http://localhost/dvwa/login.php", "https_active": False, "redirect_count": 1},
            "cookie_security": {"cookies": []},
        },
    }

    with patch("app.run_web_assessment", return_value=fake_web_report):
        web_resp = client.post("/api/assess-web", json={"url": "http://localhost/dvwa/"})
        assert web_resp.status_code == 200
        web_payload = web_resp.get_json()
        assert web_payload["assessment_type"] == "web"
        web_scan_id = web_payload["scan_id"]

    overview_after_web = client.get("/api/overview").get_json()
    assert overview_after_web["stats"]["total_scans"] == 2
    assert overview_after_web["stats"]["domain_scans_count"] == 1
    assert overview_after_web["stats"]["web_scans_count"] == 1

    web_preload = client.get(f"/assess?scan_id={web_scan_id}")
    assert web_preload.status_code == 200
    assert b"http://localhost/dvwa/" in web_preload.data

    # Log out and verify protection returns
    client.post("/logout")
    assert client.get("/").status_code == 302
    assert client.get("/api/overview").status_code == 401

    # Register a second user and verify scan isolation (cannot read user 1's scan)
    client.post(
        "/register",
        data={
            "username": "seconduser",
            "email": "second@example.com",
            "password": "AnotherPassword123",
            "confirm_password": "AnotherPassword123",
        },
    )
    assert client.get(f"/api/history/{scan_id}").status_code == 404

    # Log back in as first user by email
    client.post("/logout")
    login_resp = client.post(
        "/login",
        data={"identifier": "apekshya@example.com", "password": "StrongPassword123"},
        follow_redirects=True,
    )
    assert login_resp.status_code == 200
    assert b"example.com" in login_resp.data


def test_normalize_web_target_and_web_checkers():
    local_target = normalize_web_target("localhost/dvwa")
    assert local_target["url"] == "http://localhost/dvwa"
    assert local_target["scheme"] == "http"
    assert local_target["hostname"] == "localhost"

    domain_target = normalize_web_target("example.com/app")
    assert domain_target["url"] == "https://example.com/app"

    with pytest.raises(ValueError):
        normalize_web_target("ftp://example.com")

    class FakeRawHeaders:
        def __init__(self, items):
            self._items = items

        def getlist(self, name):
            return list(self._items) if name.lower() == "set-cookie" else []

    fake_resp = SimpleNamespace(
        url="http://localhost/dvwa/login.php",
        status_code=200,
        headers={
            "Server": "Apache/2.4.58",
            "X-Powered-By": "PHP/8.2.12",
            "X-Content-Type-Options": "nosniff",
        },
        history=[],
        raw=SimpleNamespace(
            headers=FakeRawHeaders([
                "PHPSESSID=abc123; path=/; HttpOnly",
                "security=impossible; path=/",
            ])
        ),
    )

    headers_res = web_checker.analyze_security_headers(local_target, fake_resp)
    assert headers_res["present_count"] == 1
    assert headers_res["missing_count"] == 5
    assert len(headers_res["disclosures"]) == 2

    cookies_res = web_checker.analyze_cookie_security(local_target, fake_resp)
    assert cookies_res["total_cookies"] == 2
    assert cookies_res["insecure_count"] == 2
    by_cookie = {c["name"]: c for c in cookies_res["cookies"]}
    assert by_cookie["PHPSESSID"]["httponly"] is True
    assert by_cookie["security"]["httponly"] is False
    assert by_cookie["security"]["severity"] == "medium"


