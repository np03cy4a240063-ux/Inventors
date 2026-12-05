# TrustGate — Domain & Website Security Assessment PoC

A modular Flask security assessment portal implementing two clearly separated workflows backed by SQLite authentication and scan history:

1. **Domain Assessment** (for public domains such as `example.com`)
2. **Website Assessment** (for web targets such as local `http://localhost/dvwa/`)

## Implemented Tools

### Domain Assessment Workflow
| # | Tool | Technology | Module |
|---|------|------------|--------|
| 1 | Domain Information & Expiry | `python-whois` | `tools/domain_info.py` |
| 2 | DNS Records (`A`, `AAAA`, `MX`, `TXT`, `NS`, `CNAME`) | `dnspython` | `tools/dns_checker.py` |
| 3 | Subdomain Discovery | `Subfinder` / `Sublist3r` + `crt.sh` & `dnspython` | `tools/subdomain_checker.py` |
| 4 | IP Address Resolution & Reverse PTR | `socket` + `dnspython` | `tools/ip_resolver.py` |

### Website Assessment Workflow (DVWA / Web Apps)
| # | Tool | Technology | Module |
|---|------|------------|--------|
| 1 | HTTP Security Headers & Transport Check | `requests` | `tools/web_checker.py` |
| 2 | Cookie Security (`HttpOnly`, `Secure`, `SameSite`) | `requests` | `tools/web_checker.py` |

## Quick Start (Windows / VS Code)

1. Activate the virtual environment inside `TrustGate/`:
   ```powershell
   .venv\Scripts\activate
   ```

2. Run any tool individually from the CLI:
   ```powershell
   python -m tools.domain_info example.com
   python -m tools.dns_checker example.com
   python -m tools.subdomain_checker example.com
   python -m tools.ip_resolver example.com
   python -m tools.web_checker http://localhost/dvwa/
   ```

3. Start the Flask application:
   ```powershell
   python app.py
   ```
   Open `http://127.0.0.1:5000`, register an account (`/register`), sign in, view the Overview dashboard (`/`), and run Domain or Website assessments under **New Assessment** (`/assess`).

4. Run the automated test suite:
   ```powershell
   pytest -v
   ```
