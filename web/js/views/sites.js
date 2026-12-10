import { getSites } from "../api.js";
import { icon } from "../icons.js";
import { t, formatClass } from "../i18n.js";
import { getState, setBbox } from "../store.js";
import {
  CLASS_ORDER,
  classBadge,
  escapeHtml,
  formatBbox,
  renderEmptyState,
  renderErrorState,
  renderSkeleton,
} from "../ui.js";

const CLASS_RANK = {
  I: 1,
  II: 2,
  III: 3,
  IV: 4,
  V: 5,
  worse_than_V: 6,
  unknown: 99,
};

export async function mountSites(container, ctx) {
  let allSites = [];
  let searchQuery = "";
  let classFilter = "all";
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

  function getFilteredSorted() {
    const q = searchQuery.trim().toLowerCase();
    const filtered = allSites.filter((s) => {
      if (activeOnly && !s.is_active) return false;
      if (classFilter !== "all") {
        const cls = s.latest_class || "unknown";
        if (cls !== classFilter) return false;
      }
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
        cmp = !Number.isNaN(na) && !Number.isNaN(nb) ? na - nb : String(a.site_id).localeCompare(String(b.site_id));
      } else if (sortKey === "name") {
        cmp = String(a.name).localeCompare(String(b.name));
      } else if (sortKey === "is_active") {
        cmp = Number(b.is_active) - Number(a.is_active);
      } else if (sortKey === "latest_class") {
        cmp = (CLASS_RANK[a.latest_class || "unknown"] ?? 99) - (CLASS_RANK[b.latest_class || "unknown"] ?? 99);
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

  function render() {
    const { bbox } = getState();
    const rows = getFilteredSorted();

    const classChips = [
      `<button type="button" class="chip ${classFilter === "all" ? "active" : ""}" data-cls="all">${escapeHtml(t("common.all"))}</button>`,
      ...CLASS_ORDER.map((c) => {
        const active = classFilter === c ? "active" : "";
        return `<button type="button" class="chip ${active}" data-cls="${escapeHtml(c)}">${escapeHtml(formatClass(c))}</button>`;
      }),
    ].join("");

    const rowsHtml = rows.length
      ? rows
          .map(
            (s) => `
          <tr class="clickable" data-site-id="${escapeHtml(s.site_id)}" tabindex="0">
            <td>
              <div style="font-weight:600">${escapeHtml(s.name)}</div>
              <div class="mono" style="font-size:0.75rem;color:var(--text-muted)">#${escapeHtml(s.site_id)}</div>
            </td>
            <td>
              <span class="active-dot ${s.is_active ? "" : "inactive"}" title="${escapeHtml(s.is_active ? t("common.active") : t("common.inactive"))}"></span>
            </td>
            <td>${classBadge(s.latest_class, s.latest_class_estimated)}</td>
            <td class="mono">${escapeHtml(s.latest_deciding_indicator || "—")}</td>
            <td class="mono">${escapeHtml(s.last_date || "—")}</td>
            <td class="mono">${escapeHtml(s.n_weeks)}</td>
            <td>
              <a class="btn btn-sm" href="#/sites/${encodeURIComponent(s.site_id)}" aria-label="${escapeHtml(s.name)}">
                ${icon("arrowRight", 14)}
              </a>
            </td>
          </tr>
        `
          )
          .join("")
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
              <button type="button" class="chip ${activeOnly ? "active" : ""}" id="sites-active-toggle">
                ${icon("activity", 13)}
                <span>${escapeHtml(t("sites.activeOnly"))}</span>
              </button>
              <span class="pill mono">${rows.length} / ${allSites.length}</span>
            </div>
          </div>

          <div class="chip-group" id="sites-class-chips">
            ${classChips}
          </div>
        </section>

        <section class="card glass" style="padding: 0;">
          <div class="table-wrap" style="border:0;">
            <table class="data-table">
              <thead>
                <tr>
                  <th><button type="button" class="sort-btn" data-sort="name">${escapeHtml(t("sites.colSite"))} ${sortIcon("name")}</button></th>
                  <th><button type="button" class="sort-btn" data-sort="is_active">${escapeHtml(t("sites.colStatus"))} ${sortIcon("is_active")}</button></th>
                  <th><button type="button" class="sort-btn" data-sort="latest_class">${escapeHtml(t("sites.colClass"))} ${sortIcon("latest_class")}</button></th>
                  <th>${escapeHtml(t("sites.colDeciding"))}</th>
                  <th><button type="button" class="sort-btn" data-sort="last_date">${escapeHtml(t("sites.colLastDate"))} ${sortIcon("last_date")}</button></th>
                  <th><button type="button" class="sort-btn" data-sort="n_weeks">${escapeHtml(t("sites.colWeeks"))} ${sortIcon("n_weeks")}</button></th>
                  <th></th>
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
      classFilter = btn.getAttribute("data-cls");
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
      ? rows
          .map(
            (s) => `
          <tr class="clickable" data-site-id="${escapeHtml(s.site_id)}" tabindex="0">
            <td>
              <div style="font-weight:600">${escapeHtml(s.name)}</div>
              <div class="mono" style="font-size:0.75rem;color:var(--text-muted)">#${escapeHtml(s.site_id)}</div>
            </td>
            <td>
              <span class="active-dot ${s.is_active ? "" : "inactive"}" title="${escapeHtml(s.is_active ? t("common.active") : t("common.inactive"))}"></span>
            </td>
            <td>${classBadge(s.latest_class, s.latest_class_estimated)}</td>
            <td class="mono">${escapeHtml(s.latest_deciding_indicator || "—")}</td>
            <td class="mono">${escapeHtml(s.last_date || "—")}</td>
            <td class="mono">${escapeHtml(s.n_weeks)}</td>
            <td>
              <a class="btn btn-sm" href="#/sites/${encodeURIComponent(s.site_id)}" aria-label="${escapeHtml(s.name)}">
                ${icon("arrowRight", 14)}
              </a>
            </td>
          </tr>
        `
          )
          .join("")
      : `<tr><td colspan="7">${renderEmptyState("search", t("sites.empty"))}</td></tr>`;
    bindRowNavigation();
  }

  function bindRowNavigation() {
    container.querySelectorAll("tbody tr[data-site-id]").forEach((tr) => {
      tr.addEventListener("click", (e) => {
        if (e.target.closest("a")) return;
        const id = tr.getAttribute("data-site-id");
        window.location.hash = `#/sites/${encodeURIComponent(id)}`;
      });
      tr.addEventListener("keydown", (e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          const id = tr.getAttribute("data-site-id");
          window.location.hash = `#/sites/${encodeURIComponent(id)}`;
        }
      });
    });
  }

  await load();

  return {
    onThemeOrLang: render,
    dispose() {},
  };
}
