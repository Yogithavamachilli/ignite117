/* Admin Control Room logic for FIXORA */
(function () {
  const esc = FixoraUI.escapeHtml;
  let adminMap = null;
  let currentDupFilter = "Pending";
  let loadedTabs = new Set();

  function switchTab(tab) {
    document.querySelectorAll(".nav-item[data-tab]").forEach((b) => {
      b.classList.toggle("active", b.dataset.tab === tab);
    });
    document.querySelectorAll(".section-panel").forEach((p) => {
      p.classList.toggle("active", p.id === `panel-${tab}`);
    });
    document.getElementById("sidebar").classList.remove("open");

    if (tab === "complaints" && !loadedTabs.has("complaints")) { loadComplaints(); loadedTabs.add("complaints"); }
    if (tab === "duplicates" && !loadedTabs.has("duplicates")) { loadDuplicates(); loadedTabs.add("duplicates"); }
    if (tab === "threshold" && !loadedTabs.has("threshold")) { loadThreshold(); loadedTabs.add("threshold"); }
    if (tab === "gis") {
      if (!loadedTabs.has("gis")) { loadGisAndDbscan(); loadedTabs.add("gis"); }
      else if (adminMap) { setTimeout(() => adminMap.render(), 60); }
    }
    if (tab === "evaluation" && !loadedTabs.has("evaluation")) { loadEvaluation(); loadedTabs.add("evaluation"); }
    if (tab === "groups" && !loadedTabs.has("groups")) { loadIncidentGroups(); loadedTabs.add("groups"); }
    if (tab === "feedback" && !loadedTabs.has("feedback")) { loadFeedbackAndUsers(); loadedTabs.add("feedback"); }
  }

  document.querySelectorAll(".nav-item[data-tab]").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });
  document.getElementById("btn-go-all-comp").addEventListener("click", () => switchTab("complaints"));
  document.getElementById("btn-logout").addEventListener("click", async () => {
    const r = await FixoraUI.api("/api/auth/logout", { method: "POST" });
    window.location.href = r.redirect || "/login";
  });
  document.getElementById("btn-refresh-all").addEventListener("click", () => {
    loadedTabs.clear();
    loadOverview();
    const active = document.querySelector(".nav-item.active[data-tab]");
    if (active && active.dataset.tab !== "overview") switchTab(active.dataset.tab);
    FixoraUI.toast("Dashboard refreshed from database.", "success");
  });
  document.getElementById("global-search").addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      document.getElementById("f-search").value = e.target.value;
      switchTab("complaints");
      loadComplaints();
    }
  });

  // 1. OVERVIEW & ANALYTICS
  async function loadOverview() {
    try {
      const data = await FixoraUI.api("/api/admin/stats");
      const t = data.totals;
      document.getElementById("ak-total").textContent = t.complaints;
      document.getElementById("ak-groups").textContent = t.incident_groups;
      document.getElementById("ak-pend-dup").textContent = t.pending_duplicates;
      document.getElementById("ak-ver-dup").textContent = t.verified_duplicates;
      document.getElementById("ak-supp").textContent = t.supported_incidents;
      document.getElementById("ak-supp-sub").textContent = `${t.total_support_joins} citizen joins`;
      document.getElementById("ak-recur").textContent = t.recurring_issues;
      document.getElementById("ak-cit").textContent = t.citizens;
      document.getElementById("ak-rating").textContent = t.avg_rating ? `${t.avg_rating} ★` : "—";
      document.getElementById("ak-fb-sub").textContent = `${t.feedback_count} responses (${t.confirmed_resolutions} confirmed)`;

      document.getElementById("nav-total-comp").textContent = t.complaints;
      const npd = document.getElementById("nav-pending-dup");
      npd.textContent = t.pending_duplicates;
      npd.style.display = t.pending_duplicates > 0 ? "inline-block" : "none";

      FixoraCharts.horizontalBars("chart-category", data.by_category);
      FixoraCharts.horizontalBars("chart-status", data.by_status, { color: "#0f766e" });
      FixoraCharts.horizontalBars("chart-nb", data.by_neighborhood.slice(0, 10), { color: "#4f46e5" });
      FixoraCharts.lineTrend("chart-trend", data.trends);
      FixoraCharts.donutBreakdown("chart-lang", data.by_language);

      document.querySelector("#recent-table tbody").innerHTML = data.recent_complaints.map((c) => `
        <tr>
          <td><a href="/complaints/${c.id}"><strong>${esc(c.complaint_code)}</strong></a></td>
          <td>${esc(c.title)}<div style="font-size:11px;color:#64748b;">${esc(c.neighborhood)}</div></td>
          <td>${esc(c.category)}</td>
          <td>${FixoraUI.langBadge(c.language)}</td>
          <td>${FixoraUI.statusBadge(c.status)}</td>
          <td>${FixoraUI.prioBadge(c.priority_level)}</td>
        </tr>
      `).join("");
    } catch (err) {
      FixoraUI.toast(err.message, "error");
    }
  }

  // 2. ALL COMPLAINTS TABLE
  async function loadComplaints() {
    const params = new URLSearchParams();
    const s = document.getElementById("f-search").value.trim();
    const cat = document.getElementById("f-cat").value;
    const st = document.getElementById("f-status").value;
    const nb = document.getElementById("f-nb").value;
    const lg = document.getElementById("f-lang").value;
    const pr = document.getElementById("f-prio").value;
    if (s) params.set("search", s);
    if (cat) params.set("category", cat);
    if (st) params.set("status", st);
    if (nb) params.set("neighborhood", nb);
    if (lg) params.set("language", lg);
    if (pr) params.set("priority", pr);
    params.set("limit", "100");

    try {
      const data = await FixoraUI.api(`/api/admin/complaints?${params.toString()}`);
      document.getElementById("comp-showing-count").textContent = data.complaints.length;
      document.getElementById("comp-total-count").textContent = data.total;
      const tbody = document.querySelector("#all-complaints-table tbody");
      if (!data.complaints.length) {
        tbody.innerHTML = `<tr><td colspan="9" style="text-align:center;padding:24px;color:#64748b;">No complaints match the current filters.</td></tr>`;
        return;
      }
      tbody.innerHTML = data.complaints.map((c) => `
        <tr>
          <td><a href="/complaints/${c.id}"><strong>${esc(c.complaint_code)}</strong></a>${c.photo_count ? ' <span title="Has photo">📷</span>' : ""}</td>
          <td style="max-width:260px;"><strong>${esc(c.title)}</strong><div style="font-size:11px;color:#64748b;">📍 ${esc(c.neighborhood)} ${c.group_code ? "• " + esc(c.group_code) : ""} ${c.is_recurring ? "• 🔁 Recurring" : ""}</div></td>
          <td>${esc(c.category)}</td>
          <td>${FixoraUI.langBadge(c.language)}</td>
          <td style="font-size:12px;">${esc(c.reporter_code)}</td>
          <td>${FixoraUI.statusBadge(c.status)}</td>
          <td>${FixoraUI.prioBadge(c.priority_level)} <small style="color:#64748b;">${c.priority_score}</small></td>
          <td>👥 ${c.support_count}</td>
          <td style="white-space:nowrap;">
            <button type="button" class="btn btn-outline btn-sm" data-edit-id="${c.id}" data-edit-code="${esc(c.complaint_code)}" data-edit-st="${esc(c.status)}" data-edit-team="${esc(c.assigned_to || "")}">Update</button>
            <a class="btn btn-outline btn-sm" href="/complaints/${c.id}">View</a>
          </td>
        </tr>
      `).join("");
      tbody.querySelectorAll("[data-edit-id]").forEach((btn) => {
        btn.addEventListener("click", () => {
          document.getElementById("sm-cid").value = btn.dataset.editId;
          document.getElementById("sm-code").textContent = btn.dataset.editCode;
          document.getElementById("sm-status").value = btn.dataset.editSt;
          document.getElementById("sm-team").value = btn.dataset.editTeam;
          document.getElementById("sm-note").value = "";
          document.getElementById("status-modal").classList.add("show");
        });
      });
    } catch (err) { FixoraUI.toast(err.message, "error"); }
  }
  document.getElementById("btn-apply-filters").addEventListener("click", loadComplaints);
  document.getElementById("btn-reset-filters").addEventListener("click", () => {
    ["f-search", "f-cat", "f-status", "f-nb", "f-lang", "f-prio"].forEach((id) => { document.getElementById(id).value = ""; });
    loadComplaints();
  });
  document.getElementById("sm-cancel").addEventListener("click", () => document.getElementById("status-modal").classList.remove("show"));
  document.getElementById("sm-save").addEventListener("click", async () => {
    const cid = document.getElementById("sm-cid").value;
    try {
      const r = await FixoraUI.api(`/api/admin/complaints/${cid}/status`, {
        method: "POST",
        body: {
          status: document.getElementById("sm-status").value,
          assigned_to: document.getElementById("sm-team").value.trim(),
          note: document.getElementById("sm-note").value.trim(),
          resolution_notes: document.getElementById("sm-status").value === "Resolved" ? document.getElementById("sm-note").value.trim() : "",
        },
      });
      document.getElementById("status-modal").classList.remove("show");
      FixoraUI.toast(`Updated & notified ${r.notified_users} citizen(s).`, "success");
      loadComplaints();
      loadOverview();
    } catch (e) { FixoraUI.toast(e.message, "error"); }
  });

  // 3. DUPLICATE REVIEW QUEUE
  async function loadDuplicates() {
    const box = document.getElementById("dup-queue-container");
    box.innerHTML = `<div class="card">Loading duplicate suggestions...</div>`;
    try {
      const data = await FixoraUI.api(`/api/admin/duplicates?status=${encodeURIComponent(currentDupFilter)}`);
      if (!data.suggestions.length) {
        box.innerHTML = `<div class="empty-state">No ${esc(currentDupFilter.toLowerCase())} duplicate suggestions right now.</div>`;
        return;
      }
      box.innerHTML = data.suggestions.map((d) => `
        <div class="dup-review-card">
          <div>
            <div style="font-size:11px;color:#64748b;">SOURCE • <a href="/complaints/${d.source_complaint_id}"><strong>${esc(d.source_code)}</strong></a> ${FixoraUI.langBadge(d.source_language)} ${FixoraUI.statusBadge(d.source_status)}</div>
            <div style="font-weight:700;margin:3px 0;">${esc(d.source_title)}</div>
            <div style="font-size:12px;color:#475569;">📍 ${esc(d.source_neighborhood)} • ${esc(d.source_category)}</div>
          </div>
          <div style="text-align:center;">
            <div class="score-pill">${Math.round(d.combined_score * 100)}% Match</div>
            <div style="font-size:11px;color:#475569;margin-top:4px;">Sem: ${Math.round(d.semantic_score * 100)}% • ${Math.round(d.geo_distance_meters)}m</div>
            <div style="margin-top:5px;">${FixoraUI.statusBadge(d.status === "Pending" ? "Under Review" : (d.status === "Approved" ? "Resolved" : "Rejected"))}</div>
            ${d.status === "Pending" ? `
              <div style="display:flex;gap:6px;justify-content:center;margin-top:8px;">
                <button type="button" class="btn btn-success btn-sm" data-dup-act="approve" data-dup-id="${d.id}">Approve</button>
                <button type="button" class="btn btn-danger-outline btn-sm" data-dup-act="reject" data-dup-id="${d.id}">Reject</button>
              </div>
            ` : `<div style="font-size:11px;color:#64748b;margin-top:4px;">${esc(d.status)}${d.reviewer_name ? " by " + esc(d.reviewer_name.split(" (")[0]) : ""}</div>`}
          </div>
          <div>
            <div style="font-size:11px;color:#64748b;">TARGET • <a href="/complaints/${d.target_complaint_id}"><strong>${esc(d.target_code)}</strong></a> ${FixoraUI.langBadge(d.target_language)} ${FixoraUI.statusBadge(d.target_status)}</div>
            <div style="font-weight:700;margin:3px 0;">${esc(d.target_title)}</div>
            <div style="font-size:12px;color:#475569;">📍 ${esc(d.target_neighborhood)} ${d.group_code ? "• " + esc(d.group_code) : ""}</div>
          </div>
        </div>
      `).join("");

      box.querySelectorAll("[data-dup-act]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          try {
            await FixoraUI.api(`/api/admin/duplicates/${btn.dataset.dupId}/review`, {
              method: "POST",
              body: { decision: btn.dataset.dupAct },
            });
            FixoraUI.toast(`Suggestion ${btn.dataset.dupAct}d!`, "success");
            loadDuplicates();
            loadOverview();
          } catch (e) { FixoraUI.toast(e.message, "error"); }
        });
      });
    } catch (err) { FixoraUI.toast(err.message, "error"); }
  }
  document.querySelectorAll(".dup-filter-btn").forEach((b) => {
    b.addEventListener("click", () => {
      document.querySelectorAll(".dup-filter-btn").forEach((x) => {
        x.classList.toggle("btn-primary", x === b);
        x.classList.toggle("btn-outline", x !== b);
      });
      currentDupFilter = b.dataset.st;
      loadDuplicates();
    });
  });

  // 4. THRESHOLD EXPLORER
  let threshTimer = null;
  async function loadThreshold() {
    const t = document.getElementById("rng-thresh").value;
    const r = document.getElementById("rng-radius").value;
    const cat = document.getElementById("th-cat").value;
    document.getElementById("lbl-thresh").textContent = Number(t).toFixed(2);
    document.getElementById("lbl-radius").textContent = `${r}m`;
    try {
      const params = new URLSearchParams({ threshold: t, geo_radius_meters: r });
      if (cat) params.set("category", cat);
      const data = await FixoraUI.api(`/api/admin/threshold-explorer?${params.toString()}`);
      document.getElementById("th-clusters").textContent = data.cluster_count;
      document.getElementById("th-multi").textContent = data.multi_member_clusters;
      document.getElementById("th-clustered").textContent = data.clustered_complaints;
      document.getElementById("th-single").textContent = data.singleton_count;
      document.getElementById("th-largest").textContent = data.largest_cluster_size;
      if (data.model_meta) {
        document.getElementById("th-model-meta").textContent =
          `Word TF-IDF: ${data.model_meta.word_features} • Char n-gram: ${data.model_meta.char_features} • LSA dims: ${data.model_meta.lsa_components}`;
      }
      const list = document.getElementById("th-cluster-list");
      if (!data.clusters.length) {
        list.innerHTML = `<div class="empty-state">No multi-member clusters formed at this strict threshold (${t}). Try lowering the slider!</div>`;
        return;
      }
      list.innerHTML = data.clusters.map((cl) => `
        <div style="border:1px solid #e2e8f0;border-radius:10px;padding:12px 14px;margin-bottom:10px;">
          <div style="display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap;align-items:center;">
            <div>
              <strong>${esc(cl.cluster_label)}</strong>
              <span class="badge badge-submitted" style="margin-left:6px;">${cl.size} reports</span>
              <span class="badge" style="background:#f1f5f9;color:#334155;">Avg Sem Sim: ${Math.round(cl.avg_semantic_similarity * 100)}%</span>
            </div>
            <div style="font-size:11.5px;color:#475569;">Languages: ${Object.entries(cl.languages).map(([k,v]) => `${k.toUpperCase()}:${v}`).join(" • ")}</div>
          </div>
          <div style="font-size:12.5px;color:#334155;margin:4px 0 8px;">Representative: <em>${esc(cl.representative_title)}</em></div>
          <div style="display:flex;gap:6px;flex-wrap:wrap;">
            ${cl.sample_members.map((m) => `<a href="/complaints/${m.id}" class="badge" style="background:#f8fafc;border:1px solid #cbd5e1;color:#1e293b;">${esc(m.complaint_code)} (${m.language.toUpperCase()}): ${esc(m.title.slice(0, 34))}${m.title.length > 34 ? "…" : ""}</a>`).join("")}
          </div>
        </div>
      `).join("");
    } catch (err) { FixoraUI.toast(err.message, "error"); }
  }
  ["rng-thresh", "rng-radius"].forEach((id) => {
    document.getElementById(id).addEventListener("input", () => {
      clearTimeout(threshTimer);
      threshTimer = setTimeout(loadThreshold, 180);
    });
  });
  document.getElementById("th-cat").addEventListener("change", loadThreshold);

  // 5. GIS MAP & DBSCAN
  async function loadGisAndDbscan() {
    const cat = document.getElementById("map-cat").value;
    const st = document.getElementById("map-status").value;
    const eps = document.getElementById("rng-eps").value;
    const minpts = document.getElementById("rng-minpts").value;
    document.getElementById("lbl-eps").textContent = `${eps}m`;
    document.getElementById("lbl-minpts").textContent = minpts;

    const mapParams = new URLSearchParams();
    if (cat) mapParams.set("category", cat);
    if (st) mapParams.set("status", st);
    const dbParams = new URLSearchParams({ eps_meters: eps, min_samples: minpts });
    if (cat) dbParams.set("category", cat);

    try {
      const [mapData, dbData] = await Promise.all([
        FixoraUI.api(`/api/admin/map?${mapParams.toString()}`),
        FixoraUI.api(`/api/admin/clustering?${dbParams.toString()}`),
      ]);
      document.getElementById("dbscan-summary").innerHTML =
        `<strong>${dbData.algorithm}:</strong> Found <strong>${dbData.cluster_count}</strong> spatial clusters (${dbData.hotspot_count} major hotspots), ` +
        `<strong>${dbData.clustered_points}</strong> clustered complaints, and <strong>${dbData.noise_count}</strong> isolated noise points (out of ${dbData.total_points} points).`;

      const opts = {
        markers: mapData.markers,
        clusters: dbData.clusters,
        showHeatmap: document.getElementById("chk-heatmap").checked,
        showClusters: document.getElementById("chk-clusters").checked,
      };
      if (!adminMap) adminMap = new FixoraMap("admin-gis-map", opts);
      else adminMap.setData(opts);

      const list = document.getElementById("dbscan-list");
      list.innerHTML = dbData.clusters.map((cl) => `
        <div style="border:1px solid ${cl.is_hotspot ? "#fda4af" : "#e2e8f0"};background:${cl.is_hotspot ? "#fff1f2" : "#fff"};border-radius:10px;padding:10px 12px;margin-bottom:8px;">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
            <strong>${esc(cl.name)}</strong>
            <span class="badge ${cl.is_hotspot ? "badge-reopened" : "badge-submitted"}">${cl.complaint_count} pts</span>
          </div>
          <div style="font-size:11.5px;color:#475569;margin-top:3px;">
            Top: ${esc(cl.dominant_category)} • Unresolved: ${cl.unresolved_count} • Density: ${cl.density_per_km2}/km²
          </div>
        </div>
      `).join("") || `<div class="empty-state">No clusters formed with current parameters.</div>`;
    } catch (err) { FixoraUI.toast(err.message, "error"); }
  }
  document.getElementById("btn-run-dbscan").addEventListener("click", loadGisAndDbscan);
  document.getElementById("chk-heatmap").addEventListener("change", () => {
    if (adminMap) adminMap.setData({ showHeatmap: document.getElementById("chk-heatmap").checked });
  });
  document.getElementById("chk-clusters").addEventListener("change", () => {
    if (adminMap) adminMap.setData({ showClusters: document.getElementById("chk-clusters").checked });
  });
  document.getElementById("rng-eps").addEventListener("input", (e) => { document.getElementById("lbl-eps").textContent = `${e.target.value}m`; });
  document.getElementById("rng-minpts").addEventListener("input", (e) => { document.getElementById("lbl-minpts").textContent = e.target.value; });

  // 6. AI EVALUATION
  async function loadEvaluation() {
    try {
      const data = await FixoraUI.api("/api/admin/evaluation");
      document.getElementById("eval-disclaimer").innerHTML = `⚠️ <strong>Benchmark Notice:</strong> ${esc(data.evaluation_note)}`;
      document.getElementById("ev-prec").textContent = `${(data.metrics.precision * 100).toFixed(1)}%`;
      document.getElementById("ev-rec").textContent = `${(data.metrics.recall * 100).toFixed(1)}%`;
      document.getElementById("ev-f1").textContent = `${(data.metrics.f1_score * 100).toFixed(1)}%`;
      document.getElementById("ev-purity").textContent = `${(data.metrics.cluster_purity * 100).toFixed(1)}%`;
      document.getElementById("ev-tp").textContent = data.confusion_matrix.true_positives;
      document.getElementById("ev-fp").textContent = data.confusion_matrix.false_positives;
      document.getElementById("ev-fn").textContent = data.confusion_matrix.false_negatives;
      document.getElementById("ev-method").textContent = data.methodology;
      document.getElementById("ev-meta").innerHTML =
        `Labeled records: <strong>${data.labeled_count}</strong> • Pairs evaluated: <strong>${data.total_pairs.toLocaleString()}</strong> • Ground-truth groups: <strong>${data.ground_truth_incident_groups}</strong><br>` +
        `Mean score (same incident): <strong>${data.avg_scores.same_incident_mean}</strong> • Mean score (different): <strong>${data.avg_scores.different_incident_mean}</strong>`;

      FixoraCharts.dualHistogram("chart-sim-hist", data.similarity_histogram.labels, data.similarity_histogram.same_incident, data.similarity_histogram.different_incident);

      document.getElementById("ev-correct-list").innerHTML = data.correct_duplicate_examples.map((ex) => `
        <div style="border-bottom:1px solid #f1f5f9;padding:8px 0;font-size:12px;">
          <div><strong>${esc(ex.a_code)}</strong> ${FixoraUI.langBadge(ex.a_lang)} ↔ <strong>${esc(ex.b_code)}</strong> ${FixoraUI.langBadge(ex.b_lang)} <span class="badge badge-resolved">${Math.round(ex.combined_score * 100)}% • ${Math.round(ex.distance_m)}m</span></div>
          <div style="color:#475569;">${esc(ex.a_title)} / ${esc(ex.b_title)}</div>
        </div>
      `).join("");

      const errs = (data.false_positive_examples || []).map((e) => ({ kind: "False Positive", ...e }))
        .concat((data.false_negative_examples || []).map((e) => ({ kind: "Missed (FN)", ...e })));
      document.getElementById("ev-error-list").innerHTML = errs.length
        ? errs.slice(0, 8).map((ex) => `
          <div style="border-bottom:1px solid #f1f5f9;padding:8px 0;font-size:12px;">
            <div><span class="badge ${ex.kind === "False Positive" ? "badge-reopened" : "badge-under-review"}">${ex.kind}</span> <strong>${esc(ex.a_code)}</strong> ↔ <strong>${esc(ex.b_code)}</strong> (${Math.round(ex.combined_score * 100)}% • ${Math.round(ex.distance_m)}m)</div>
            <div style="color:#475569;">${esc(ex.a_title)} / ${esc(ex.b_title)}</div>
          </div>
        `).join("")
        : `<div class="empty-state">No false positives or missed pairs at current threshold!</div>`;
    } catch (err) { FixoraUI.toast(err.message, "error"); }
  }
  document.getElementById("btn-rerun-eval").addEventListener("click", loadEvaluation);

  // 7. INCIDENT GROUPS
  async function loadIncidentGroups() {
    const box = document.getElementById("incident-groups-container");
    try {
      const data = await FixoraUI.api("/api/admin/incident-groups");
      box.innerHTML = data.groups.map((g) => `
        <div class="card" style="margin-bottom:12px;">
          <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:10px;flex-wrap:wrap;">
            <div>
              <strong>${esc(g.group_code)} — ${esc(g.title)}</strong>
              <div style="font-size:12px;color:#475569;">${esc(g.category)} • 📍 ${esc(g.neighborhood)} • ${g.member_count} reports • 👥 ${g.support_count} supports</div>
            </div>
            <div style="display:flex;gap:6px;">
              ${FixoraUI.statusBadge(g.status)}
              ${FixoraUI.prioBadge(g.priority_level)}
              <span class="badge" style="background:#f1f5f9;color:#334155;">${esc(g.source_type)}</span>
            </div>
          </div>
          <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:10px;">
            ${g.members.map((m) => `<a href="/complaints/${m.id}" class="badge" style="background:#f8fafc;border:1px solid #cbd5e1;color:#1e293b;">${esc(m.complaint_code)} ${FixoraUI.langBadge(m.language)} ${esc(m.title.slice(0, 32))}${m.title.length > 32 ? "…" : ""}</a>`).join("")}
          </div>
        </div>
      `).join("");
    } catch (err) { FixoraUI.toast(err.message, "error"); }
  }

  // 8. FEEDBACK & USERS
  async function loadFeedbackAndUsers() {
    try {
      const [fb, us] = await Promise.all([
        FixoraUI.api("/api/admin/feedback"),
        FixoraUI.api("/api/admin/users"),
      ]);
      document.getElementById("fb-summary-pill").textContent = `${fb.avg_rating} ★ avg • ${fb.confirmed_percent}% confirmed`;
      FixoraCharts.horizontalBars("fb-rating-bars", fb.rating_distribution.map((r) => ({
        label: `${r.rating} ★ Stars`, count: r.count, color: r.rating >= 4 ? "#059669" : (r.rating === 3 ? "#d97706" : "#dc2626"),
      })));
      document.getElementById("fb-items-list").innerHTML = fb.items.slice(0, 20).map((f) => `
        <div style="border-bottom:1px solid #f1f5f9;padding:8px 0;font-size:12.5px;">
          <div style="display:flex;justify-content:space-between;">
            <strong>${esc(f.complaint_code)} • ${"★".repeat(f.rating)}${"☆".repeat(5 - f.rating)}</strong>
            ${f.resolution_confirmed ? '<span class="badge badge-resolved">Confirmed</span>' : '<span class="badge badge-reopened">Persists</span>'}
          </div>
          <div style="color:#475569;">${esc(f.comments || "No comment")} — <em>${esc(f.citizen_name)}</em></div>
        </div>
      `).join("");

      document.querySelector("#users-table tbody").innerHTML = us.users.map((u) => `
        <tr>
          <td><strong>${esc(u.user_code)}</strong></td>
          <td>${esc(u.full_name)} ${u.is_synthetic ? '<span class="lang-pill">DEMO</span>' : ""}</td>
          <td>${esc(u.email)}</td>
          <td>${esc(u.phone)}</td>
          <td><span class="badge ${u.role === "admin" ? "badge-verified" : "badge-submitted"}">${esc(u.role.toUpperCase())}</span></td>
          <td>${esc(u.neighborhood)}</td>
          <td>${u.submitted_count}</td>
          <td>${u.joined_count}</td>
        </tr>
      `).join("");
    } catch (err) { FixoraUI.toast(err.message, "error"); }
  }

  // 9. SAFE DEMO RESET
  document.getElementById("btn-demo-reset").addEventListener("click", async () => {
    const val = document.getElementById("reset-confirm-input").value.trim();
    if (val !== "RESET") {
      FixoraUI.toast("Please type RESET in the confirmation box first.", "warn");
      return;
    }
    try {
      const r = await FixoraUI.api("/api/admin/demo/reset", { method: "POST", body: { confirm: "RESET" } });
      document.getElementById("reset-confirm-input").value = "";
      loadedTabs.clear();
      loadOverview();
      FixoraUI.toast(`Database restored (${r.counts.complaints} complaints, ${r.counts.users} users)!`, "success");
    } catch (err) { FixoraUI.toast(err.message, "error"); }
  });

  loadOverview();
})();
