(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const MAX_BYTES = 5 * 1024 * 1024;
  const state = { resumeId: null, results: [], page: 1, pageSize: 10, sort: "score",
                  saved: new Set(JSON.parse(localStorage.getItem("savedJobs") || "[]")) };

  // ---- tiny safe DOM helper: text only, never innerHTML (job data is third-party) -------------
  function h(tag, props = {}, ...kids) {
    const el = document.createElement(tag);
    for (const [k, v] of Object.entries(props)) {
      if (k === "class") el.className = v;
      else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
      else if (v !== null && v !== undefined && v !== false) el.setAttribute(k, v === true ? "" : v);
    }
    for (const kid of kids.flat()) if (kid !== null && kid !== undefined) el.append(kid.nodeType ? kid : document.createTextNode(kid));
    return el;
  }
  const safeUrl = (u) => { try { const p = new URL(u); return ["http:", "https:"].includes(p.protocol) ? p.href : null; } catch { return null; } };

  // ---- api ----------------------------------------------------------------------------------
  async function api(path, opts) {
    let res;
    try { res = await fetch(path, opts); }
    catch { throw new Error("Cannot reach the server. Is the backend running?"); }
    if (res.status === 204) return null;
    let body = null;
    try { body = await res.json(); } catch { /* non-JSON error */ }
    if (!res.ok) {
      const e = body && body.error;
      throw new Error(e ? `${e.message}${e.request_id ? ` (ref ${e.request_id})` : ""}` : `Request failed (${res.status}).`);
    }
    return body;
  }

  // ---- ui helpers ---------------------------------------------------------------------------
  function alertBox(msg, kind = "error") {
    const box = h("div", { class: `alert ${kind}`, role: "alert" }, h("span", {}, msg),
      h("button", { "aria-label": "Dismiss", onclick: (e) => e.currentTarget.parentElement.remove() }, "✕"));
    $("alerts").append(box);
    return box;
  }
  const clearAlerts = () => $("alerts").replaceChildren();
  function busy(on, text = "Working…") { $("loading").hidden = !on; $("loadingText").textContent = text;
    $("searchBtn").disabled = on; }

  async function refreshStatus() {
    const el = $("status");
    try {
      const s = await api("/api/health");
      const ok = s.llm_reachable;
      el.className = "status " + (ok ? "ok" : "warn");
      $("statusText").textContent = ok ? `AI ready · ${s.llm_model}` : "AI offline · using keyword matching";
    } catch { el.className = "status bad"; $("statusText").textContent = "Backend offline"; }
  }

  // ---- resume upload ------------------------------------------------------------------------
  async function uploadResume(file) {
    clearAlerts();
    if (!file) return;
    if (file.size > MAX_BYTES) return alertBox("File is too large (max 5 MB).");
    if (!/\.(pdf|docx|txt|md)$/i.test(file.name)) return alertBox("Please upload a PDF, DOCX or TXT file.");
    busy(true, "Reading and analysing your resume…");
    try {
      const fd = new FormData(); fd.append("file", file);
      const p = await api("/api/resume/upload", { method: "POST", body: fd });
      state.resumeId = p.resume_id;
      $("drop").classList.add("done");
      $("dropText").replaceChildren(h("strong", {}, "✓ " + file.name), h("br"), h("small", {}, "Click to replace"));
      renderProfile(p);
      p.warnings.forEach((w) => alertBox(w, "warn"));
      await search(true);
    } catch (e) { alertBox(e.message); busy(false); }
  }

  function renderProfile(p) {
    const box = $("profile"); box.hidden = false;
    box.replaceChildren(
      h("div", { class: "title" }, p.titles.length ? p.titles.slice(0, 2).join(" · ") : "Profile detected"),
      p.years_experience ? h("div", {}, `~${p.years_experience} yrs experience`) : null,
      p.summary ? h("div", { class: "hint" }, p.summary) : null,
      h("div", { class: "chips" }, p.skills.slice(0, 14).map((s) => h("span", { class: "chip" }, s))),
    );
  }

  // ---- search -------------------------------------------------------------------------------
  async function search(fromUpload = false) {
    if (!fromUpload) clearAlerts();
    const query = $("q").value.trim();
    if (!query && !state.resumeId) return alertBox("Upload a resume or enter keywords first.", "warn");
    busy(true, "Matching jobs…");
    try {
      const data = await api("/api/jobs/search", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query: query || null, resume_id: state.resumeId, location: $("loc").value.trim() || null,
                               remote_only: $("remote").checked }) });
      state.results = data.results; state.page = 1;
      state.sort = "score"; $("sort").value = "score";
      data.warnings.forEach((w) => alertBox(w, "warn"));
      $("empty").hidden = data.total > 0;
      $("resultsSection").hidden = data.total === 0;
      render();
    } catch (e) { alertBox(e.message); } finally { busy(false); }
  }

  // ---- results ------------------------------------------------------------------------------
  const ts = (j) => (j.date_posted ? Date.parse(j.date_posted) || null : null);
  function sorted() {
    let rows = state.results.slice();
    if ($("savedOnly").checked) rows = rows.filter((j) => state.saved.has(j.id));
    const nullsLast = (dir) => (a, b) => { const x = ts(a), y = ts(b);
      if (x === null && y === null) return b.ats_score - a.ats_score; if (x === null) return 1; if (y === null) return -1; return dir * (x - y); };
    if (state.sort === "date_desc") rows.sort(nullsLast(-1));
    else if (state.sort === "date_asc") rows.sort(nullsLast(1));
    else rows.sort((a, b) => b.ats_score - a.ats_score);
    return rows;
  }
  const scoreColor = (s) => (s >= 70 ? "var(--ok)" : s >= 40 ? "var(--warn)" : "var(--bad)");
  const fmtDate = (d) => { const t = Date.parse(d); return t ? new Date(t).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" }) : "Date not provided"; };

  function card(j) {
    const url = safeUrl(j.url);
    const title = url ? h("a", { href: url, target: "_blank", rel: "noopener noreferrer nofollow" }, j.title) : j.title;
    const saved = state.saved.has(j.id);
    return h("article", { class: "job" },
      h("div", { class: "score", style: `--p:${j.ats_score};--c:${scoreColor(j.ats_score)}`, title: "ATS match score" }, h("span", {}, j.ats_score)),
      h("div", {},
        h("h3", {}, title),
        h("div", { class: "meta" }, [j.company, j.location, j.remote ? "Remote" : null, j.employment_type, fmtDate(j.date_posted)].filter(Boolean).join(" · ")),
        j.match_reason ? h("div", { class: "reason" }, j.match_reason) : null,
        h("div", { class: "desc" }, j.description.length > 200 ? j.description.slice(0, 200) + "…" : j.description),
        h("div", { class: "chips" },
          j.matched_keywords.map((k) => h("span", { class: "chip hit", title: "Matches your resume/search" }, "✓ " + k)),
          j.missing_keywords.slice(0, 5).map((k) => h("span", { class: "chip miss", title: "Required by job, not found in resume" }, "✗ " + k))),
      ),
      h("div", { class: "side" },
        h("button", { class: "star" + (saved ? " on" : ""), "aria-label": saved ? "Unsave job" : "Save job", "aria-pressed": String(saved),
          onclick: () => toggleSave(j.id) }, saved ? "★" : "☆")),
    );
  }

  function render() {
    const rows = sorted();
    const pages = Math.max(1, Math.ceil(rows.length / state.pageSize));
    state.page = Math.min(state.page, pages);
    const start = (state.page - 1) * state.pageSize;
    $("summary").textContent = `${rows.length} job${rows.length === 1 ? "" : "s"} · showing ${rows.length ? start + 1 : 0}–${Math.min(start + state.pageSize, rows.length)}`;
    $("list").replaceChildren(...rows.slice(start, start + state.pageSize).map(card));
    $("savedCount").textContent = state.saved.size;
    renderPager(pages);
  }

  function renderPager(pages) {
    const nav = $("pager"); nav.replaceChildren();
    if (pages <= 1) return;
    const btn = (label, p, dis = false, cur = false) =>
      h("button", { class: "btn small" + (cur ? " cur" : ""), disabled: dis, "aria-current": cur ? "page" : null,
        onclick: () => { state.page = p; render(); window.scrollTo({ top: $("resultsSection").offsetTop - 10, behavior: "smooth" }); } }, label);
    nav.append(btn("‹ Prev", state.page - 1, state.page === 1));
    const show = new Set([1, pages, state.page - 1, state.page, state.page + 1]);
    let last = 0;
    for (let p = 1; p <= pages; p++) {
      if (!show.has(p)) continue;
      if (p - last > 1) nav.append(h("span", {}, "…"));
      nav.append(btn(String(p), p, false, p === state.page)); last = p;
    }
    nav.append(btn("Next ›", state.page + 1, state.page === pages));
  }

  function toggleSave(id) {
    state.saved.has(id) ? state.saved.delete(id) : state.saved.add(id);
    localStorage.setItem("savedJobs", JSON.stringify([...state.saved]));
    render();
  }

  function exportCsv() {
    const esc = (v) => { let s = String(v ?? ""); if (/^[=+\-@\t\r]/.test(s)) s = "'" + s; return `"${s.replace(/"/g, '""')}"`; }; // CSV-injection safe
    const rows = sorted();
    const head = ["Title", "Company", "Location", "Date posted", "ATS score", "URL"];
    const csv = [head, ...rows.map((j) => [j.title, j.company, j.location, j.date_posted || "", j.ats_score, j.url])].map((r) => r.map(esc).join(",")).join("\n");
    const a = h("a", { href: URL.createObjectURL(new Blob([csv], { type: "text/csv" })), download: "jobs.csv" });
    a.click(); URL.revokeObjectURL(a.href);
  }

  // ---- wiring -------------------------------------------------------------------------------
  const drop = $("drop"), file = $("file");
  drop.addEventListener("click", () => file.click());
  drop.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); file.click(); } });
  file.addEventListener("change", () => { uploadResume(file.files[0]); file.value = ""; });
  ["dragenter", "dragover"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add("over"); }));
  ["dragleave", "drop"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.remove("over"); }));
  drop.addEventListener("drop", (e) => uploadResume(e.dataTransfer.files[0]));

  $("searchForm").addEventListener("submit", (e) => { e.preventDefault(); search(); });
  $("clearBtn").addEventListener("click", async () => {
    if (state.resumeId) api(`/api/resume/${state.resumeId}`, { method: "DELETE" }).catch(() => {});
    Object.assign(state, { resumeId: null, results: [], page: 1 });
    $("searchForm").reset(); $("profile").hidden = true; $("resultsSection").hidden = true; $("empty").hidden = true;
    drop.classList.remove("done");
    $("dropText").replaceChildren(h("strong", {}, "Drag & drop"), " or click to choose", h("br"), h("small", {}, "PDF, DOCX or TXT · max 5 MB"));
    clearAlerts();
  });
  $("sort").addEventListener("change", (e) => { state.sort = e.target.value; state.page = 1; render(); });
  $("pageSize").addEventListener("change", (e) => { state.pageSize = parseInt(e.target.value, 10); state.page = 1; render(); });
  $("savedOnly").addEventListener("change", () => { state.page = 1; render(); });
  $("csvBtn").addEventListener("click", exportCsv);

  refreshStatus(); setInterval(refreshStatus, 30000);
})();
