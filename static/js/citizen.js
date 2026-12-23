/* Citizen Dashboard logic for FIXORA */
(function () {
  let state = { complaints: [], joined: [], notifications: [], feedback: [] };
  let submitMap = null;
  let selectedRating = 4;
  let lastSubmittedId = null;

  const esc = FixoraUI.escapeHtml;

  function switchTab(tab) {
    document.querySelectorAll(".nav-item[data-tab]").forEach((b) => {
      b.classList.toggle("active", b.dataset.tab === tab);
    });
    document.querySelectorAll(".section-panel").forEach((p) => {
      p.classList.toggle("active", p.id === `panel-${tab}`);
    });
    document.getElementById("sidebar").classList.remove("open");
    if (tab === "submit" && !submitMap) {
      initSubmitMap();
    } else if (tab === "submit" && submitMap) {
      setTimeout(() => submitMap.render(), 60);
    }
  }

  document.querySelectorAll(".nav-item[data-tab]").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });
  document.getElementById("btn-open-report").addEventListener("click", () => switchTab("submit"));
  document.getElementById("btn-top-report").addEventListener("click", () => switchTab("submit"));
  document.getElementById("btn-bell").addEventListener("click", () => switchTab("notifications"));
  document.getElementById("btn-mobile-menu").addEventListener("click", () => {
    document.getElementById("sidebar").classList.toggle("open");
  });
  document.getElementById("btn-logout").addEventListener("click", async () => {
    const r = await FixoraUI.api("/api/auth/logout", { method: "POST" });
    window.location.href = r.redirect || "/login";
  });

  function initSubmitMap() {
    const lat = Number(document.getElementById("c-lat").value) || 18.1124;
    const lon = Number(document.getElementById("c-lon").value) || 83.4018;
    submitMap = new FixoraMap("submit-map", {
      pickMode: true,
      zoom: 1.35,
      singlePin: { lat, lon },
      onPick: (newLat, newLon) => {
        document.getElementById("c-lat").value = newLat.toFixed(6);
        document.getElementById("c-lon").value = newLon.toFixed(6);
        FixoraUI.toast(`GPS pinned: ${newLat.toFixed(4)}, ${newLon.toFixed(4)}`, "info");
      },
    });
  }

  document.getElementById("c-nb").addEventListener("change", (e) => {
    const opt = e.target.selectedOptions[0];
    if (!opt) return;
    const lat = Number(opt.dataset.lat);
    const lon = Number(opt.dataset.lon);
    document.getElementById("c-lat").value = lat.toFixed(6);
    document.getElementById("c-lon").value = lon.toFixed(6);
    if (submitMap) submitMap.setData({ singlePin: { lat, lon } });
  });

  async function loadDashboard() {
    try {
      const data = await FixoraUI.api("/api/citizen/dashboard");
      state.complaints = data.complaints || [];
      state.joined = data.joined_incidents || [];
      state.notifications = data.notifications || [];
      state.feedback = data.feedback_history || [];

      document.getElementById("kpi-total").textContent = data.kpis.total_submitted;
      document.getElementById("kpi-prog").textContent = data.kpis.in_progress;
      document.getElementById("kpi-pend").textContent = data.kpis.pending;
      document.getElementById("kpi-res").textContent = data.kpis.resolved;
      document.getElementById("badge-joined").textContent = data.kpis.joined_incidents;

      const unread = data.kpis.unread_notifications || 0;
      document.getElementById("topbar-unread").textContent = unread;
      const nb = document.getElementById("badge-notifs");
      nb.textContent = unread;
      nb.style.display = unread > 0 ? "inline-block" : "none";

      renderReports();
      renderJoined();
      renderNotifications();
      renderFeedbackHistory();
      renderCategoryBars();
    } catch (err) {
      FixoraUI.toast(err.message, "error");
    }
  }

  function renderReports() {
    const q = document.getElementById("citizen-search").value.trim().toLowerCase();
    const st = document.getElementById("citizen-status-filter").value;
    const filtered = state.complaints.filter((c) => {
      if (st && c.status !== st) return false;
      if (q && !(c.title.toLowerCase().includes(q) || c.complaint_code.toLowerCase().includes(q) || c.neighborhood.toLowerCase().includes(q) || c.description.toLowerCase().includes(q))) {
        return false;
      }
      return true;
    });

    const grid = document.getElementById("my-reports-grid");
    if (!filtered.length) {
      grid.innerHTML = `<div class="empty-state" style="grid-column:1/-1;">No matching complaints found. Click <strong>Report an Issue</strong> to submit one!</div>`;
      return;
    }
    grid.innerHTML = filtered.slice(0, 36).map((c) => {
      const [pct, color] = FixoraUI.progressForStatus(c.status);
      const canFb = c.status === "Resolved";
      return `
        <article class="report-card">
          <div class="report-card-top">
            <div>
              <div style="font-size:11px;color:#64748b;font-weight:600;">${esc(c.complaint_code)} • ${esc(c.category)} ${FixoraUI.langBadge(c.language)}</div>
              <h4>${esc(c.title)}</h4>
            </div>
            ${FixoraUI.statusBadge(c.status)}
          </div>
          <p class="desc">${esc(c.description)}</p>
          <div style="font-size:11.5px;color:#64748b;">📍 ${esc(c.neighborhood)} • 👥 ${c.support_count} support${c.support_count === 1 ? "" : "s"}</div>
          <div>
            <div style="display:flex;justify-content:space-between;font-size:11px;color:#475569;margin-bottom:3px;">
              <span>Progress</span><strong>${pct}%</strong>
            </div>
            <div class="progress-track"><div class="progress-fill" style="width:${pct}%;background:${color};"></div></div>
          </div>
          <div style="display:flex;justify-content:space-between;align-items:center;margin-top:auto;padding-top:4px;gap:6px;flex-wrap:wrap;">
            <span style="font-size:11px;color:#64748b;">${FixoraUI.fmtDate(c.created_at)}</span>
            <div style="display:flex;gap:6px;">
              ${canFb ? `<button type="button" class="btn btn-outline btn-sm" data-fb-id="${c.id}" data-fb-code="${esc(c.complaint_code)}">${c.my_rating ? "Edit Feedback" : "Rate / Reopen"}</button>` : ""}
              <a class="btn btn-primary btn-sm" href="/complaints/${c.id}">View Details</a>
            </div>
          </div>
        </article>
      `;
    }).join("");

    grid.querySelectorAll("[data-fb-id]").forEach((btn) => {
      btn.addEventListener("click", () => openFeedbackModal(btn.dataset.fbId, btn.dataset.fbCode));
    });
  }

  function renderCategoryBars() {
    const counts = {};
    state.complaints.forEach((c) => { counts[c.category] = (counts[c.category] || 0) + 1; });
    const items = Object.entries(counts)
      .sort((a, b) => b[1] - a[1])
      .slice(0, 6)
      .map(([label, count]) => ({ label, count, color: "#1258b8" }));
    FixoraCharts.horizontalBars("citizen-stats-bars", items);
  }

  function renderJoined() {
    const grid = document.getElementById("joined-grid");
    if (!state.joined.length) {
      grid.innerHTML = `<div class="empty-state" style="grid-column:1/-1;">You haven't joined any existing incidents yet. When you submit a report similar to an existing issue, click <strong>Join Existing Incident</strong>!</div>`;
      return;
    }
    grid.innerHTML = state.joined.map((c) => `
      <article class="report-card">
        <div class="report-card-top">
          <div>
            <div style="font-size:11px;color:#64748b;">${esc(c.complaint_code)} ${c.group_code ? "• " + esc(c.group_code) : ""}</div>
            <h4>${esc(c.title)}</h4>
          </div>
          ${FixoraUI.statusBadge(c.status)}
        </div>
        <div style="font-size:12px;color:#475569;">📍 ${esc(c.neighborhood)} • ${esc(c.category)} • 👥 ${c.support_count} supports</div>
        <div style="display:flex;justify-content:space-between;align-items:center;">
          <span style="font-size:11px;color:#64748b;">Joined ${FixoraUI.fmtDate(c.joined_at)}</span>
          <a class="btn btn-outline btn-sm" href="/complaints/${c.id}">View Details</a>
        </div>
      </article>
    `).join("");
  }

  function renderNotifications() {
    const box = document.getElementById("notifications-list");
    if (!state.notifications.length) {
      box.innerHTML = `<div class="empty-state">No notifications yet.</div>`;
      return;
    }
    box.innerHTML = state.notifications.map((n) => `
      <div style="padding:12px;border-bottom:1px solid #f1f5f9;background:${n.is_read ? "#fff" : "#f0f7ff"};border-radius:8px;margin-bottom:4px;display:flex;justify-content:space-between;gap:12px;align-items:flex-start;">
        <div>
          <div style="display:flex;gap:6px;align-items:center;">
            ${!n.is_read ? '<span style="width:7px;height:7px;border-radius:50%;background:#1258b8;display:inline-block;"></span>' : ""}
            <strong>${esc(n.title)}</strong>
          </div>
          <div style="font-size:12.5px;color:#475569;margin-top:2px;">${esc(n.message)}</div>
          <div style="font-size:11px;color:#94a3b8;margin-top:2px;">${FixoraUI.fmtDateTime(n.created_at)}</div>
        </div>
        <div style="display:flex;gap:6px;flex-shrink:0;">
          ${n.complaint_id ? `<a class="btn btn-outline btn-sm" href="/complaints/${n.complaint_id}">Open</a>` : ""}
          ${!n.is_read ? `<button type="button" class="btn btn-outline btn-sm" data-read-id="${n.id}">Mark Read</button>` : ""}
        </div>
      </div>
    `).join("");

    box.querySelectorAll("[data-read-id]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        await FixoraUI.api("/api/notifications/read", { method: "POST", body: { notification_id: Number(btn.dataset.readId) } });
        loadDashboard();
      });
    });
  }

  function renderFeedbackHistory() {
    const box = document.getElementById("citizen-feedback-history");
    if (!state.feedback.length) {
      box.innerHTML = `<div class="empty-state">No feedback submitted yet. Once a complaint is Resolved, you can confirm resolution and rate satisfaction.</div>`;
      return;
    }
    box.innerHTML = state.feedback.map((f) => `
      <div style="padding:10px;border:1px solid #e2e8f0;border-radius:8px;margin-bottom:8px;">
        <div style="display:flex;justify-content:space-between;font-size:12.5px;">
          <strong>${esc(f.complaint_code)} — ${"★".repeat(f.rating)}${"☆".repeat(5 - f.rating)}</strong>
          ${f.resolution_confirmed ? '<span class="badge badge-resolved">Confirmed</span>' : '<span class="badge badge-reopened">Persists</span>'}
        </div>
        <div style="font-size:12px;color:#475569;margin-top:3px;">${esc(f.comments || "No comment")}</div>
      </div>
    `).join("");
  }

  document.getElementById("btn-mark-all-read").addEventListener("click", async () => {
    await FixoraUI.api("/api/notifications/read", { method: "POST", body: {} });
    FixoraUI.toast("All notifications marked as read.", "success");
    loadDashboard();
  });

  document.getElementById("citizen-search").addEventListener("input", renderReports);
  document.getElementById("citizen-status-filter").addEventListener("change", renderReports);

  // Sample demo filler for quick hackathon walkthrough!
  document.getElementById("btn-fill-demo-pothole").addEventListener("click", () => {
    switchTab("submit");
    document.getElementById("c-category").value = "Roads & Potholes";
    document.getElementById("c-nb").value = "RTC Complex";
    document.getElementById("c-lat").value = "18.112550";
    document.getElementById("c-lon").value = "83.401750";
    document.getElementById("c-title").value = "RTC bus stand pakkana road lo pedda gunta";
    document.getElementById("c-desc").value = "RTC Complex bus stand gate daggara road meeda pedda gunta undi, night time accidents avutunnayi. Urgent ga repair cheyandi.";
    document.getElementById("c-loc").value = "Beside RTC Out Gate";
    if (submitMap) submitMap.setData({ singlePin: { lat: 18.11255, lon: 83.40175 } });
    checkDuplicates();
  });

  function renderDupCandidates(candidates, lang, sourceId = null) {
    const pill = document.getElementById("detected-lang-pill");
    const map = { en: "Detected: EN", te: "Detected: తెలుగు", mixed: "Detected: TE-EN" };
    pill.textContent = map[lang] || "Ready";

    const box = document.getElementById("live-dup-list");
    if (!candidates || !candidates.length) {
      box.innerHTML = `<div style="background:#d1fae5;color:#065f46;padding:10px 12px;border-radius:8px;font-size:12.5px;">✅ No close duplicate incident found nearby. This looks like a new unique complaint!</div>`;
      return;
    }
    box.innerHTML = `<div style="font-size:12px;color:#92400e;margin-bottom:8px;"><strong>${candidates.length} similar nearby incident(s) detected!</strong> Join an existing incident to boost priority:</div>` +
      candidates.map((c) => `
        <div class="dup-card">
          <div style="display:flex;justify-content:space-between;gap:8px;align-items:flex-start;">
            <div>
              <strong>${esc(c.complaint_code)}</strong> ${FixoraUI.langBadge(c.language)} ${FixoraUI.statusBadge(c.status)}
              <div style="font-weight:600;margin-top:2px;">${esc(c.title)}</div>
              <div style="font-size:11.5px;color:#78350f;margin-top:2px;">${esc(c.explanation)}</div>
            </div>
            <div class="score-pill">${Math.round(c.combined_score * 100)}%<div style="font-size:10px;font-weight:500;">match</div></div>
          </div>
          <div style="display:flex;gap:8px;margin-top:8px;flex-wrap:wrap;">
            <button type="button" class="btn btn-teal btn-sm" data-join-id="${c.complaint_id}">🤝 Join Existing Incident (👥 ${c.support_count})</button>
            <a class="btn btn-outline btn-sm" href="/complaints/${c.complaint_id}" target="_blank">Inspect</a>
          </div>
        </div>
      `).join("");

    box.querySelectorAll("[data-join-id]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        try {
          const res = await FixoraUI.api(`/api/complaints/${btn.dataset.joinId}/join`, {
            method: "POST",
            body: { source_complaint_id: sourceId, note: "Joined from AI duplicate recommendation." },
          });
          FixoraUI.toast(`Joined incident! Support count is now ${res.support_count} (Priority: ${res.priority_level}).`, "success");
          loadDashboard();
          switchTab("joined");
        } catch (e) { FixoraUI.toast(e.message, "error"); }
      });
    });
  }

  async function checkDuplicates() {
    const title = document.getElementById("c-title").value.trim();
    const desc = document.getElementById("c-desc").value.trim();
    if ((title + desc).length < 6) {
      FixoraUI.toast("Please enter a title or description first.", "warn");
      return;
    }
    try {
      const res = await FixoraUI.api("/api/ai/check-duplicates", {
        method: "POST",
        body: {
          title,
          description: desc,
          category: document.getElementById("c-category").value,
          latitude: Number(document.getElementById("c-lat").value),
          longitude: Number(document.getElementById("c-lon").value),
        },
      });
      renderDupCandidates(res.candidates, res.detected_language, lastSubmittedId);
    } catch (err) {
      FixoraUI.toast(err.message, "error");
    }
  }

  document.getElementById("btn-check-dup").addEventListener("click", checkDuplicates);

  document.getElementById("submit-complaint-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = document.getElementById("btn-submit-issue");
    btn.disabled = true;
    try {
      const fd = new FormData(e.target);
      fd.append("idempotency_key", `${Date.now()}-${Math.random().toString(36).slice(2, 10)}`);
      const res = await FixoraUI.api("/api/complaints", { method: "POST", body: fd });
      lastSubmittedId = res.complaint.id;
      FixoraUI.toast(`Submitted ${res.complaint.complaint_code}! Priority: ${res.complaint.priority_level}`, "success");
      renderDupCandidates(res.duplicate_candidates || [], res.complaint.language, res.complaint.id);
      e.target.reset();
      loadDashboard();
      if (!res.duplicate_candidates || !res.duplicate_candidates.length) {
        switchTab("reports");
      }
    } catch (err) {
      FixoraUI.toast(err.message, "error");
    } finally {
      btn.disabled = false;
    }
  });

  // Feedback Modal
  function openFeedbackModal(cid, code) {
    document.getElementById("fb-cid").value = cid;
    document.getElementById("fb-code").textContent = code;
    document.getElementById("fb-comments").value = "";
    document.getElementById("fb-confirmed").value = "1";
    document.getElementById("fb-reopen").checked = false;
    document.getElementById("feedback-modal").classList.add("show");
  }
  document.getElementById("fb-cancel").addEventListener("click", () => {
    document.getElementById("feedback-modal").classList.remove("show");
  });
  document.querySelectorAll("#fb-stars .star-btn").forEach((b) => {
    b.addEventListener("click", () => {
      selectedRating = Number(b.dataset.star);
      document.querySelectorAll("#fb-stars .star-btn").forEach((x) => {
        x.classList.toggle("active", Number(x.dataset.star) === selectedRating);
      });
    });
  });
  document.getElementById("fb-submit").addEventListener("click", async () => {
    const cid = document.getElementById("fb-cid").value;
    try {
      const res = await FixoraUI.api(`/api/complaints/${cid}/feedback`, {
        method: "POST",
        body: {
          resolution_confirmed: document.getElementById("fb-confirmed").value === "1",
          rating: selectedRating,
          comments: document.getElementById("fb-comments").value.trim(),
          reopen: document.getElementById("fb-reopen").checked,
        },
      });
      document.getElementById("feedback-modal").classList.remove("show");
      FixoraUI.toast(res.reopened ? "Feedback recorded & complaint reopened." : "Thank you for your resolution feedback!", "success");
      loadDashboard();
    } catch (e) { FixoraUI.toast(e.message, "error"); }
  });

  loadDashboard();
})();
