(function () {
  // 3-Theme Handling (Swiss Porcelain, Studio Carbon, Warm Humanist)
  function setTheme(theme) {
    const val = ['light', 'dark', 'warm'].includes(theme) ? theme : 'light';
    document.documentElement.setAttribute('data-theme', val);
    localStorage.setItem('lbk_theme', val);
    document.querySelectorAll('.theme-pill').forEach((p) => {
      p.classList.toggle('active', p.dataset.themeVal === val);
    });
  }
  const savedTheme = localStorage.getItem('lbk_theme') || 'light';
  setTheme(savedTheme);

  document.querySelectorAll('.theme-pill').forEach((p) => {
    p.addEventListener('click', () => setTheme(p.dataset.themeVal));
  });

  let extractedClaims = {};

  function showLiteError(message) {
    const banner = document.getElementById('liteErrorBanner');
    if (!banner) return;
    banner.textContent = message;
    banner.style.display = 'block';
  }

  function clearLiteError() {
    const banner = document.getElementById('liteErrorBanner');
    if (!banner) return;
    banner.textContent = '';
    banner.style.display = 'none';
  }

  // Auto-extract listing specs
  document.getElementById('extractSpecsBtn').addEventListener('click', async function () {
    const text = document.getElementById('listingPasteInput').value.trim();
    if (!text) {
      alert('Please paste some listing text first.');
      return;
    }
    clearLiteError();
    try {
      const res = await fetch('/api/parse-listing', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text: text }),
      });
      if (res.ok) {
        const data = await res.json();
        extractedClaims = data.claims || {};
        const found = [];
        if (extractedClaims.model) found.push('Model: ' + extractedClaims.model);
        if (extractedClaims.ram_gib) found.push('RAM: ' + extractedClaims.ram_gib + 'GB');
        if (extractedClaims.storage_gb) found.push('Storage: ' + extractedClaims.storage_gb + 'GB');
        if (extractedClaims.cpu_model) found.push('CPU: ' + extractedClaims.cpu_model);
        alert(
          'Extracted Claims:\n' +
            (found.length
              ? found.join('\n')
              : 'No specific hardware counters matched. Standard diagnostics will still run.'),
        );
      }
    } catch (_e) {
      showLiteError('Could not parse listing text via local engine.');
    }
  });

  // Auto-detect local host specs
  const autoBtn = document.getElementById('liteAutoDetectBtn');
  if (autoBtn) {
    autoBtn.addEventListener('click', async function () {
      const labelEl = document.getElementById('liteAutoDetectBtnLabel') || autoBtn;
      const origLabel = labelEl.textContent;
      autoBtn.disabled = true;
      labelEl.textContent = 'Querying Hardware…';
      clearLiteError();
      try {
        const res = await fetch('/api/probe');
        if (res.ok) {
          const data = await res.json();
          if (data.system?.model) extractedClaims.model = data.system.model;
          if (data.memory?.total_gib) extractedClaims.ram_gib = Math.round(data.memory.total_gib);
          else if (data.memory?.total_bytes) extractedClaims.ram_gib = Math.round(data.memory.total_bytes / 1024 ** 3);
          if (data.storage?.total_capacity_gb) extractedClaims.storage_gb = data.storage.total_capacity_gb;
          else if (data.storage?.devices?.length > 0) {
            let totalB = 0;
            data.storage.devices.forEach((d) => {
              totalB += d.capacity_bytes || 0;
            });
            extractedClaims.storage_gb = Math.round(totalB / 1e9);
          }
          if (data.cpu?.model) extractedClaims.cpu_model = data.cpu.model;

          const detectedList = [];
          if (extractedClaims.model) detectedList.push(extractedClaims.model);
          if (extractedClaims.ram_gib) detectedList.push(extractedClaims.ram_gib + 'GB RAM');
          if (extractedClaims.storage_gb) detectedList.push(extractedClaims.storage_gb + 'GB SSD');
          if (extractedClaims.cpu_model) detectedList.push(extractedClaims.cpu_model.split('@')[0].trim());

          const input = document.getElementById('listingPasteInput');
          if (input && detectedList.length) {
            input.value = detectedList.join(' · ');
          }
          labelEl.textContent = 'Specs Auto-Detected';
        } else {
          labelEl.textContent = 'Probe Unavailable';
          showLiteError('Local engine hardware probe returned an error.');
        }
      } catch (_e) {
        labelEl.textContent = 'Probe Unavailable';
        showLiteError('Could not reach the local Xflash engine for hardware detection.');
      } finally {
        setTimeout(() => {
          labelEl.textContent = origLabel;
          autoBtn.disabled = false;
        }, 2000);
      }
    });
  }

  // Quick Screen dead-pixel test
  const screenModal = document.getElementById('quickScreenModal');
  const colors = ['#000000', '#ffffff', '#ff0000', '#00ff00', '#0000ff', '#ffff00'];
  let colorIdx = 0;
  document.getElementById('quickScreenBtn').addEventListener('click', function () {
    colorIdx = 0;
    screenModal.style.background = colors[0];
    screenModal.style.display = 'block';
    if (screenModal.requestFullscreen) screenModal.requestFullscreen().catch(() => {});
  });
  screenModal.addEventListener('click', function () {
    colorIdx = (colorIdx + 1) % colors.length;
    screenModal.style.background = colors[colorIdx];
  });
  window.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && screenModal.style.display === 'block') {
      screenModal.style.display = 'none';
      if (document.exitFullscreen) document.exitFullscreen().catch(() => {});
    }
  });

  // Run live scan (never fabricate healthy metrics if the engine is unreachable)
  document.getElementById('liteScanBtn').addEventListener('click', async function () {
    const btn = document.getElementById('liteScanBtn');
    const labelEl = document.getElementById('liteScanBtnLabel') || btn;
    const origLabel = labelEl.textContent;
    btn.disabled = true;
    labelEl.textContent = 'Inspecting hardware…';
    clearLiteError();
    try {
      const res = await fetch('/api/inspect/live', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ claims: extractedClaims, operator_notes: 'Xflash Lite Quick Buyer Inspection' }),
      });
      if (!res.ok) {
        let msg = `Live hardware inspection failed (${res.status}).`;
        try {
          const errBody = await res.json();
          if (errBody && errBody.error) msg = String(errBody.error);
        } catch (_ignored) {}
        showLiteError(msg);
        return;
      }
      const session = await res.json();
      renderLiteSession(session);
    } catch (_err) {
      showLiteError('Local Xflash engine unreachable. Start Xflash locally and retry—synthetic metrics were not substituted.');
    } finally {
      labelEl.textContent = origLabel;
      btn.disabled = false;
    }
  });

  // Load sample demo
  document.getElementById('quickSampleBtn').addEventListener('click', async function () {
    clearLiteError();
    const sampleSnapshot = {
      system: { manufacturer: 'Lenovo', model: 'ThinkPad T14 Gen 2' },
      cpu: { model: '11th Gen Intel(R) Core(TM) i7-1165G7 @ 2.80GHz', cores: 4, threads: 8 },
      memory: { total_bytes: 16428789760 },
      storage: {
        devices: [
          {
            name: 'nvme0n1',
            model: 'SAMSUNG MZVL2512HCJQ-00BL7',
            capacity_bytes: 512110190592,
            protocol: 'NVMe',
            smart: { percentage_used: 4, media_errors: 0, critical_warning: 0, power_on_hours: 1420 },
          },
        ],
      },
      battery: {
        present: true,
        design_capacity_mwh: 50500,
        full_charge_capacity_mwh: 44200,
        cycle_count: 88,
        status: 'Discharging',
      },
      display: { connector: 'eDP-1', resolution: '1920x1080', refresh_hz: 60.0 },
    };
    const res = await fetch('/api/inspect/snapshot', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ snapshot: sampleSnapshot, operator_notes: 'Sample demo' }),
    });
    if (res.ok) {
      const session = await res.json();
      renderLiteSession(session);
    }
  });

  // Render results
  function renderLiteSession(session) {
    window.currentLiteSessionId = session.id;
    const report = session.report || {};
    const snapshot = session.snapshot || {};

    document.getElementById('liteVerdictCard').style.display = 'block';
    document.getElementById('liteMetricsGrid').style.display = 'grid';
    document.getElementById('liteComparisonCard').style.display = 'block';
    document.getElementById('liteFindingsCard').style.display = 'block';
    document.getElementById('liteExportBar').style.display = 'block';

    const card = document.getElementById('liteVerdictCard');
    const verdictHeader = document.getElementById('liteVerdictHeader');
    const verdictDesc = document.getElementById('liteVerdictDesc');

    let criticalCount = 0;
    let warningCount = 0;
    (report.findings || []).forEach((f) => {
      if (f.severity === 'critical' || f.severity === 'high') criticalCount++;
      if (f.severity === 'warning') warningCount++;
    });

    card.className = 'verdict-box';
    if (criticalCount > 0) {
      card.classList.add('failed');
      verdictHeader.innerText = 'CRITICAL EVIDENCE — INVESTIGATE';
      verdictDesc.innerText = `Detected ${criticalCount} critical or high-severity finding(s). Review the evidence and recommended next action before deciding.`;
    } else if (warningCount > 0) {
      card.classList.add('warning');
      verdictHeader.innerText = 'REVIEW FINDINGS WITH THE SELLER';
      verdictDesc.innerText = `Found ${warningCount} warning(s) such as battery wear or spec mismatch. Use these points to negotiate a discount.`;
    } else if (String(report.risk_state || '').toLowerCase() === 'insufficient_data') {
      card.classList.add('warning');
      verdictHeader.innerText = 'INCONCLUSIVE — MISSING TELEMETRY';
      verdictDesc.innerText = 'Some sensors were unavailable or unreadable. Never treat missing measurements as a pass.';
    } else {
      card.classList.add('passed');
      verdictHeader.innerText = 'NO ANOMALY IN COMPLETED CHECKS';
      verdictDesc.innerText = 'Evaluated sensors matched expectations. Always complete physical screen, port, and chassis checks.';
    }

    const batMwh = snapshot.battery?.full_charge_capacity_mwh || 0;
    const desMwh = snapshot.battery?.design_capacity_mwh || 0;
    const batWear = desMwh > 0 ? Math.max(0, 100 - (batMwh / desMwh) * 100) : null;
    const mediaErr = snapshot.storage?.devices?.[0]?.media_errors ?? snapshot.storage?.devices?.[0]?.smart?.media_errors ?? null;
    const matchStatus = (status) => status === 'passed' ? true : ['warning', 'high', 'critical'].includes(status) ? false : null;
    const coverage = report.coverage || {};

    fetch('/api/bargaining-advice', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        findings: report.findings || [],
        ram_match: matchStatus(coverage.memory_capacity_claim),
        storage_match: matchStatus(coverage.storage_capacity_claim),
        battery_wear_pct: batWear,
        thermal_throttling: null,
        media_errors: mediaErr,
      }),
    })
      .then((r) => r.json())
      .then((advice) => {
        const ul = document.getElementById('bargainingPointsList');
        ul.replaceChildren();
        if (advice && advice.bargaining_points && advice.bargaining_points.length > 0) {
          document.getElementById('bargainingAdviceBox').style.display = 'block';
          advice.bargaining_points.forEach((pt) => {
            const li = document.createElement('li');
            li.textContent = String(pt);
            ul.appendChild(li);
          });
        } else {
          document.getElementById('bargainingAdviceBox').style.display = 'none';
        }
      })
      .catch(() => {});

    if (snapshot.battery && desMwh > 0) {
      const health = Math.round((batMwh / desMwh) * 100);
      document.getElementById('liteBatVal').innerText = `${health}%`;
      document.getElementById('liteBatSub').innerText = `${snapshot.battery.cycle_count ?? 'Unknown'} cycles logged`;
    } else {
      document.getElementById('liteBatVal').innerText = 'Unavailable';
      document.getElementById('liteBatSub').innerText = 'No battery telemetry';
    }

    const dev = snapshot.storage?.devices?.[0];
    if (dev && (dev.nvme_percentage_used !== undefined || dev.media_errors !== undefined || dev.smart)) {
      const used = dev.nvme_percentage_used ?? dev.smart?.percentage_used;
      const errs = dev.media_errors ?? dev.smart?.media_errors;
      document.getElementById('liteSsdVal').innerText =
        used !== undefined ? `${Math.max(0, 100 - used)}%` : dev.self_test_status || 'Detected';
      document.getElementById('liteSsdSub').innerText =
        errs !== undefined ? `${errs} media errors` : 'Media errors unavailable';
    } else {
      document.getElementById('liteSsdVal').innerText = 'Unavailable';
      document.getElementById('liteSsdSub').innerText = 'SMART unavailable';
    }

    const ramGb = (snapshot.memory?.total_bytes || 0) / 1024 ** 3;
    document.getElementById('liteRamVal').innerText = ramGb > 0 ? `${ramGb.toFixed(1)} GiB` : 'Unavailable';
    document.getElementById('liteRamSub').innerText = snapshot.system?.model || 'Observed';

    document.getElementById('liteCpuVal').innerText = snapshot.cpu?.model
      ? snapshot.cpu.model.split('@')[0].trim()
      : 'Unavailable';

    const tbody = document.getElementById('liteComparisonTbody');
    tbody.replaceChildren();
    const claims = snapshot.claims || extractedClaims;

    const compRows = [
      { name: 'Model', claim: claims.model || 'Not specified', detected: snapshot.system?.model || 'Unavailable' },
      {
        name: 'RAM',
        claim: claims.ram_gib ? claims.ram_gib + ' GiB' : 'Not specified',
        detected: ramGb > 0 ? `${ramGb.toFixed(1)} GiB` : 'Unavailable',
      },
      {
        name: 'Storage',
        claim: claims.storage_gb || claims.storage_capacity_gb ? (claims.storage_gb || claims.storage_capacity_gb) + ' GB' : 'Not specified',
        detected: dev && dev.capacity_bytes ? `${Math.round(dev.capacity_bytes / 1e9)} GB` : 'Unavailable',
      },
      { name: 'CPU', claim: claims.cpu_model || 'Not specified', detected: snapshot.cpu?.model || 'Unavailable' },
    ];

    compRows.forEach((r) => {
      const tr = document.createElement('tr');
      const tdName = document.createElement('td');
      const strongName = document.createElement('strong');
      strongName.textContent = r.name;
      tdName.appendChild(strongName);

      const tdClaim = document.createElement('td');
      const codeClaim = document.createElement('code');
      codeClaim.textContent = String(r.claim);
      tdClaim.appendChild(codeClaim);

      const tdDetected = document.createElement('td');
      const codeDet = document.createElement('code');
      codeDet.textContent = String(r.detected);
      tdDetected.appendChild(codeDet);

      const tdStatus = document.createElement('td');
      const pill = document.createElement('span');
      pill.className = r.claim !== 'Not specified' ? 'status-pill match' : 'status-pill unknown';
      pill.textContent = r.claim !== 'Not specified' ? 'CLAIMED' : 'RECORDED';
      tdStatus.appendChild(pill);

      tr.append(tdName, tdClaim, tdDetected, tdStatus);
      tbody.appendChild(tr);
    });

    const fList = document.getElementById('liteFindingsList');
    fList.replaceChildren();
    if (!report.findings || report.findings.length === 0) {
      const emptyDiv = document.createElement('div');
      emptyDiv.style.cssText = 'font-size:0.9rem; color:var(--text-muted, #4b5563);';
      emptyDiv.textContent = 'No hardware anomalies flagged in evaluated checks.';
      fList.appendChild(emptyDiv);
    } else {
      report.findings.forEach((f) => {
        const div = document.createElement('div');
        const color =
          f.severity === 'critical' || f.severity === 'high'
            ? '#ef4444'
            : f.severity === 'warning'
              ? '#f59e0b'
              : '#3b82f6';
        div.style.cssText = `border-left: 3px solid ${color}; padding: 0.5rem 0.75rem; background: var(--bg-subtle, #f9fafb); border-radius: 4px; font-size: 0.88rem;`;
        const titleEl = document.createElement('strong');
        titleEl.textContent = String(f.title || f.code || 'Finding');
        const detailsEl = document.createElement('div');
        detailsEl.style.cssText = 'font-size:0.8rem; color:var(--text-muted, #6b7280); margin-top:0.2rem;';
        detailsEl.textContent = String(f.details || f.summary || '');
        div.append(titleEl, detailsEl);
        fList.appendChild(div);
      });
    }
  }

  document.getElementById('liteSaveUsbBtn').addEventListener('click', async function () {
    if (!window.currentLiteSessionId) return;
    try {
      const res = await fetch('/api/export/portable', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ session_id: window.currentLiteSessionId }),
      });
      if (res.ok) {
        const data = await res.json();
        alert('Saved inspection report to portable reports directory:\nFile: ' + data.html_file);
      }
    } catch (e) {
      showLiteError('Could not export report: ' + e);
    }
  });

  const printBtn = document.getElementById('litePrintBtn');
  if (printBtn) {
    printBtn.addEventListener('click', () => window.print());
  }
})();
