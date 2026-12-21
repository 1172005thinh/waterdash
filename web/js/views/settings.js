import { getAlerts, getConfig, getDatasets, getStandards } from "../api.js";
import { icon } from "../icons.js";
import { t } from "../i18n.js";
import { getActiveContext, getStandardSpec, getState, setPrefs, setRuntime } from "../store.js";
import {
  alertRowHtml,
  escapeHtml,
  formatBbox,
  renderEmptyState,
  renderErrorState,
  renderSkeleton,
} from "../ui.js";

const DEFAULT_INDICATORS = ["CODMn", "NH4N", "DO", "pH"];

export async function mountSettings(container, ctx) {
  let alertsData = getState().alerts;
  let alertFilter = "all";

  container.innerHTML = renderSkeleton(2);

  async function loadData() {
    const { bbox } = getState();
    try {
      const [alertsRes, datasetsRes, standardsRes, configRes] = await Promise.all([
        getAlerts({ bbox, limit: 200 }, { signal: ctx.signal }),
        getDatasets({ signal: ctx.signal }).catch(() => null),
        getStandards().catch(() => null),
        getConfig({ signal: ctx.signal }).catch(() => null),
      ]);
      if (ctx.disposed) return;
      alertsData = alertsRes;
      const runtimePatch = { alerts: alertsRes };
      if (datasetsRes) runtimePatch.datasets = datasetsRes.data || [];
      if (standardsRes) runtimePatch.standards = standardsRes.data || [];
      if (configRes) runtimePatch.appConfig = configRes;
      setRuntime(runtimePatch);
      render();
    } catch (err) {
      if (err.name === "AbortError" || ctx.disposed) return;
      container.innerHTML = renderErrorState(err, "settings-retry-btn");
      document.getElementById("settings-retry-btn")?.addEventListener("click", loadData);
    }
  }

  function render() {
    const st = getState();
    const activeCtx = getActiveContext();
    const standards = st.standards || [];
    const datasets = st.datasets || [];
    const activeStdSpec = getStandardSpec(activeCtx.standard);
    const indicators = st.dataset?.indicators?.length ? st.dataset.indicators : DEFAULT_INDICATORS;

    const allAlerts = alertsData?.data || [];
    const filteredAlerts =
      alertFilter === "all"
        ? allAlerts
        : alertFilter === "poor"
        ? allAlerts.filter((a) =>
            (a.reasons || []).some((r) => r === "worse_than_iii" || r === "poor_quality")
          )
        : allAlerts.filter((a) =>
            (a.reasons || []).some((r) => r === "class_drop" || r === "quality_drop")
          );
    const meta = alertsData?.meta || { total: 0, critical: 0, warning: 0 };
    const lang = st.lang || "en";

    const levelsPreviewHtml = (activeStdSpec?.levels || [])
      .map(
        (lvl) => `
        <span class="pill" style="border-color:${escapeHtml(lvl.color_hex)}55">
          <span class="legend-dot" style="background:${escapeHtml(lvl.color_hex)}"></span>
          <span>${escapeHtml(lang === "vi" ? lvl.label_vi : lvl.label_en)}</span>
          <span class="mono" style="opacity:0.75">(${escapeHtml(lvl.range_text)})</span>
        </span>`
      )
      .join("");

    const dbEngine = st.appConfig?.database_backend || "postgresql";

    container.innerHTML = `
      <div class="stack-lg">
        <section class="card glass stack-md">
          <div class="card-header" style="margin-bottom:0">
            <h2 class="card-title">
              <span class="card-title-icon">${icon("shieldCheck", 18)}</span>
              <span>${escapeHtml(t("settings.standardTitle"))}</span>
            </h2>
            <div class="chip-group">
              <span class="pill pill-river mono">${icon("database", 12)} ${escapeHtml(dbEngine.toUpperCase())} + Apache Parquet</span>
              <a class="btn btn-sm" href="#/admin">${icon("upload", 13)} ${escapeHtml(t("nav.admin"))}</a>
            </div>
          </div>

          <div class="pref-row">
            <span class="pref-label">${icon("database", 16)} ${escapeHtml(t("settings.dataset"))}</span>
            <div class="chip-group" id="pref-dataset">
              ${
                datasets.length
                  ? datasets
                      .map(
                        (ds) => `
                      <button
                        type="button"
                        class="chip ${activeCtx.datasetId === ds.dataset_id ? "active" : ""}"
                        data-ds-val="${escapeHtml(ds.dataset_id)}"
                        data-ds-std="${escapeHtml(ds.default_standard || "gb3838")}"
                        title="${escapeHtml(ds.name)} (${ds.n_sites} sites)"
                      >
                        <span class="mono">${escapeHtml(ds.dataset_id)}</span>
                        <span style="opacity:0.8">(${escapeHtml(ds.n_sites)})</span>
                      </button>`
                      )
                      .join("")
                  : `<span class="pill mono">${escapeHtml(activeCtx.datasetId)}</span>`
              }
            </div>
          </div>

          <div class="pref-row">
            <span class="pref-label">${icon("shieldCheck", 16)} ${escapeHtml(t("settings.standard"))}</span>
            <div class="chip-group" id="pref-standard">
              ${standards
                .map(
                  (s) => `
                <button
                  type="button"
                  class="chip ${activeCtx.standard === s.id ? "active" : ""}"
                  data-std-val="${escapeHtml(s.id)}"
                  title="${escapeHtml(s.description)}"
                >
                  ${escapeHtml(s.short_name)}
                </button>`
                )
                .join("")}
            </div>
          </div>

          ${
            activeCtx.standard === "vn_wqi"
              ? `
            <div class="pref-row">
              <span class="pref-label">${icon("sliders", 16)} ${escapeHtml(t("settings.vnTemp"))}</span>
              <div class="chip-group">
                <input
                  type="number"
                  id="pref-vn-temp"
                  class="input input-date"
                  style="width:92px"
                  min="0"
                  max="45"
                  step="0.5"
                  value="${escapeHtml(activeCtx.vnWqiTempC)}"
                />
                <button
                  type="button"
                  id="pref-vn-partial"
                  class="chip ${activeCtx.vnWqiAllowPartial ? "active" : ""}"
                  title="${escapeHtml(t("settings.vnPartialTip"))}"
                >
                  ${icon(activeCtx.vnWqiAllowPartial ? "checkCircle" : "xCircle", 13)}
                  <span>${escapeHtml(t("settings.vnPartial"))}: ${activeCtx.vnWqiAllowPartial ? "ON" : "OFF"}</span>
                </button>
              </div>
            </div>`
              : ""
          }

          ${
            activeStdSpec
              ? `
            <div style="font-size:0.82rem;color:var(--text-muted);line-height:1.5">
              <div><strong>${escapeHtml(activeStdSpec.name)}</strong> — ${escapeHtml(activeStdSpec.description)}</div>
              <div class="chip-group" style="margin-top:8px">${levelsPreviewHtml}</div>
            </div>`
              : ""
          }
        </section>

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
                <button type="button" class="chip ${st.theme === "auto" ? "active" : ""}" data-theme-val="auto" aria-pressed="${st.theme === "auto" ? "true" : "false"}">
                  ${icon("monitor", 13)} Auto
                </button>
                <button type="button" class="chip ${st.theme === "light" ? "active" : ""}" data-theme-val="light" aria-pressed="${st.theme === "light" ? "true" : "false"}">
                  ${icon("sun", 13)} Light
                </button>
                <button type="button" class="chip ${st.theme === "dark" ? "active" : ""}" data-theme-val="dark" aria-pressed="${st.theme === "dark" ? "true" : "false"}">
                  ${icon("moon", 13)} Dark
                </button>
              </div>
            </div>

            <div class="pref-row">
              <span class="pref-label">${icon("globe", 16)} ${escapeHtml(t("settings.lang"))}</span>
              <div class="chip-group" id="pref-lang">
                <button type="button" class="chip ${st.lang === "en" ? "active" : ""}" data-lang-val="en" aria-pressed="${st.lang === "en" ? "true" : "false"}">EN · English</button>
                <button type="button" class="chip ${st.lang === "vi" ? "active" : ""}" data-lang-val="vi" aria-pressed="${st.lang === "vi" ? "true" : "false"}">VI · Tiếng Việt</button>
              </div>
            </div>

            <div class="pref-row">
              <span class="pref-label">${icon("activity", 16)} ${escapeHtml(t("settings.defaultIndicator"))}</span>
              <div class="chip-group" id="pref-indicator">
                ${indicators
                  .map(
                    (code) =>
                      `<button type="button" class="chip mono ${st.defaultIndicator === code ? "active" : ""}" data-ind-val="${escapeHtml(code)}" aria-pressed="${st.defaultIndicator === code ? "true" : "false"}">${escapeHtml(code)}</button>`
                  )
                  .join("")}
              </div>
            </div>

            <div class="pref-row">
              <span class="pref-label">${icon("eye", 16)} ${escapeHtml(t("settings.includeImputed"))}</span>
              <div class="chip-group" id="pref-imputed">
                <button type="button" class="chip ${st.includeImputed ? "active" : ""}" data-imp-val="true" aria-pressed="${st.includeImputed ? "true" : "false"}">
                  ${icon("checkCircle", 13)} ON
                </button>
                <button type="button" class="chip ${!st.includeImputed ? "active" : ""}" data-imp-val="false" aria-pressed="${!st.includeImputed ? "true" : "false"}">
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
                  st.bbox
                    ? `<span class="pill pill-river mono">${icon("crop", 11)} ${escapeHtml(formatBbox(st.bbox))}</span>`
                    : ""
                }
                <span class="pill pill-danger mono">${escapeHtml(meta.critical)} ${escapeHtml(t("alerts.critical"))}</span>
                <span class="pill mono">${escapeHtml(meta.total)}</span>
              </div>
            </div>

            <div class="chip-group" id="settings-alert-filters">
              <button type="button" class="chip ${alertFilter === "all" ? "active" : ""}" data-af="all">${escapeHtml(t("alerts.all"))}</button>
              <button type="button" class="chip ${alertFilter === "poor" ? "active" : ""}" data-af="poor">${escapeHtml(activeCtx.standard === "gb3838" ? t("alerts.worseThanIii") : t("alerts.poorQuality"))}</button>
              <button type="button" class="chip ${alertFilter === "drop" ? "active" : ""}" data-af="drop">${escapeHtml(t("alerts.drop"))}</button>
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
      </div>
    `;

    document.getElementById("pref-dataset")?.addEventListener("click", (e) => {
      const btn = e.target.closest("[data-ds-val]");
      if (!btn) return;
      const dsId = btn.getAttribute("data-ds-val");
      const dsStd = btn.getAttribute("data-ds-std");
      setPrefs({ datasetId: dsId, standard: dsStd || activeCtx.standard });
    });

    document.getElementById("pref-standard")?.addEventListener("click", (e) => {
      const btn = e.target.closest("[data-std-val]");
      if (!btn) return;
      setPrefs({ standard: btn.getAttribute("data-std-val") });
    });

    document.getElementById("pref-vn-temp")?.addEventListener("change", (e) => {
      const val = Number(e.target.value);
      if (!Number.isNaN(val) && val >= 0 && val <= 45) {
        setPrefs({ vnWqiTempC: val });
      }
    });

    document.getElementById("pref-vn-partial")?.addEventListener("click", () => {
      setPrefs({ vnWqiAllowPartial: !activeCtx.vnWqiAllowPartial });
    });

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

  await loadData();

  return {
    onThemeOrLang: render,
    onContextChange: loadData,
    dispose() {},
  };
}
