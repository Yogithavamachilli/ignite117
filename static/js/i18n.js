/* Lightweight EN / Telugu UI translation helper for FIXORA */
window.FIXORA_I18N = {
  lang: localStorage.getItem("fixora_lang") || "en",
  dict: {
    en: {
      tagline: "Report. Track. Resolve.",
      city: "Vizianagaram, Andhra Pradesh • AI Civic Complaint Platform",
      sign_in_title: "Sign in to FIXORA",
      sign_in_sub: "Access your civic dashboard or municipal control room.",
      sign_up_tab: "Create Account",
      sign_in_tab: "Sign In",
      email_label: "Email, Mobile Number, or User ID",
      password_label: "Password",
      sign_in_btn: "Sign In",
      create_btn: "Create Citizen Account",
      demo_title: "Synthetic Hackathon Demo Accounts",
      f1_t: "GPS Reporting", f1_s: "Vizianagaram map pinning",
      f2_t: "Photo Evidence", f2_s: "Verified JPG/PNG uploads",
      f3_t: "AI Duplicate Detection", f3_s: "TF-IDF + LSA + Haversine",
      f4_t: "Multilingual", f4_s: "English, Telugu & Tanglish",
      report_issue: "Report an Issue",
      my_reports: "My Reports",
      joined_incidents: "Joined Incidents",
      notifications: "Notifications",
      profile: "Profile",
      logout: "Log Out",
    },
    te: {
      tagline: "ఫిర్యాదు చేయండి. ట్రాక్ చేయండి. పరిష్కరించండి.",
      city: "విజయనగరం, ఆంధ్రప్రదేశ్ • ఏఐ పౌర ఫిర్యాదుల వేదిక",
      sign_in_title: "FIXORA లో సైన్ ఇన్ చేయండి",
      sign_in_sub: "మీ పౌర డాష్‌బోర్డ్ లేదా మున్సిపల్ కంట్రోల్ రూమ్‌ను యాక్సెస్ చేయండి.",
      sign_up_tab: "ఖాతా సృష్టించండి",
      sign_in_tab: "సైన్ ఇన్",
      email_label: "ఇమెయిల్, మొబైల్ నంబర్ లేదా యూజర్ ఐడి",
      password_label: "పాస్‌వర్డ్",
      sign_in_btn: "సైన్ ఇన్ చేయండి",
      create_btn: "పౌర ఖాతా సృష్టించండి",
      demo_title: "హ్యాకథాన్ డెమో ఖాతాలు (సింథటిక్)",
      f1_t: "జీపీఎస్ రిపోర్టింగ్", f1_s: "విజయనగరం మ్యాప్ పిన్నింగ్",
      f2_t: "ఫోటో ఆధారాలు", f2_s: "JPG/PNG అప్‌లోడ్",
      f3_t: "ఏఐ డూప్లికేట్ గుర్తింపు", f3_s: "TF-IDF + LSA + Haversine",
      f4_t: "బహుభాషా మద్దతు", f4_s: "ఇంగ్లీష్, తెలుగు & తంగ్లీష్",
      report_issue: "సమస్యను నివేదించండి",
      my_reports: "నా ఫిర్యాదులు",
      joined_incidents: "చేరిన సమస్యలు",
      notifications: "నోటిఫికేషన్లు",
      profile: "ప్రొఫైల్",
      logout: "లాగ్ అవుట్",
    },
  },
  apply(lang) {
    this.lang = lang === "te" ? "te" : "en";
    localStorage.setItem("fixora_lang", this.lang);
    const d = this.dict[this.lang];
    document.querySelectorAll("[data-i18n]").forEach((el) => {
      const k = el.getAttribute("data-i18n");
      if (d[k]) el.textContent = d[k];
    });
    document.querySelectorAll("[data-lang-toggle]").forEach((btn) => {
      btn.textContent = this.lang === "en" ? "EN / తెలుగు" : "తెలుగు / EN";
    });
  },
  toggle() {
    this.apply(this.lang === "en" ? "te" : "en");
  },
};

/* Global UI helpers: Toast + Status/Priority badge formatters */
window.FixoraUI = {
  toast(msg, kind = "info") {
    let box = document.getElementById("toast-container");
    if (!box) {
      box = document.createElement("div");
      box.id = "toast-container";
      box.className = "toast-container";
      document.body.appendChild(box);
    }
    const el = document.createElement("div");
    el.className = `toast ${kind}`;
    el.textContent = msg;
    box.appendChild(el);
    setTimeout(() => { el.remove(); }, 4200);
  },
  escapeHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  },
  statusBadge(status) {
    const cls = "badge-" + String(status || "Submitted").toLowerCase().replace(/\s+/g, "-");
    return `<span class="badge ${cls}">${this.escapeHtml(status)}</span>`;
  },
  prioBadge(level) {
    const cls = "prio-" + String(level || "Medium").toLowerCase();
    return `<span class="badge ${cls}">${this.escapeHtml(level)}</span>`;
  },
  langBadge(lang) {
    const map = { en: "EN", te: "తెలుగు", mixed: "TE-EN" };
    return `<span class="lang-pill">${map[lang] || String(lang || "EN").toUpperCase()}</span>`;
  },
  progressForStatus(status) {
    const map = {
      "Submitted": [12, "#0284c7"],
      "Under Review": [28, "#d97706"],
      "Verified": [45, "#4f46e5"],
      "Assigned": [62, "#7c3aed"],
      "In Progress": [78, "#9333ea"],
      "Resolved": [100, "#059669"],
      "Reopened": [35, "#dc2626"],
      "Rejected": [100, "#64748b"],
    };
    return map[status] || [15, "#0284c7"];
  },
  fmtDate(iso) {
    if (!iso) return "—";
    const d = new Date(iso);
    if (isNaN(d.getTime())) return String(iso).slice(0, 10);
    return d.toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" });
  },
  fmtDateTime(iso) {
    if (!iso) return "—";
    const d = new Date(iso);
    if (isNaN(d.getTime())) return String(iso);
    return d.toLocaleString("en-IN", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" });
  },
  async api(url, opts = {}) {
    const headers = Object.assign({ "X-Requested-With": "XMLHttpRequest" }, opts.headers || {});
    if (opts.body && !(opts.body instanceof FormData) && typeof opts.body === "object") {
      headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(opts.body);
    }
    const res = await fetch(url, Object.assign({ credentials: "same-origin" }, opts, { headers }));
    let data = {};
    try { data = await res.json(); } catch (_) {}
    if (!res.ok) {
      const err = new Error(data.error || `Request failed (${res.status})`);
      err.status = res.status;
      throw err;
    }
    return data;
  },
};

document.addEventListener("DOMContentLoaded", () => {
  window.FIXORA_I18N.apply(window.FIXORA_I18N.lang);
  document.querySelectorAll("[data-lang-toggle]").forEach((btn) => {
    btn.addEventListener("click", () => window.FIXORA_I18N.toggle());
  });
});
