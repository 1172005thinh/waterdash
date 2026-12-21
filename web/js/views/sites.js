import { getSites } from "../api.js";
import { icon } from "../icons.js";
import { t, formatClass } from "../i18n.js";
import { getActiveContext, getStandardSpec, getState, setBbox } from "../store.js";
import {
  CLASS_ORDER,
  escapeHtml,
  evaluationBadge,
  formatBbox,
  renderEmptyState,
  renderErrorState,
  renderSkeleton,
} from "../ui.js";

function activeLevelOptions() {
  const ctx = getActiveContext();
  const spec = getStandardSpec(ctx.standard);
  const lang = getState().lang || "en";
  if (spec && Array.isArray(spec.levels) && spec.levels.length) {
    return [
      ...spec.levels.map((lvl) => ({
        code: lvl.code,
        label: lang === "vi" ? lvl.label_vi : lvl.label_en,
      })),
      { code: "unknown", label: formatClass("unknown") },
    ];
  }
  return CLASS_ORDER.map((c) => ({ code: c, label: formatClass(c) }));
}

export async function mountSites(container, ctx) {
  let allSites = [];
  let searchQuery = "";
  let levelFilter = "all";
  let activeOnly = false;
  let sortKey = "site_id";
  let sortAsc = true;

  container.innerHTML = renderSkeleton(2);

  async function load() {
    const { bbox } = getState();
    try {
      const res = await getSites({ bbox, page: 1, per_page: 500 }, { signal: ctx.signal });
      if (ctx.disposed) return;
      allSites = res.data || [];
      render();
    } catch (err) {
      if (err.name === "AbortError" || ctx.disposed) return;
      container.innerHTML = renderErrorState(err, "sites-retry-btn");
      document.getElementById("sites-retry-btn")?.addEventListener("click", load);
    }
  }

  function siteLevelCode(s) {
    return s.latest_evaluation?.level_code || s.latest_class || "unknown";
  }

  function siteLevelRank(s) {
    if (s.latest_evaluation && s.latest_evaluation.level_rank != null) {
      return s.latest_evaluation.level_rank;
    }
    return 99;
  }

  function getFilteredSorted() {
    const q = searchQuery.trim().toLowerCase();
    const filtered = allSites.filter((s) => {
      if (activeOnly && !s.is_active) return false;
      if (levelFilter !== "all" && siteLevelCode(s) !== levelFilter) return false;
      if (q) {
        const nameMatch = (s.name || "").toLowerCase().includes(q);
        const idMatch = String(s.site_id || "").toLowerCase().includes(q);
        if (!nameMatch && !idMatch) return false;
      }
      return true;
    });

    filtered.sort((a, b) => {
      let cmp = 0;
      if (sortKey === "site_id") {
        const na = Number(a.site_id);
        const nb = Number(b.site_id);
        cmp =
          !Number.isNaN(na) && !Number.isNaN(nb)
            ? na - nb
            : String(a.site_id).localeCompare(String(b.site_id));
      } else if (sortKey === "name") {
        cmp = String(a.name).localeCompare(String(b.name));
      } else if (sortKey === "is_active") {
        cmp = Number(b.is_active) - Number(a.is_active);
      } else if (sortKey === "latest_level") {
        cmp = siteLevelRank(a) - siteLevelRank(b);
      } else if (sortKey === "last_date") {
        cmp = String(a.last_date || "").localeCompare(String(b.last_date || ""));
      } else if (sortKey === "n_weeks") {
        cmp = (a.n_weeks || 0) - (b.n_weeks || 0);
      }
      return sortAsc ? cmp : -cmp;
    });

    return filtered;
  }

  function sortIcon(key) {
    if (sortKey !== key) return "";
    return sortAsc ? icon("chevronUp", 13) : icon("chevronDown", 13);
  }

  function ariaSortAttr(key) {
    if (sortKey !== key) return "none";
    return sortAsc ? "ascending" : "descending";
  }

  function siteRowHtml(s) {
    const statusLabel = s.is_active ? t("common.active") : t("common.inactive");
    const deciding = s.latest_evaluation?.deciding_indicator || s.latest_deciding_indicator || "—";
    return `
      <tr class="clickable" data-site-id="${escapeHtml(s.site_id)}">
        <td>
          <div style="font-weight:600">${escapeHtml(s.name)}</div>
          <div class="mono" style="font-size:0.75rem;color:var(--text-muted)">#${escapeHtml(s.site_id)}</div>
        </td>
        <td>
          <span class="active-dot ${s.is_active ? "" : "inactive"}" title="${escapeHtml(statusLabel)}" aria-hidden="true"></span>
          <span class="sr-only">${escapeHtml(statusLabel)}</span>
        </td>
        <td>${evaluationBadge(s.latest_evaluation, { fallbackClass: s.latest_class, fallbackEst: s.latest_class_estimated })}</td>
        <td class="mono">${escapeHtml(deciding)}</td>
        <td class="mono">${escapeHtml(s.last_date || "—")}</td>
        <td class="mono">${escapeHtml(s.n_weeks)}</td>
        <td>
          <a class="btn btn-sm" href="#/sites/${encodeURIComponent(s.site_id)}" aria-label="${escapeHtml(s.name)}">
            ${icon("arrowRight", 14)}
          </a>
        </td>
      </tr>
    `;
  }

  function render() {
    const { bbox } = getState();
    const rows = getFilteredSorted();
    const levels = activeLevelOptions();

    const levelChips = [
      `<button type="button" class="chip ${levelFilter === "all" ? "active" : ""}" data-cls="all" aria-pressed="${levelFilter === "all" ? "true" : "false"}">${escapeHtml(t("common.all"))}</button>`,
      ...levels.map((lvl) => {
        const isActive = levelFilter === lvl.code;
        return `<button type="button" class="chip ${isActive ? "active" : ""}" data-cls="${escapeHtml(lvl.code)}" aria-pressed="${isActive ? "true" : "false"}">${escapeHtml(lvl.label)}</button>`;
      }),
    ].join("");

    const rowsHtml = rows.length
      ? rows.map(siteRowHtml).join("")
      : `<tr><td colspan="7">${renderEmptyState("search", t("sites.empty"))}</td></tr>`;

    container.innerHTML = `
      <div class="stack-lg">
        <section class="card glass stack-md">
          <div class="toolbar">
            <div class="search-box">
              <span class="search-box-icon">${icon("search", 16)}</span>
              <input
                type="search"
                id="sites-search"
                class="input"
                value="${escapeHtml(searchQuery)}"
                placeholder="${escapeHtml(t("sites.searchPlaceholder"))}"
                aria-label="${escapeHtml(t("sites.searchPlaceholder"))}"
              />
            </div>

            <div class="chip-group">
              ${
                bbox
                  ? `<span class="pill pill-river mono">${icon("crop", 12)} ${escapeHtml(formatBbox(bbox))}</span>
                     <button type="button" class="btn btn-sm" id="sites-bbox-reset">${icon("rotateCcw", 13)} ${escapeHtml(t("common.reset"))}</button>`
                  : ""
              }
              <button type="button" class="chip ${activeOnly ? "active" : ""}" id="sites-active-toggle" aria-pressed="${activeOnly ? "true" : "false"}">
                ${icon("activity", 13)}
                <span>${escapeHtml(t("sites.activeOnly"))}</span>
              </button>
              <span class="pill mono">${rows.length} / ${allSites.length}</span>
            </div>
          </div>

          <div class="chip-group" id="sites-class-chips">
            ${levelChips}
          </div>
        </section>

        <section class="card glass" style="padding: 0;">
          <div class="table-wrap" style="border:0;">
            <table class="data-table">
              <thead>
                <tr>
                  <th scope="col" aria-sort="${ariaSortAttr("name")}"><button type="button" class="sort-btn" data-sort="name">${escapeHtml(t("sites.colSite"))} ${sortIcon("name")}</button></th>
                  <th scope="col" aria-sort="${ariaSortAttr("is_active")}"><button type="button" class="sort-btn" data-sort="is_active">${escapeHtml(t("sites.colStatus"))} ${sortIcon("is_active")}</button></th>
                  <th scope="col" aria-sort="${ariaSortAttr("latest_level")}"><button type="button" class="sort-btn" data-sort="latest_level">${escapeHtml(t("sites.colClass"))} ${sortIcon("latest_level")}</button></th>
                  <th scope="col">${escapeHtml(t("sites.colDeciding"))}</th>
                  <th scope="col" aria-sort="${ariaSortAttr("last_date")}"><button type="button" class="sort-btn" data-sort="last_date">${escapeHtml(t("sites.colLastDate"))} ${sortIcon("last_date")}</button></th>
                  <th scope="col" aria-sort="${ariaSortAttr("n_weeks")}"><button type="button" class="sort-btn" data-sort="n_weeks">${escapeHtml(t("sites.colWeeks"))} ${sortIcon("n_weeks")}</button></th>
                  <th scope="col"><span class="sr-only">${escapeHtml(t("sites.colAction"))}</span></th>
                </tr>
              </thead>
              <tbody id="sites-tbody">
                ${rowsHtml}
              </tbody>
            </table>
          </div>
        </section>
      </div>
    `;

    const searchInput = document.getElementById("sites-search");
    searchInput?.addEventListener("input", (e) => {
      searchQuery = e.target.value;
      updateRowsOnly();
    });

    document.getElementById("sites-active-toggle")?.addEventListener("click", () => {
      activeOnly = !activeOnly;
      render();
    });

    document.getElementById("sites-bbox-reset")?.addEventListener("click", () => {
      setBbox(null);
      load();
    });

    document.getElementById("sites-class-chips")?.addEventListener("click", (e) => {
      const btn = e.target.closest("[data-cls]");
      if (!btn) return;
      levelFilter = btn.getAttribute("data-cls");
      render();
    });

    container.querySelectorAll("[data-sort]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const key = btn.getAttribute("data-sort");
        if (sortKey === key) {
          sortAsc = !sortAsc;
        } else {
          sortKey = key;
          sortAsc = true;
        }
        render();
      });
    });

    bindRowNavigation();
  }

  function updateRowsOnly() {
    const tbody = document.getElementById("sites-tbody");
    const countPill = container.querySelector(".toolbar .pill.mono:last-child");
    if (!tbody) return;
    const rows = getFilteredSorted();
    if (countPill) countPill.textContent = `${rows.length} / ${allSites.length}`;
    tbody.innerHTML = rows.length
      ? rows.map(siteRowHtml).join("")
      : `<tr><td colspan="7">${renderEmptyState("search", t("sites.empty"))}</td></tr>`;
    bindRowNavigation();
  }

  function bindRowNavigation() {
    container.querySelectorAll("tbody tr[data-site-id]").forEach((tr) => {
      tr.addEventListener("click", (e) => {
        if (e.target.closest("a, button")) return;
        const id = tr.getAttribute("data-site-id");
        window.location.hash = `#/sites/${encodeURIComponent(id)}`;
      });
    });
  }

  await load();

  return {
    onThemeOrLang: render,
    onContextChange() {
      levelFilter = "all";
      load();
    },
    dispose() {},
  };
}
