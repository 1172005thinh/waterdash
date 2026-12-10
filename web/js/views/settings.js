import { getAlerts } from "../api.js";
import { icon } from "../icons.js";
import { t } from "../i18n.js";
import { getState, setPrefs, setRuntime } from "../store.js";
import {
  alertRowHtml,
  escapeHtml,
  formatBbox,
  renderEmptyState,
  renderErrorState,
  renderSkeleton,
} from "../ui.js";

const INDICATORS = ["CODMn", "NH4N", "DO", "pH"];

export async function mountSettings(container, ctx) {
  let alertsData = getState().alerts;
  let alertFilter = "all"; // 'all' | 'worse_than_iii' | 'class_drop'

  container.innerHTML = renderSkeleton(2);

  async function loadAlerts() {
    const { bbox } = getState();
    try {
      const res = await getAlerts({ bbox, limit: 200 }, { signal: ctx.signal });
      if (ctx.disposed) return;
      alertsData = res;
      setRuntime({ alerts: res });
      render();
    } catch (err) {
      if (err.name === "AbortError" || ctx.disposed) return;
      container.innerHTML = renderErrorState(err, "settings-retry-btn");
      document.getElementById("settings-retry-btn")?.addEventListener("click", loadAlerts);
    }
  }

  function render() {
    const prefs = getState();
    const allAlerts = alertsData?.data || [];
    const filteredAlerts =
      alertFilter === "all"
        ? allAlerts
        : allAlerts.filter((a) => (a.reasons || []).includes(alertFilter));
    const meta = alertsData?.meta || { total: 0, critical: 0, warning: 0 };

    container.innerHTML = `
      <div class="two-col-grid">
        <section class="card glass">
          <div class="card-header">
            <h2 class="card-title">
              <span class="card-title-icon">${icon("sliders", 18)}</span>
              <span>${escapeHtml(t("settings.title"))}</span>
            </h2>
          </div>

          <div class="pref-row">
            <span class="pref-label">${icon("sun", 16)} ${escapeHtml(t("settings.theme"))}</span>
            <div class="chip-group" id="pref-theme">
              <button type="button" class="chip ${prefs.theme === "auto" ? "active" : ""}" data-theme-val="auto" aria-pressed="${prefs.theme === "auto" ? "true" : "false"}">
                ${icon("monitor", 13)} Auto
              </button>
              <button type="button" class="chip ${prefs.theme === "light" ? "active" : ""}" data-theme-val="light" aria-pressed="${prefs.theme === "light" ? "true" : "false"}">
                ${icon("sun", 13)} Light
              </button>
              <button type="button" class="chip ${prefs.theme === "dark" ? "active" : ""}" data-theme-val="dark" aria-pressed="${prefs.theme === "dark" ? "true" : "false"}">
                ${icon("moon", 13)} Dark
              </button>
            </div>
          </div>

          <div class="pref-row">
            <span class="pref-label">${icon("globe", 16)} ${escapeHtml(t("settings.lang"))}</span>
            <div class="chip-group" id="pref-lang">
              <button type="button" class="chip ${prefs.lang === "en" ? "active" : ""}" data-lang-val="en" aria-pressed="${prefs.lang === "en" ? "true" : "false"}">EN · English</button>
              <button type="button" class="chip ${prefs.lang === "vi" ? "active" : ""}" data-lang-val="vi" aria-pressed="${prefs.lang === "vi" ? "true" : "false"}">VI · Tiếng Việt</button>
            </div>
          </div>

          <div class="pref-row">
            <span class="pref-label">${icon("activity", 16)} ${escapeHtml(t("settings.defaultIndicator"))}</span>
            <div class="chip-group" id="pref-indicator">
              ${INDICATORS.map(
                (code) =>
                  `<button type="button" class="chip mono ${prefs.defaultIndicator === code ? "active" : ""}" data-ind-val="${escapeHtml(code)}" aria-pressed="${prefs.defaultIndicator === code ? "true" : "false"}">${escapeHtml(code)}</button>`
              ).join("")}
            </div>
          </div>

          <div class="pref-row">
            <span class="pref-label">${icon("eye", 16)} ${escapeHtml(t("settings.includeImputed"))}</span>
            <div class="chip-group" id="pref-imputed">
              <button type="button" class="chip ${prefs.includeImputed ? "active" : ""}" data-imp-val="true" aria-pressed="${prefs.includeImputed ? "true" : "false"}">
                ${icon("checkCircle", 13)} ON
              </button>
              <button type="button" class="chip ${!prefs.includeImputed ? "active" : ""}" data-imp-val="false" aria-pressed="${!prefs.includeImputed ? "true" : "false"}">
                ${icon("eyeOff", 13)} OFF
              </button>
            </div>
          </div>
        </section>

        <section class="card glass stack-md">
          <div class="card-header" style="margin-bottom:0">
            <h2 class="card-title">
              <span class="card-title-icon">${icon("bell", 18)}</span>
              <span>${escapeHtml(t("settings.alertsTitle"))}</span>
            </h2>
            <div class="chip-group">
              ${
                prefs.bbox
                  ? `<span class="pill pill-river mono">${icon("crop", 11)} ${escapeHtml(formatBbox(prefs.bbox))}</span>`
                  : ""
              }
              <span class="pill pill-danger mono">${escapeHtml(meta.critical)} ${escapeHtml(t("alerts.critical"))}</span>
              <span class="pill mono">${escapeHtml(meta.total)}</span>
            </div>
          </div>

          <div class="chip-group" id="settings-alert-filters">
            <button type="button" class="chip ${alertFilter === "all" ? "active" : ""}" data-af="all" aria-pressed="${alertFilter === "all" ? "true" : "false"}">${escapeHtml(t("alerts.all"))}</button>
            <button type="button" class="chip ${alertFilter === "worse_than_iii" ? "active" : ""}" data-af="worse_than_iii" aria-pressed="${alertFilter === "worse_than_iii" ? "true" : "false"}">${escapeHtml(t("alerts.worseThanIii"))}</button>
            <button type="button" class="chip ${alertFilter === "class_drop" ? "active" : ""}" data-af="class_drop" aria-pressed="${alertFilter === "class_drop" ? "true" : "false"}">${escapeHtml(t("alerts.drop"))}</button>
          </div>

          <div class="alert-list" style="max-height:540px;overflow-y:auto">
            ${
              filteredAlerts.length
                ? filteredAlerts.map(alertRowHtml).join("")
                : renderEmptyState("checkCircle", t("alerts.empty"))
            }
          </div>
        </section>
      </div>
    `;

    document.getElementById("pref-theme")?.addEventListener("click", (e) => {
      const btn = e.target.closest("[data-theme-val]");
      if (!btn) return;
      setPrefs({ theme: btn.getAttribute("data-theme-val") });
      render();
    });

    document.getElementById("pref-lang")?.addEventListener("click", (e) => {
      const btn = e.target.closest("[data-lang-val]");
      if (!btn) return;
      setPrefs({ lang: btn.getAttribute("data-lang-val") });
      render();
    });

    document.getElementById("pref-indicator")?.addEventListener("click", (e) => {
      const btn = e.target.closest("[data-ind-val]");
      if (!btn) return;
      setPrefs({ defaultIndicator: btn.getAttribute("data-ind-val") });
      render();
    });

    document.getElementById("pref-imputed")?.addEventListener("click", (e) => {
      const btn = e.target.closest("[data-imp-val]");
      if (!btn) return;
      setPrefs({ includeImputed: btn.getAttribute("data-imp-val") === "true" });
      render();
    });

    document.getElementById("settings-alert-filters")?.addEventListener("click", (e) => {
      const btn = e.target.closest("[data-af]");
      if (!btn) return;
      alertFilter = btn.getAttribute("data-af");
      render();
    });
  }

  await loadAlerts();

  return {
    onThemeOrLang: render,
    dispose() {},
  };
}
