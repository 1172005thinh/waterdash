import {
  getIndicators,
  getMeasurements,
  getMeasurementsCsvUrl,
  getMeasurementsParquetUrl,
  getSite,
} from "../api.js";
import { icon } from "../icons.js";
import { t, formatNumber } from "../i18n.js";
import { getState } from "../store.js";
import {
  classBadge,
  classColor,
  echartsThemeColors,
  escapeHtml,
  evaluationBadge,
  renderEmptyState,
  renderErrorState,
  renderSkeleton,
} from "../ui.js";

const DEFAULT_INDICATOR_ORDER = ["pH", "DO", "COD", "NH4N", "NO2N", "TSS", "Coliform"];
const PAGE_SIZE = 25;

const EXTRA_INDICATOR_META = {
  pH: { name: "pH", unit: "pH", description: "Field pH (QCVN 08:2023 permissible 6.0–8.5)" },
  DO: { name: "Dissolved Oxygen", unit: "mg/L", description: "Dissolved oxygen (higher is better)" },
  COD: { name: "Chemical Oxygen Demand", unit: "mg/L", description: "Organic pollution demand (lower is better)" },
  BOD5: { name: "Biochemical Oxygen Demand (5-day)", unit: "mg/L", description: "Biodegradable organic matter" },
  NH4N: { name: "Ammonium Nitrogen (NH4+-N)", unit: "mg/L", description: "Nutrient / wastewater indicator" },
  NO2N: { name: "Nitrite Nitrogen (NO2--N)", unit: "mg/L", description: "QCVN 08:2023 limit 0.05 mg/L" },
  NO3N: { name: "Nitrate Nitrogen (NO3--N)", unit: "mg/L", description: "Oxidized nitrogen nutrient" },
  PO4P: { name: "Phosphate (PO43--P)", unit: "mg/L", description: "Eutrophication nutrient" },
  TSS: { name: "Total Suspended Solids", unit: "mg/L", description: "Suspended particulate matter" },
  Coliform: { name: "Total Coliform", unit: "MPN/100 mL", description: "Microbiological indicator (Group V)" },
  Ecoli: { name: "E. coli", unit: "MPN/100 mL", description: "Fecal coliform indicator (Group V)" },
  Temp: { name: "Water Temperature", unit: "°C", description: "Water temperature for DO saturation" },
};

function shiftYears(isoDate, yearsDelta) {
  if (!isoDate) return "";
  const [y, m, d] = isoDate.split("-").map(Number);
  const targetYear = y + yearsDelta;
  const isLeap = (targetYear % 4 === 0 && targetYear % 100 !== 0) || targetYear % 400 === 0;
  const safeDay = m === 2 && d === 29 && !isLeap ? 28 : d;
  return `${targetYear}-${String(m).padStart(2, "0")}-${String(safeDay).padStart(2, "0")}`;
}

export async function mountSiteDetail(container, ctx, siteId) {
  const prefs = getState();
  let site = null;
  let indicatorMetaMap = {};
  let seriesRes = null;
  let start = "";
  let end = "";
  let activePreset = "all";
  let includeImputed = prefs.includeImputed;
  let page = 1;
  let charts = [];

  container.innerHTML = renderSkeleton(4);

  function orderedIndicators() {
    const avail = seriesRes?.meta?.indicators?.length
      ? seriesRes.meta.indicators
      : DEFAULT_INDICATOR_ORDER;
    const primary = getState().defaultIndicator || avail[0];
    if (avail.includes(primary)) {
      return [primary, ...avail.filter((c) => c !== primary)];
    }
    return [...avail];
  }

  function disposeCharts() {
    for (const c of charts) {
      try {
        c.dispose();
      } catch {
        // ignore
      }
    }
    charts = [];
  }

  async function loadAll() {
    try {
      const [siteData, indRes] = await Promise.all([
        getSite(siteId, { signal: ctx.signal }),
        getIndicators(),
      ]);
      if (ctx.disposed) return;

      site = siteData;
      indicatorMetaMap = {
        ...EXTRA_INDICATOR_META,
        ...Object.fromEntries((indRes.data || []).map((i) => [i.code, i])),
      };
      await loadSeries();
    } catch (err) {
      if (err.name === "AbortError" || ctx.disposed) return;
      container.innerHTML = renderErrorState(err, "detail-retry-btn");
      document.getElementById("detail-retry-btn")?.addEventListener("click", loadAll);
    }
  }

  async function loadSeries() {
    try {
      const res = await getMeasurements(
        siteId,
        {
          start: start || null,
          end: end || null,
          include_imputed: includeImputed,
        },
        { signal: ctx.signal }
      );
      if (ctx.disposed) return;
      seriesRes = res;
      page = 1;
      render();
    } catch (err) {
      if (err.name === "AbortError" || ctx.disposed) return;
      container.innerHTML = renderErrorState(err, "detail-series-retry-btn");
      document.getElementById("detail-series-retry-btn")?.addEventListener("click", loadSeries);
    }
  }

  function renderForecastCard() {
    const fc = site.forecast;
    if (!fc) {
      if ((seriesRes?.meta?.dataset_id || "") !== "cnemc-weekly") {
        return "";
      }
      return `
        <section class="card glass forecast-card">
          <div class="forecast-main">
            <span class="kpi-icon-wrap">${icon("sparkles", 20)}</span>
            <div>
              <div class="card-title">${escapeHtml(t("detail.forecastTitle"))}</div>
              <div style="font-size:0.84rem;color:var(--text-muted)">${escapeHtml(t("detail.forecastNone"))}</div>
            </div>
          </div>
        </section>
      `;
    }

    const delta =
      fc.last_value !== null && fc.last_value !== undefined
        ? fc.predicted_value - fc.last_value
        : null;
    const deltaStr = delta === null ? "" : `${delta >= 0 ? "+" : ""}${delta.toFixed(2)}`;

    return `
      <section class="card glass forecast-card ${fc.is_stale ? "stale" : ""}">
        <div class="forecast-main">
          <span class="kpi-icon-wrap ${fc.is_stale ? "warn" : ""}" title="${escapeHtml(t("detail.forecastTip"))}">
            ${icon("trendingUp", 22)}
          </span>
          <div>
            <div class="card-title">
              <span>${escapeHtml(t("detail.forecastTitle"))}</span>
              <span class="info-hint" title="${escapeHtml(t("detail.forecastTip"))}">${icon("info", 14)}</span>
            </div>
            <div style="display:flex;align-items:baseline;gap:10px;flex-wrap:wrap;margin-top:4px">
              <span class="forecast-value mono">${escapeHtml(formatNumber(fc.predicted_value, 2))} <span class="forecast-unit">mg/L</span></span>
              ${classBadge(fc.predicted_class, false, { lg: true })}
              ${
                deltaStr
                  ? `<span class="pill mono">${escapeHtml(t("detail.forecastLast"))}: ${escapeHtml(formatNumber(fc.last_value, 2))} (${escapeHtml(deltaStr)})</span>`
                  : ""
              }
            </div>
          </div>
        </div>

        <div class="chip-group">
          <span class="pill mono">${icon("calendar", 12)} ${escapeHtml(t("detail.forecastTarget"))}: ${escapeHtml(fc.forecast_date)}</span>
          <span class="pill mono">${escapeHtml(fc.model_name)}</span>
          ${
            fc.is_stale
              ? `<span class="pill pill-warn mono" title="${escapeHtml(t("detail.forecastStaleTip", { date: fc.last_observation_date }))}">
                  ${icon("alertTriangle", 13)}
                  <span>${escapeHtml(t("detail.forecastStale", { n: fc.weeks_behind_dataset }))}</span>
                </span>`
              : `<span class="pill mono">${icon("clock", 12)} ${escapeHtml(fc.last_observation_date)}</span>`
          }
        </div>
      </section>
    `;
  }

  function render() {
    if (!site || !seriesRes) return;
    disposeCharts();

    const exportParams = {
      start: start || null,
      end: end || null,
      include_imputed: includeImputed,
    };
    const csvUrl = getMeasurementsCsvUrl(siteId, exportParams);
    const pqUrl = getMeasurementsParquetUrl(siteId, exportParams);

    const meta = seriesRes.meta || {};
    const indicators = orderedIndicators();
    const deciding =
      site.latest_evaluation?.deciding_indicator || site.latest_deciding_indicator || null;

    container.innerHTML = `
      <div class="stack-lg">
        <section class="card glass hero-card">
          <div class="hero-left">
            <a class="icon-btn" href="#/sites" aria-label="${escapeHtml(t("common.back"))}" title="${escapeHtml(t("common.back"))}">
              ${icon("arrowLeft", 18)}
            </a>
            <div>
              <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
                <h1 class="hero-title">${escapeHtml(site.name)}</h1>
                <span class="pill mono">#${escapeHtml(site.site_id)}</span>
                <span class="active-dot ${site.is_active ? "" : "inactive"}" title="${escapeHtml(site.is_active ? t("common.active") : t("common.inactive"))}" aria-hidden="true"></span>
                <span class="sr-only">${escapeHtml(site.is_active ? t("common.active") : t("common.inactive"))}</span>
              </div>
              <div class="hero-sub">
                <span class="mono">${icon("compass", 13)} ${escapeHtml(Number(site.latitude).toFixed(3))}°N, ${escapeHtml(Number(site.longitude).toFixed(3))}°E</span>
                <span>·</span>
                <span class="mono">${icon("calendar", 13)} ${escapeHtml(site.first_date)} → ${escapeHtml(site.last_date)} (${escapeHtml(site.n_weeks)}w)</span>
              </div>
            </div>
          </div>

          <div class="hero-right">
            ${evaluationBadge(site.latest_evaluation, {
              lg: true,
              fallbackClass: site.latest_class,
              fallbackEst: site.latest_class_estimated,
            })}
            ${
              deciding
                ? `<span class="pill mono">${escapeHtml(t("overview.deciding"))}: ${escapeHtml(deciding)}</span>`
                : ""
            }
            <a
              class="btn btn-primary"
              href="${escapeHtml(csvUrl)}"
              download="site-${escapeHtml(site.site_id)}-measurements.csv"
              title="${escapeHtml(t("common.csvTip"))}"
            >
              ${icon("download", 15)}
              <span>${escapeHtml(t("common.csv"))}</span>
            </a>
            <a
              class="btn"
              href="${escapeHtml(pqUrl)}"
              download="site-${escapeHtml(site.site_id)}-measurements.parquet"
              title="${escapeHtml(t("common.parquetTip"))}"
            >
              ${icon("database", 15)}
              <span>${escapeHtml(t("common.parquet"))}</span>
            </a>
          </div>
        </section>

        ${renderForecastCard()}

        <section class="card glass toolbar">
          <div class="chip-group" id="detail-presets">
            <button type="button" class="chip ${activePreset === "all" ? "active" : ""}" data-preset="all" aria-pressed="${activePreset === "all" ? "true" : "false"}">${escapeHtml(t("detail.presetAll"))}</button>
            <button type="button" class="chip ${activePreset === "5y" ? "active" : ""}" data-preset="5y" aria-pressed="${activePreset === "5y" ? "true" : "false"}">5Y</button>
            <button type="button" class="chip ${activePreset === "3y" ? "active" : ""}" data-preset="3y" aria-pressed="${activePreset === "3y" ? "true" : "false"}">${escapeHtml(t("detail.preset3y"))}</button>
            <button type="button" class="chip ${activePreset === "1y" ? "active" : ""}" data-preset="1y" aria-pressed="${activePreset === "1y" ? "true" : "false"}">${escapeHtml(t("detail.preset1y"))}</button>
            ${
              (meta.dataset_id || "") === "cnemc-weekly"
                ? `<button type="button" class="chip ${activePreset === "2016" ? "active" : ""}" data-preset="2016" aria-pressed="${activePreset === "2016" ? "true" : "false"}">${escapeHtml(t("detail.preset2016"))}</button>
                   <button type="button" class="chip ${activePreset === "2018" ? "active" : ""}" data-preset="2018" aria-pressed="${activePreset === "2018" ? "true" : "false"}">${escapeHtml(t("detail.preset2018"))}</button>`
                : ""
            }
          </div>

          <div class="chip-group">
            <input type="date" id="detail-start" class="input input-date" value="${escapeHtml(start)}" aria-label="Start date" />
            <span>→</span>
            <input type="date" id="detail-end" class="input input-date" value="${escapeHtml(end)}" aria-label="End date" />
            <button
              type="button"
              id="detail-real-only"
              class="chip ${!includeImputed ? "active" : ""}"
              aria-pressed="${!includeImputed ? "true" : "false"}"
              title="${escapeHtml(t("detail.realOnlyTip"))}"
            >
              ${icon(includeImputed ? "eye" : "eyeOff", 14)}
              <span>${escapeHtml(t("detail.realOnly"))}</span>
            </button>
          </div>

          <div class="chip-group">
            <span class="pill mono">${escapeHtml(t("detail.weeksCount", { n: meta.n_weeks ?? 0 }))}</span>
            <span class="pill mono">${escapeHtml(t("detail.missingCount", { n: meta.n_missing_weeks ?? 0 }))}</span>
            <span class="pill pill-river mono">${escapeHtml(t("detail.imputedCount", { n: meta.n_imputed_values ?? 0 }))}</span>
          </div>
        </section>

        <section class="charts-grid" id="detail-charts-grid">
          ${indicators
            .map((code) => {
              const info = indicatorMetaMap[code] || {};
              const dir =
                info.comparison === "at_most"
                  ? "≤"
                  : info.comparison === "at_least"
                  ? "≥"
                  : info.comparison === "within_range"
                  ? "6–9"
                  : "";
              const unit = info.unit ? `(${info.unit})` : "";
              return `
                <article class="card glass">
                  <div class="card-header">
                    <h2 class="card-title">
                      <span class="card-title-icon">${icon("activity", 17)}</span>
                      <span class="mono">${escapeHtml(code)}</span>
                      <span style="font-weight:500;font-size:0.84rem;color:var(--text-muted)">${escapeHtml(unit)}</span>
                      ${dir ? `<span class="pill mono">${escapeHtml(dir)}</span>` : ""}
                      <span class="info-hint" title="${escapeHtml(info.name || code)}${info.description ? " — " + escapeHtml(info.description) : ""}">${icon("info", 14)}</span>
                    </h2>
                    <div class="chip-group" style="font-size:0.74rem;color:var(--text-muted)">
                      <span class="pill">${escapeHtml(t("detail.observed"))}</span>
                      ${
                        includeImputed
                          ? `<span class="pill" style="border-style:dashed">${escapeHtml(t("detail.imputed"))}</span>`
                          : ""
                      }
                      <span class="pill pill-warn">${icon("alertTriangle", 11)} ${escapeHtml(t("detail.suspect"))}</span>
                    </div>
                  </div>
                  <div id="chart-${escapeHtml(code)}" class="chart-box-lg"></div>
                </article>
              `;
            })
            .join("")}
        </section>

        <section class="card glass">
          <div class="card-header">
            <h2 class="card-title">
              <span class="card-title-icon">${icon("table", 18)}</span>
              <span>${escapeHtml(t("detail.tableTitle"))}</span>
            </h2>
            <span class="pill mono">${escapeHtml((seriesRes.data || []).length)}</span>
          </div>
          <div id="detail-table-wrap"></div>
        </section>
      </div>
    `;

    bindFilterEvents();
    renderCharts(indicators);
    renderTable(indicators);
  }

  function bindFilterEvents() {
    document.getElementById("detail-presets")?.addEventListener("click", (e) => {
      const btn = e.target.closest("[data-preset]");
      if (!btn) return;
      const preset = btn.getAttribute("data-preset");
      activePreset = preset;
      const anchorEnd = site.last_date || getState().dataset?.data_end || "2018-12-24";
      if (preset === "all") {
        start = "";
        end = "";
      } else if (preset === "5y") {
        start = shiftYears(anchorEnd, -5);
        end = anchorEnd;
      } else if (preset === "3y") {
        start = shiftYears(anchorEnd, -3);
        end = anchorEnd;
      } else if (preset === "1y") {
        start = shiftYears(anchorEnd, -1);
        end = anchorEnd;
      } else if (preset === "2016") {
        start = "2016-01-01";
        end = "2016-12-31";
      } else if (preset === "2018") {
        start = "2018-01-01";
        end = "2018-03-31";
      }
      loadSeries();
    });

    const onDateChange = () => {
      activePreset = "custom";
      start = document.getElementById("detail-start")?.value || "";
      end = document.getElementById("detail-end")?.value || "";
      loadSeries();
    };
    document.getElementById("detail-start")?.addEventListener("change", onDateChange);
    document.getElementById("detail-end")?.addEventListener("change", onDateChange);

    document.getElementById("detail-real-only")?.addEventListener("click", () => {
      includeImputed = !includeImputed;
      loadSeries();
    });
  }

  function buildThresholdDecorations(meta, maxVal) {
    const markLineData = [];
    const markAreaData = [];
    if (!meta) return { markLineData, markAreaData };

    if (meta.comparison === "within_range" && Array.isArray(meta.allowed_range)) {
      const [lo, hi] = meta.allowed_range;
      markAreaData.push([
        { yAxis: lo, itemStyle: { color: "rgba(22, 163, 74, 0.08)" } },
        { yAxis: hi },
      ]);
      markLineData.push(
        { yAxis: lo, name: "pH min", lineStyle: { color: "#16a34a", type: "dashed", width: 1 }, label: { formatter: `${lo}`, position: "insideEndTop" } },
        { yAxis: hi, name: "pH max", lineStyle: { color: "#16a34a", type: "dashed", width: 1 }, label: { formatter: `${hi}`, position: "insideEndTop" } }
      );
      return { markLineData, markAreaData };
    }

    const limits = meta.class_limits || {};
    const orderedClasses = ["I", "II", "III", "IV", "V"];
    for (const cls of orderedClasses) {
      const val = limits[cls];
      if (val === undefined || val === null) continue;
      markLineData.push({
        yAxis: val,
        name: cls,
        lineStyle: {
          color: classColor(cls),
          type: cls === "III" || cls === "V" ? "dashed" : "dotted",
          width: cls === "III" ? 1.5 : 1,
          opacity: 0.75,
        },
        label: {
          formatter: cls,
          color: classColor(cls),
          fontSize: 10,
          fontWeight: 700,
          position: "insideEndTop",
        },
      });
    }

    if (meta.comparison === "at_most" && limits.I !== undefined) {
      const upper = Math.max(maxVal || 0, limits.V || 15) * 1.1;
      const bands = [
        [0, limits.I, "rgba(2, 132, 199, 0.06)"],
        [limits.I, limits.II, "rgba(13, 148, 136, 0.06)"],
        [limits.II, limits.III, "rgba(22, 163, 74, 0.06)"],
        [limits.III, limits.IV, "rgba(217, 119, 6, 0.06)"],
        [limits.IV, limits.V, "rgba(234, 88, 12, 0.06)"],
        [limits.V, upper, "rgba(220, 38, 38, 0.06)"],
      ];
      for (const [y0, y1, color] of bands) {
        if (y0 !== undefined && y1 !== undefined && y1 > y0) {
          markAreaData.push([{ yAxis: y0, itemStyle: { color } }, { yAxis: y1 }]);
        }
      }
    } else if (meta.comparison === "at_least" && limits.I !== undefined) {
      const upper = Math.max(maxVal || 10, limits.I * 1.25);
      const bands = [
        [limits.I, upper, "rgba(2, 132, 199, 0.06)"],
        [limits.II, limits.I, "rgba(13, 148, 136, 0.06)"],
        [limits.III, limits.II, "rgba(22, 163, 74, 0.06)"],
        [limits.IV, limits.III, "rgba(217, 119, 6, 0.06)"],
        [limits.V, limits.IV, "rgba(234, 88, 12, 0.06)"],
        [0, limits.V, "rgba(220, 38, 38, 0.06)"],
      ];
      for (const [y0, y1, color] of bands) {
        if (y0 !== undefined && y1 !== undefined && y1 > y0) {
          markAreaData.push([{ yAxis: y0, itemStyle: { color } }, { yAxis: y1 }]);
        }
      }
    }

    return { markLineData, markAreaData };
  }

  function renderCharts(indicators) {
    if (typeof window.echarts === "undefined") return;
    const rows = seriesRes.data || [];
    const dates = rows.map((r) => r.date);
    const theme = echartsThemeColors();

    for (const code of indicators) {
      const el = document.getElementById(`chart-${code}`);
      if (!el) continue;

      const meta = indicatorMetaMap[code];
      const obsData = [];
      const impData = [];
      const suspectData = [];
      let maxVal = 0;

      for (let i = 0; i < rows.length; i += 1) {
        const row = rows[i];
        const cell = row.values?.[code];
        const val = cell && cell.value !== null && cell.value !== undefined ? Number(cell.value) : null;
        if (val !== null && val > maxVal) maxVal = val;

        if (cell && !cell.is_imputed && val !== null) {
          obsData.push({ value: val, cell, row });
        } else {
          obsData.push(null);
        }

        if (includeImputed && val !== null) {
          if (cell?.is_imputed) {
            impData.push({ value: val, symbol: "emptyCircle", symbolSize: 7, cell, row });
          } else {
            const prevImp = rows[i - 1]?.values?.[code]?.is_imputed && rows[i - 1]?.values?.[code]?.value !== null;
            const nextImp = rows[i + 1]?.values?.[code]?.is_imputed && rows[i + 1]?.values?.[code]?.value !== null;
            if (prevImp || nextImp) {
              impData.push({ value: val, symbol: "circle", symbolSize: 0, isAnchor: true, cell, row });
            } else {
              impData.push(null);
            }
          }
        } else {
          impData.push(null);
        }

        if (cell && cell.quality_flag === "suspect" && val !== null) {
          suspectData.push({ value: val, cell, row });
        } else {
          suspectData.push(null);
        }
      }

      const { markLineData, markAreaData } = buildThresholdDecorations(meta, maxVal);
      const chart = window.echarts.init(el);

      const seriesList = [
        {
          name: t("detail.observed"),
          type: "line",
          data: obsData,
          connectNulls: false,
          showSymbol: rows.length <= 75,
          symbol: "circle",
          symbolSize: 5,
          lineStyle: { color: theme.river, width: 2 },
          itemStyle: { color: theme.river },
          markLine: { silent: true, symbol: "none", data: markLineData },
          markArea: { silent: true, data: markAreaData },
        },
      ];

      if (includeImputed) {
        seriesList.push({
          name: t("detail.imputed"),
          type: "line",
          data: impData,
          connectNulls: false,
          showSymbol: true,
          lineStyle: { color: theme.river, width: 1.75, type: "dashed", opacity: 0.85 },
          itemStyle: { color: theme.river, borderWidth: 1.75 },
        });
      }

      seriesList.push({
        name: t("detail.suspect"),
        type: "scatter",
        data: suspectData,
        symbol: "triangle",
        symbolSize: 11,
        z: 10,
        itemStyle: { color: theme.warn, borderColor: "#ffffff", borderWidth: 1 },
      });

      chart.setOption({
        animationDuration: 250,
        grid: { left: 46, right: 34, top: 18, bottom: 56 },
        tooltip: {
          trigger: "axis",
          backgroundColor: theme.tooltipBg,
          borderColor: theme.tooltipBorder,
          textStyle: { color: theme.text, fontSize: 12 },
          formatter(params) {
            if (!params || !params.length) return "";
            const idx = params[0].dataIndex;
            const r = rows[idx];
            if (!r) return "";
            const c = r.values?.[code];
            const valStr =
              c && c.value !== null && c.value !== undefined
                ? `${Number(c.value).toFixed(2)} ${escapeHtml(meta?.unit || "")}`
                : "—";
            const statusStr = escapeHtml(r.status);
            const flagStr = c ? escapeHtml(c.quality_flag) : "missing";
            const impStr = c?.is_imputed ? ` · ${escapeHtml(c.impute_method || "imputed")}` : "";
            const ev = r.evaluation;
            const evText =
              ev && ev.score !== null && ev.score !== undefined
                ? `${Number(ev.score).toFixed(1)} (${ev.level_label_en || ev.level_code || "—"})`
                : r.class || "—";
            return `
              <div class="mono" style="font-weight:700;margin-bottom:4px">${escapeHtml(r.date)}</div>
              <div><strong>${escapeHtml(code)}:</strong> <span class="mono">${valStr}</span></div>
              <div style="font-size:11px;opacity:0.85">${statusStr} · ${flagStr}${impStr}</div>
              <div style="font-size:11px;margin-top:2px">${escapeHtml(t("sites.colClass"))}: <strong>${escapeHtml(evText)}</strong></div>
            `;
          },
        },
        xAxis: {
          type: "category",
          data: dates,
          axisLine: { lineStyle: { color: theme.split } },
          axisLabel: { color: theme.muted, fontSize: 10 },
        },
        yAxis: {
          type: "value",
          scale: code === "pH",
          splitLine: { lineStyle: { color: theme.split } },
          axisLabel: { color: theme.muted, fontSize: 10 },
        },
        dataZoom: [
          { type: "inside", start: 0, end: 100 },
          {
            type: "slider",
            height: 18,
            bottom: 10,
            borderColor: theme.split,
            textStyle: { color: theme.muted, fontSize: 10 },
          },
        ],
        series: seriesList,
      });

      charts.push(chart);
    }

    if (charts.length > 1) {
      window.echarts.connect(charts);
    }
  }

  function renderTable(indicators) {
    const wrap = document.getElementById("detail-table-wrap");
    if (!wrap || !seriesRes) return;
    const allRows = [...(seriesRes.data || [])].reverse();
    const totalPages = Math.max(1, Math.ceil(allRows.length / PAGE_SIZE));
    if (page > totalPages) page = totalPages;
    const slice = allRows.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);

    if (!slice.length) {
      wrap.innerHTML = renderEmptyState("table", t("common.noData"));
      return;
    }

    const renderCell = (cell) => {
      if (!cell) return `<span class="mono" style="color:var(--text-muted)">—</span>`;
      const valText =
        cell.value !== null && cell.value !== undefined ? Number(cell.value).toFixed(2) : "—";
      const badges = [];
      if (cell.is_imputed) {
        badges.push(
          `<span class="mini-badge mini-imp" title="${escapeHtml(cell.impute_method || "imputed")}">imp</span>`
        );
      }
      if (cell.quality_flag === "suspect") {
        badges.push(
          `<span class="mini-badge mini-suspect" title="${escapeHtml(t("detail.suspect"))}">${icon("alertTriangle", 10)}</span>`
        );
      } else if (cell.quality_flag === "invalid") {
        badges.push(
          `<span class="mini-badge mini-invalid" title="${escapeHtml(t("detail.invalid"))}">inv</span>`
        );
      }
      return `<span class="cell-flag"><span class="mono">${valText}</span>${badges.join("")}</span>`;
    };

    const statusIcon = (status) => {
      if (status === "observed") return `<span class="pill">${icon("checkCircle", 12)} ${escapeHtml(t("detail.observed"))}</span>`;
      if (status === "imputed") return `<span class="pill pill-river">${icon("sparkles", 12)} ${escapeHtml(t("detail.imputed"))}</span>`;
      return `<span class="pill">${icon("xCircle", 12)} ${escapeHtml(t("detail.missing"))}</span>`;
    };

    wrap.innerHTML = `
      <div class="table-wrap">
        <table class="data-table">
          <thead>
            <tr>
              <th scope="col">${escapeHtml(t("detail.colDate"))}</th>
              <th scope="col">${escapeHtml(t("detail.colFlag"))}</th>
              <th scope="col">${escapeHtml(t("sites.colClass"))}</th>
              <th scope="col">${escapeHtml(t("sites.colDeciding"))}</th>
              ${indicators.map((code) => `<th scope="col" class="mono">${escapeHtml(code)}</th>`).join("")}
            </tr>
          </thead>
          <tbody>
            ${slice
              .map(
                (r) => `
              <tr>
                <td class="mono">${escapeHtml(r.date)}</td>
                <td>${statusIcon(r.status)}</td>
                <td>${evaluationBadge(r.evaluation, { fallbackClass: r.class, fallbackEst: r.class_estimated })}</td>
                <td class="mono">${escapeHtml(r.evaluation?.deciding_indicator || r.deciding_indicator || "—")}</td>
                ${indicators.map((code) => `<td>${renderCell(r.values?.[code])}</td>`).join("")}
              </tr>
            `
              )
              .join("")}
          </tbody>
        </table>
      </div>
      <div class="pagination">
        <button type="button" class="btn btn-sm" id="tbl-prev" ${page <= 1 ? "disabled" : ""}>
          ${icon("chevronLeft", 14)}
          <span>${escapeHtml(t("common.prev"))}</span>
        </button>
        <span class="pill mono">${escapeHtml(t("common.pageOf", { page, total: totalPages }))}</span>
        <button type="button" class="btn btn-sm" id="tbl-next" ${page >= totalPages ? "disabled" : ""}>
          <span>${escapeHtml(t("common.next"))}</span>
          ${icon("chevronRight", 14)}
        </button>
      </div>
    `;

    document.getElementById("tbl-prev")?.addEventListener("click", () => {
      if (page > 1) {
        page -= 1;
        renderTable(indicators);
      }
    });
    document.getElementById("tbl-next")?.addEventListener("click", () => {
      if (page < totalPages) {
        page += 1;
        renderTable(indicators);
      }
    });
  }

  await loadAll();

  return {
    onResize() {
      for (const c of charts) c.resize();
    },
    onThemeOrLang() {
      render();
    },
    onContextChange() {
      loadAll();
    },
    dispose() {
      disposeCharts();
    },
  };
}
