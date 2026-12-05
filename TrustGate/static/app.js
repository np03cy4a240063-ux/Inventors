(() => {
  const mainEl = document.querySelector("main.main-grid");
  const form = document.getElementById("scan-form");
  const domainInput = document.getElementById("domain-input");
  const scanBtn = document.getElementById("scan-btn");
  const exportBtn = document.getElementById("export-btn");
  const statusBanner = document.getElementById("status-banner");
  const emptyState = document.getElementById("empty-state");
  const resultsRoot = document.getElementById("results-root");
  const webResultsRoot = document.getElementById("web-results-root");
  const historyList = document.getElementById("history-list");
  const subdomainFilter = document.getElementById("subdomain-filter");

  const modeDomainBtn = document.getElementById("mode-domain-btn");
  const modeWebBtn = document.getElementById("mode-web-btn");
  const domainQuickTargets = document.getElementById("domain-quick-targets");
  const webQuickTargets = document.getElementById("web-quick-targets");

  let activeMode = mainEl?.dataset.initialMode === "web" ? "web" : "domain";
  let latestReport = null;

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function pill(text, tone = "neutral") {
    return el("span", `pill pill-${tone}`, text);
  }

  function setMode(mode) {
    activeMode = mode === "web" ? "web" : "domain";
    modeDomainBtn.classList.toggle("active", activeMode === "domain");
    modeWebBtn.classList.toggle("active", activeMode === "web");
    domainQuickTargets.classList.toggle("hidden", activeMode !== "domain");
    webQuickTargets.classList.toggle("hidden", activeMode !== "web");

    if (activeMode === "web") {
      domainInput.placeholder = "Enter a website URL (e.g., http://localhost/dvwa/)";
      scanBtn.textContent = "Run Website Assessment";
    } else {
      domainInput.placeholder = "Enter an authorised domain (e.g., example.com)";
      scanBtn.textContent = "Run Domain Assessment";
    }
  }

  function showBanner(message, type) {
    statusBanner.className = `status-banner ${type}`;
    statusBanner.textContent = message;
  }

  function hideBanner() {
    statusBanner.className = "status-banner hidden";
    statusBanner.textContent = "";
  }

  function toneForExpiry(state) {
    if (state === "Valid") return "ok";
    if (state === "Expiring Soon") return "medium";
    if (state === "Expired") return "high";
    return "neutral";
  }

  function toneForSeverity(severity) {
    if (["ok", "medium", "high", "low", "info"].includes(severity)) return severity;
    return "neutral";
  }

  function toneForStatus(status) {
    if (status === "found" || status === "ok" || status === "present") return "ok";
    if (status === "no_records" || status === "unavailable" || status === "missing") return "neutral";
    if (status === "timeout" || status === "weak") return "medium";
    if (status === "nxdomain" || status === "error") return "high";
    return "info";
  }

  function renderFindingsList(containerId, findings) {
    const container = document.getElementById(containerId);
    container.replaceChildren();
    if (!findings || findings.length === 0) {
      container.appendChild(el("p", "muted", "No findings generated."));
      return;
    }
    for (const item of findings) {
      const row = el("div", "finding-item");
      row.appendChild(pill(`${item.category} · ${String(item.severity || "info").toUpperCase()}`, toneForSeverity(item.severity)));
      const textWrap = el("div", "finding-text");
      textWrap.appendChild(el("strong", "", item.title));
      textWrap.appendChild(el("span", "", item.detail));
      row.appendChild(textWrap);
      container.appendChild(row);
    }
  }

  function renderWhois(whoisTool) {
    const body = document.getElementById("whois-body");
    body.replaceChildren();

    if (whoisTool.status !== "ok" || !whoisTool.data) {
      body.appendChild(
        el("div", "notice-box", whoisTool.error || "WHOIS information is unavailable for this domain.")
      );
      return;
    }

    const d = whoisTool.data;
    const grid = el("div", "kv-grid");
    const fields = [
      ["Registered Domain", d.registered_domain],
      ["Registrar", d.registrar],
      ["Organization", d.organization],
      ["Country", d.country],
      ["Created Date", d.creation_date],
      ["Updated Date", d.updated_date],
      ["Expiration Date", d.expiration_date],
      [
        "Expiry Status",
        d.days_until_expiry !== null && d.days_until_expiry !== undefined
          ? `${d.expiry_state} (${d.days_until_expiry} days)`
          : d.expiry_state,
      ],
    ];

    for (const [label, value] of fields) {
      const box = el("div", "kv-box");
      box.appendChild(el("span", "kv-label", label));
      box.appendChild(el("span", "kv-val", value || "Unavailable"));
      grid.appendChild(box);
    }
    body.appendChild(grid);

    if (d.name_servers && d.name_servers.length > 0) {
      const nsWrap = el("div", "tag-list");
      nsWrap.appendChild(el("span", "muted", "Name Servers:"));
      for (const ns of d.name_servers) {
        nsWrap.appendChild(pill(ns, "accent"));
      }
      body.appendChild(nsWrap);
    }

    if (d.domain_statuses && d.domain_statuses.length > 0) {
      const statusWrap = el("div", "tag-list");
      statusWrap.appendChild(el("span", "muted", "EPP Statuses:"));
      for (const st of d.domain_statuses.slice(0, 6)) {
        statusWrap.appendChild(pill(st.split(" ")[0], "neutral"));
      }
      body.appendChild(statusWrap);
    }
  }

  function renderDns(dnsTool) {
    const body = document.getElementById("dns-body");
    body.replaceChildren();

    const wrap = el("div", "table-wrap");
    const table = el("table");
    const thead = el("thead");
    const headRow = el("tr");
    for (const col of ["Type", "Status", "TTL", "Values"]) {
      headRow.appendChild(el("th", "", col));
    }
    thead.appendChild(headRow);
    table.appendChild(thead);

    const tbody = el("tbody");
    const order = ["A", "AAAA", "MX", "TXT", "NS", "CNAME"];
    for (const rtype of order) {
      const entry = dnsTool.records[rtype];
      if (!entry) continue;
      const tr = el("tr");
      tr.appendChild(el("td", "", rtype));

      const statusTd = el("td");
      statusTd.appendChild(pill(entry.message || entry.status, toneForStatus(entry.status)));
      tr.appendChild(statusTd);

      tr.appendChild(el("td", "", entry.ttl !== null && entry.ttl !== undefined ? `${entry.ttl}s` : "—"));

      const valTd = el("td");
      if (entry.records && entry.records.length > 0) {
        const ul = el("ul", "record-list");
        for (const rec of entry.records) {
          ul.appendChild(el("li", "", rec));
        }
        valTd.appendChild(ul);
      } else {
        valTd.appendChild(el("span", "muted", "—"));
      }
      tr.appendChild(valTd);
      tbody.appendChild(tr);
    }

    table.appendChild(tbody);
    wrap.appendChild(table);
    body.appendChild(wrap);
  }

  function renderSubdomainTable(subdomains, filterText = "") {
    const body = document.getElementById("subdomain-body");
    const showing = document.getElementById("subdomain-showing");
    body.replaceChildren();

    const needle = filterText.trim().toLowerCase();
    const filtered = needle
      ? subdomains.filter((s) => s.subdomain.toLowerCase().includes(needle))
      : subdomains;

    showing.textContent = `Showing ${filtered.length} of ${subdomains.length}`;

    if (filtered.length === 0) {
      body.appendChild(
        el("div", "notice-box", subdomains.length === 0 ? "No subdomains discovered." : "No subdomains match your filter.")
      );
      return;
    }

    const wrap = el("div", "table-wrap");
    const table = el("table");
    const thead = el("thead");
    const headRow = el("tr");
    for (const col of ["Subdomain", "Discovery Source(s)", "Resolved IPv4"]) {
      headRow.appendChild(el("th", "", col));
    }
    thead.appendChild(headRow);
    table.appendChild(thead);

    const tbody = el("tbody");
    for (const item of filtered) {
      const tr = el("tr");
      tr.appendChild(el("td", "", item.subdomain));

      const srcTd = el("td");
      const srcWrap = el("div", "tag-list");
      srcWrap.style.marginTop = "0";
      for (const src of item.sources || []) {
        srcWrap.appendChild(pill(src, "accent"));
      }
      srcTd.appendChild(srcWrap);
      tr.appendChild(srcTd);

      const ipTd = el("td");
      if (item.ips && item.ips.length > 0) {
        ipTd.textContent = item.ips.join(", ");
      } else {
        ipTd.appendChild(el("span", "muted", "Unresolved / Passive only"));
      }
      tr.appendChild(ipTd);
      tbody.appendChild(tr);
    }

    table.appendChild(tbody);
    wrap.appendChild(table);
    body.appendChild(wrap);
  }

  function renderSubdomains(subTool) {
    const enginesEl = document.getElementById("subdomain-engines");
    enginesEl.replaceChildren();
    for (const eng of subTool.engines || []) {
      const tone = eng.status === "ok" ? "ok" : "neutral";
      enginesEl.appendChild(pill(`${eng.engine}: ${eng.detail}`, tone));
    }
    subdomainFilter.value = "";
    renderSubdomainTable(subTool.subdomains || []);
  }

  function renderIps(ipTool) {
    const body = document.getElementById("ip-body");
    body.replaceChildren();

    const addresses = ipTool.addresses || [];
    if (addresses.length === 0) {
      body.appendChild(el("div", "notice-box", "No IPv4 or IPv6 addresses could be resolved for this domain."));
      return;
    }

    const wrap = el("div", "table-wrap");
    const table = el("table");
    const thead = el("thead");
    const headRow = el("tr");
    for (const col of ["IP Address", "Version", "Scope", "Resolved By", "Reverse DNS (PTR)"]) {
      headRow.appendChild(el("th", "", col));
    }
    thead.appendChild(headRow);
    table.appendChild(thead);

    const tbody = el("tbody");
    for (const row of addresses) {
      const tr = el("tr");
      tr.appendChild(el("td", "", row.ip));
      tr.appendChild(el("td", "", row.version));

      const scopeTd = el("td");
      scopeTd.appendChild(pill(row.scope, row.scope === "Public" ? "ok" : "medium"));
      tr.appendChild(scopeTd);

      const srcTd = el("td");
      const wrapSrc = el("div", "tag-list");
      wrapSrc.style.marginTop = "0";
      for (const s of row.sources || []) {
        wrapSrc.appendChild(pill(s, "accent"));
      }
      srcTd.appendChild(wrapSrc);
      tr.appendChild(srcTd);

      tr.appendChild(el("td", "", row.ptr || "No PTR record"));
      tbody.appendChild(tr);
    }

    table.appendChild(tbody);
    wrap.appendChild(table);
    body.appendChild(wrap);
  }

  function renderWebHeaders(headersTool) {
    const body = document.getElementById("web-headers-body");
    body.replaceChildren();

    const infoGrid = el("div", "kv-grid");
    infoGrid.style.marginBottom = "12px";
    for (const [label, value] of [
      ["Requested URL", headersTool.target_url],
      ["Final URL", headersTool.final_url],
      ["Redirects Followed", String(headersTool.redirect_count || 0)],
      ["Transport", headersTool.https_active ? "HTTPS Active" : "Plain HTTP (No TLS)"],
    ]) {
      const box = el("div", "kv-box");
      box.appendChild(el("span", "kv-label", label));
      box.appendChild(el("span", "kv-val", value));
      infoGrid.appendChild(box);
    }
    body.appendChild(infoGrid);

    const wrap = el("div", "table-wrap");
    const table = el("table");
    const thead = el("thead");
    const headRow = el("tr");
    for (const col of ["Security Header", "Status", "Severity", "Observed Value", "Guidance"]) {
      headRow.appendChild(el("th", "", col));
    }
    thead.appendChild(headRow);
    table.appendChild(thead);

    const tbody = el("tbody");
    for (const h of headersTool.headers || []) {
      const tr = el("tr");
      tr.appendChild(el("td", "", h.header));

      const stTd = el("td");
      stTd.appendChild(pill(h.status, toneForStatus(h.status)));
      tr.appendChild(stTd);

      const sevTd = el("td");
      sevTd.appendChild(pill(String(h.severity).toUpperCase(), toneForSeverity(h.severity)));
      tr.appendChild(sevTd);

      tr.appendChild(el("td", "", h.value));
      tr.appendChild(el("td", "muted", h.status === "present" ? h.explanation : h.remediation));
      tbody.appendChild(tr);
    }

    table.appendChild(tbody);
    wrap.appendChild(table);
    body.appendChild(wrap);

    if (headersTool.disclosures && headersTool.disclosures.length > 0) {
      const discWrap = el("div", "tag-list");
      discWrap.appendChild(el("span", "muted", "Server Information Disclosures:"));
      for (const d of headersTool.disclosures) {
        discWrap.appendChild(pill(`${d.header}: ${d.value}`, "low"));
      }
      body.appendChild(discWrap);
    }
  }

  function renderWebCookies(cookieTool) {
    const body = document.getElementById("web-cookies-body");
    body.replaceChildren();

    const cookies = cookieTool.cookies || [];
    if (cookies.length === 0) {
      body.appendChild(
        el("div", "notice-box", "No Set-Cookie headers were returned by the target on this request.")
      );
      return;
    }

    const wrap = el("div", "table-wrap");
    const table = el("table");
    const thead = el("thead");
    const headRow = el("tr");
    for (const col of ["Cookie", "HttpOnly", "Secure", "SameSite", "Severity", "Issues"]) {
      headRow.appendChild(el("th", "", col));
    }
    thead.appendChild(headRow);
    table.appendChild(thead);

    const tbody = el("tbody");
    for (const c of cookies) {
      const tr = el("tr");
      tr.appendChild(el("td", "", c.name));

      const httpTd = el("td");
      httpTd.appendChild(pill(c.httponly ? "Yes" : "Missing", c.httponly ? "ok" : "high"));
      tr.appendChild(httpTd);

      const secTd = el("td");
      secTd.appendChild(pill(c.secure ? "Yes" : "Missing", c.secure ? "ok" : "medium"));
      tr.appendChild(secTd);

      const ssTd = el("td");
      ssTd.appendChild(pill(c.samesite, c.samesite === "Not Set" ? "medium" : "ok"));
      tr.appendChild(ssTd);

      const sevTd = el("td");
      sevTd.appendChild(pill(String(c.severity).toUpperCase(), toneForSeverity(c.severity)));
      tr.appendChild(sevTd);

      const issueText = c.issues && c.issues.length > 0 ? c.issues.join("; ") : "No issues detected";
      tr.appendChild(el("td", "", issueText));
      tbody.appendChild(tr);
    }

    table.appendChild(tbody);
    wrap.appendChild(table);
    body.appendChild(wrap);
  }

  function renderDomainReport(report) {
    setMode("domain");
    emptyState.classList.add("hidden");
    webResultsRoot.classList.add("hidden");
    resultsRoot.classList.remove("hidden");

    document.getElementById("meta-domain").textContent = report.domain;
    document.getElementById("meta-scanned-at").textContent = `Scanned: ${report.scanned_at}`;
    document.getElementById("meta-duration").textContent = `${report.duration_ms} ms`;

    const s = report.summary;
    document.getElementById("kpi-expiry").textContent = s.expiry_state || "Unavailable";
    document.getElementById("kpi-expiry-sub").textContent =
      s.days_until_expiry !== null && s.days_until_expiry !== undefined
        ? `${s.days_until_expiry} days until expiry`
        : "Expiry date unavailable";

    document.getElementById("kpi-dns").textContent = String(s.dns_records_count);
    document.getElementById("kpi-subdomains").textContent = String(s.subdomains_count);
    document.getElementById("kpi-subdomains-sub").textContent =
      `${report.tools.subdomains.resolved_count} actively resolved`;

    document.getElementById("kpi-ips").textContent = String(s.ip_addresses_count);
    document.getElementById("kpi-ips-sub").textContent =
      `IPv4: ${report.tools.ip_resolution.ipv4_count} · IPv6: ${report.tools.ip_resolution.ipv6_count}`;

    renderFindingsList("findings-list", report.findings);
    renderWhois(report.tools.domain_info);
    renderDns(report.tools.dns_records);
    renderSubdomains(report.tools.subdomains);
    renderIps(report.tools.ip_resolution);
  }

  function renderWebReport(report) {
    setMode("web");
    emptyState.classList.add("hidden");
    resultsRoot.classList.add("hidden");
    webResultsRoot.classList.remove("hidden");

    document.getElementById("web-meta-url").textContent = report.target_url || report.domain;
    const ips = report.resolved_ips || [];
    document.getElementById("web-meta-ips").textContent = ips.length ? `IP: ${ips.join(", ")}` : "IP unresolved";
    document.getElementById("web-meta-scanned-at").textContent = `Scanned: ${report.scanned_at}`;
    document.getElementById("web-meta-duration").textContent = `${report.duration_ms} ms`;

    const s = report.summary;
    document.getElementById("web-kpi-status").textContent = `HTTP ${s.http_status}`;
    document.getElementById("web-kpi-https").textContent = s.https_active ? "HTTPS enforced" : "Plain HTTP";
    document.getElementById("web-kpi-headers").textContent = `${s.headers_present} / ${s.headers_present + s.headers_missing}`;
    document.getElementById("web-kpi-cookies").textContent = String(s.cookies_count);
    document.getElementById("web-kpi-cookies-sub").textContent = `${s.insecure_cookies_count} with missing attributes`;
    document.getElementById("web-kpi-findings").textContent = `${s.findings_high} / ${s.findings_medium} / ${s.findings_low}`;

    renderFindingsList("web-findings-list", report.findings);
    renderWebHeaders(report.tools.security_headers);
    renderWebCookies(report.tools.cookie_security);
  }

  function renderReport(report) {
    latestReport = report;
    exportBtn.disabled = false;
    if (report.assessment_type === "web") {
      renderWebReport(report);
    } else {
      renderDomainReport(report);
    }
  }

  async function refreshHistory() {
    try {
      const resp = await fetch("/api/history");
      if (!resp.ok) return;
      const data = await resp.json();
      historyList.replaceChildren();
      if (!data.scans || data.scans.length === 0) {
        historyList.appendChild(el("p", "muted", "No scans saved yet."));
        return;
      }
      for (const scan of data.scans) {
        const btn = el("button", "history-item");
        btn.type = "button";
        btn.dataset.scanId = String(scan.id);

        const top = el("div", "history-top");
        top.appendChild(el("strong", "", scan.domain));
        if (scan.assessment_type === "web") {
          top.appendChild(pill(`Web · ${scan.expiry_state || "HTTP"}`, "accent"));
        } else {
          top.appendChild(pill(scan.expiry_state || "Unknown", toneForExpiry(scan.expiry_state)));
        }
        btn.appendChild(top);

        const meta = el("div", "history-meta");
        meta.appendChild(el("span", "", scan.scanned_at));
        if (scan.assessment_type === "web") {
          meta.appendChild(el("span", "", `Findings — High: ${scan.findings_high} · Med: ${scan.findings_medium}`));
        } else {
          meta.appendChild(
            el("span", "", `DNS: ${scan.dns_records_count} · Sub: ${scan.subdomains_count} · IP: ${scan.ip_addresses_count}`)
          );
        }
        btn.appendChild(meta);
        historyList.appendChild(btn);
      }
    } catch {
      // Ignore silent sidebar refresh failures
    }
  }

  async function runAssessment(targetValue) {
    const isWeb = activeMode === "web";
    const endpoint = isWeb ? "/api/assess-web" : "/api/assess";
    const payload = isWeb ? { url: targetValue } : { domain: targetValue };
    const statusText = isWeb
      ? `Running HTTP Security Headers and Cookie Security checks on "${targetValue}"...`
      : `Running WHOIS, DNS, Subdomain, and IP checks for "${targetValue}"...`;

    showBanner(statusText, "loading");
    scanBtn.disabled = true;
    scanBtn.textContent = "Scanning...";

    try {
      const resp = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (resp.status === 401) {
        window.location.href = "/login";
        return;
      }
      const data = await resp.json();
      if (!resp.ok) {
        showBanner(data.error || "Assessment failed.", "error");
        return;
      }
      hideBanner();
      renderReport(data);
      refreshHistory();
    } catch (err) {
      showBanner(`Network error contacting TrustGate API: ${err.message}`, "error");
    } finally {
      scanBtn.disabled = false;
      setMode(activeMode);
    }
  }

  modeDomainBtn.addEventListener("click", () => setMode("domain"));
  modeWebBtn.addEventListener("click", () => setMode("web"));

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    runAssessment(domainInput.value);
  });

  document.querySelectorAll(".chip[data-target]").forEach((chip) => {
    chip.addEventListener("click", () => {
      const target = chip.getAttribute("data-target");
      const mode = chip.getAttribute("data-mode") || "domain";
      setMode(mode);
      domainInput.value = target;
      runAssessment(target);
    });
  });

  subdomainFilter.addEventListener("input", () => {
    if (!latestReport || latestReport.assessment_type === "web") return;
    renderSubdomainTable(latestReport.tools.subdomains.subdomains || [], subdomainFilter.value);
  });

  historyList.addEventListener("click", async (event) => {
    const item = event.target.closest(".history-item[data-scan-id]");
    if (!item) return;
    const scanId = item.getAttribute("data-scan-id");
    showBanner("Loading saved scan from SQLite...", "loading");
    try {
      const resp = await fetch(`/api/history/${scanId}`);
      if (resp.status === 401) {
        window.location.href = "/login";
        return;
      }
      const data = await resp.json();
      if (!resp.ok) {
        showBanner(data.error || "Could not load saved scan.", "error");
        return;
      }
      domainInput.value = data.domain;
      hideBanner();
      renderReport(data);
    } catch (err) {
      showBanner(`Failed to load saved scan: ${err.message}`, "error");
    }
  });

  exportBtn.addEventListener("click", () => {
    if (!latestReport) return;
    const blob = new Blob([JSON.stringify(latestReport, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    const safeName = latestReport.domain.replace(/[^A-Za-z0-9._-]+/g, "_");
    a.download = `trustgate_${safeName}.json`;
    a.click();
    URL.revokeObjectURL(url);
  });

  setMode(activeMode);

  const initialScript = document.getElementById("initial-report");
  if (initialScript) {
    try {
      const initialData = JSON.parse(initialScript.textContent);
      if (initialData && initialData.domain) {
        domainInput.value = initialData.domain;
        renderReport(initialData);
      }
    } catch {
      // Ignore malformed preload payload
    }
  }
})();
