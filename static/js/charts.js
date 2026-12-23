/* Pure Zero-Dependency SVG Charts for FIXORA (works 100% offline!) */
window.FixoraCharts = {
  horizontalBars(containerId, items, options = {}) {
    const el = document.getElementById(containerId);
    if (!el) return;
    if (!items || items.length === 0) {
      el.innerHTML = `<div class="empty-state">No data available yet.</div>`;
      return;
    }
    const maxVal = Math.max(1, ...items.map((x) => x.count));
    const defaultColor = options.color || "#1258b8";
    const esc = window.FixoraUI.escapeHtml;
    el.innerHTML = items.map((item) => {
      const pct = Math.round((item.count / maxVal) * 100);
      const color = item.color || defaultColor;
      return `
        <div style="margin-bottom:10px;">
          <div style="display:flex;justify-content:space-between;font-size:12.5px;margin-bottom:3px;gap:8px;">
            <span style="color:#334155;font-weight:500;">${esc(item.label)}</span>
            <strong style="color:#0f172a;">${item.count}</strong>
          </div>
          <div style="height:9px;background:#e2e8f0;border-radius:999px;overflow:hidden;">
            <div style="width:${pct}%;height:100%;background:${color};border-radius:999px;transition:width 0.35s;"></div>
          </div>
        </div>
      `;
    }).join("");
  },

  lineTrend(containerId, points) {
    const el = document.getElementById(containerId);
    if (!el) return;
    if (!points || points.length < 2) {
      el.innerHTML = `<div class="empty-state">Not enough trend points yet.</div>`;
      return;
    }
    const w = 640, h = 210, padL = 34, padR = 16, padT = 18, padB = 34;
    const maxY = Math.max(4, ...points.map((p) => p.count));
    const innerW = w - padL - padR;
    const innerH = h - padT - padB;
    const xStep = innerW / Math.max(1, points.length - 1);

    const coords = points.map((p, i) => ({
      x: padL + i * xStep,
      y: padT + innerH - (p.count / maxY) * innerH,
      label: p.date.slice(5),
      count: p.count,
    }));
    const linePath = coords.map((c, i) => `${i === 0 ? "M" : "L"}${c.x.toFixed(1)},${c.y.toFixed(1)}`).join(" ");
    const areaPath = `${linePath} L${coords[coords.length - 1].x.toFixed(1)},${padT + innerH} L${coords[0].x.toFixed(1)},${padT + innerH} Z`;

    const gridLines = [0, 0.5, 1].map((f) => {
      const y = padT + innerH - f * innerH;
      return `<line x1="${padL}" y1="${y}" x2="${w - padR}" y2="${y}" stroke="#e2e8f0" stroke-dasharray="3,3"/>
              <text x="${padL - 6}" y="${y + 4}" text-anchor="end" font-size="10" fill="#64748b">${Math.round(f * maxY)}</text>`;
    }).join("");

    const labelEvery = Math.max(1, Math.ceil(coords.length / 8));
    const xLabels = coords.filter((_, i) => i % labelEvery === 0 || i === coords.length - 1)
      .map((c) => `<text x="${c.x}" y="${h - 10}" text-anchor="middle" font-size="10" fill="#64748b">${c.label}</text>`).join("");

    const dots = coords.map((c) =>
      `<circle cx="${c.x}" cy="${c.y}" r="3" fill="#1258b8"><title>${c.label}: ${c.count} complaints</title></circle>`
    ).join("");

    el.innerHTML = `
      <svg viewBox="0 0 ${w} ${h}" style="width:100%;height:auto;display:block;">
        <defs>
          <linearGradient id="fixTrendGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="#1258b8" stop-opacity="0.28"/>
            <stop offset="100%" stop-color="#1258b8" stop-opacity="0.02"/>
          </linearGradient>
        </defs>
        ${gridLines}
        <path d="${areaPath}" fill="url(#fixTrendGrad)"/>
        <path d="${linePath}" fill="none" stroke="#1258b8" stroke-width="2.5"/>
        ${dots}
        ${xLabels}
      </svg>
    `;
  },

  dualHistogram(containerId, labels, sameArr, diffArr) {
    const el = document.getElementById(containerId);
    if (!el || !labels || !labels.length) return;
    // Normalize each series to % so both distributions remain visually clear!
    const sameTot = Math.max(1, sameArr.reduce((a, b) => a + b, 0));
    const diffTot = Math.max(1, diffArr.reduce((a, b) => a + b, 0));
    const samePct = sameArr.map((v) => (v / sameTot) * 100);
    const diffPct = diffArr.map((v) => (v / diffTot) * 100);
    const maxPct = Math.max(5, ...samePct, ...diffPct);

    const w = 640, h = 215, padL = 38, padR = 16, padT = 22, padB = 38;
    const innerW = w - padL - padR;
    const innerH = h - padT - padB;
    const groupW = innerW / labels.length;
    const barW = (groupW - 10) / 2;

    const bars = labels.map((lbl, i) => {
      const gx = padL + i * groupW + 5;
      const sh = (samePct[i] / maxPct) * innerH;
      const dh = (diffPct[i] / maxPct) * innerH;
      return `
        <rect x="${gx}" y="${padT + innerH - dh}" width="${barW}" height="${dh}" rx="2" fill="#94a3b8" opacity="0.8">
          <title>Different incidents (${lbl}): ${diffArr[i]} pairs (${diffPct[i].toFixed(1)}%)</title>
        </rect>
        <rect x="${gx + barW + 2}" y="${padT + innerH - sh}" width="${barW}" height="${sh}" rx="2" fill="#059669">
          <title>Same incident (${lbl}): ${sameArr[i]} pairs (${samePct[i].toFixed(1)}%)</title>
        </rect>
        <text x="${gx + barW}" y="${h - 14}" text-anchor="middle" font-size="9.5" fill="#475569">${lbl}</text>
      `;
    }).join("");

    el.innerHTML = `
      <div style="display:flex;gap:16px;font-size:12px;margin-bottom:6px;">
        <span><span style="display:inline-block;width:10px;height:10px;background:#059669;border-radius:2px;margin-right:4px;"></span>Same Incident Pairs (% of class)</span>
        <span><span style="display:inline-block;width:10px;height:10px;background:#94a3b8;border-radius:2px;margin-right:4px;"></span>Different Incident Pairs (% of class)</span>
      </div>
      <svg viewBox="0 0 ${w} ${h}" style="width:100%;height:auto;display:block;">
        <line x1="${padL}" y1="${padT + innerH}" x2="${w - padR}" y2="${padT + innerH}" stroke="#cbd5e1"/>
        <text x="${padL - 5}" y="${padT + 8}" text-anchor="end" font-size="10" fill="#64748b">${Math.round(maxPct)}%</text>
        <text x="${padL - 5}" y="${padT + innerH}" text-anchor="end" font-size="10" fill="#64748b">0%</text>
        ${bars}
      </svg>
    `;
  },

  donutBreakdown(containerId, items) {
    const el = document.getElementById(containerId);
    if (!el || !items || !items.length) return;
    const total = Math.max(1, items.reduce((s, x) => s + x.count, 0));
    const palette = { en: "#1258b8", te: "#059669", mixed: "#7c3aed" };
    const names = { en: "English", te: "Telugu (తెలుగు)", mixed: "Telugu-English Mixed" };
    const r = 46, c = 2 * Math.PI * r;
    let offset = 0;
    const segs = items.map((x) => {
      const frac = x.count / total;
      const len = frac * c;
      const s = `<circle cx="64" cy="64" r="${r}" fill="none" stroke="${palette[x.label] || "#64748b"}" stroke-width="18"
                  stroke-dasharray="${len.toFixed(2)} ${(c - len).toFixed(2)}" stroke-dashoffset="${(-offset).toFixed(2)}"/>`;
      offset += len;
      return s;
    }).join("");
    const legend = items.map((x) => `
      <div style="display:flex;justify-content:space-between;align-items:center;font-size:12.5px;margin-bottom:6px;gap:12px;">
        <span><span class="legend-dot" style="background:${palette[x.label] || "#64748b"}"></span>${names[x.label] || x.label}</span>
        <strong>${x.count} (${Math.round((x.count / total) * 100)}%)</strong>
      </div>`).join("");
    el.innerHTML = `
      <div style="display:flex;align-items:center;gap:20px;flex-wrap:wrap;">
        <svg width="128" height="128" viewBox="0 0 128 128" style="transform:rotate(-90deg);flex-shrink:0;">
          ${segs}
        </svg>
        <div style="flex:1;min-width:160px;">${legend}</div>
      </div>
    `;
  },
};
