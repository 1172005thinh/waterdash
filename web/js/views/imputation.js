import { getImputation } from "../api.js";
import { icon } from "../icons.js";
import { t, formatNumber } from "../i18n.js";
import { getState } from "../store.js";
import {
  echartsThemeColors,
  escapeHtml,
  renderEmptyState,
  renderErrorState,
  renderSkeleton,
} from "../ui.js";

const DEFAULT_INDICATORS = ["CODMn", "NH4N", "DO", "pH"];
const METHODS = ["locf", "linear", "seasonal"];

export async function mountImputation(container, ctx) {
  let summary = null;
  let selectedIndicator = getState().defaultIndicator || "CODMn";
  let metric = "mae";
  let chart = null;

  container.innerHTML = renderSkeleton(3);

  async function load() {
    try {
      const data = await getImputation({ signal: ctx.signal });
      if (ctx.disposed) return;
      summary = data;
      const inds = Object.keys(summary.methods || {});
      if (inds.length && !inds.includes(selectedIndicator)) {
        selectedIndicator = inds[0];
      }
      render();
    } catch (err) {
      if (err.name === "AbortError" || ctx.disposed) return;
      container.innerHTML = renderErrorState(err, "imp-retry-btn");
      document.getElementById("imp-retry-btn")?.addEventListener("click", load);
    }
  }

  function render() {
    if (!summary) return;
    if (chart) {
      chart.dispose();
      chart = null;
    }

    const methodsMap = summary.methods || {};
    const countsMap = summary.imputed_by_indicator || {};
    const indicators = Object.keys(methodsMap).length ? Object.keys(methodsMap) : DEFAULT_INDICATORS;
    if (!indicators.includes(selectedIndicator)) {
      selectedIndicator = indicators[0];
    }
    const chosenMethod = methodsMap[selectedIndicator] || "linear";

    const methodChips = indicators
      .map((code) => {
        const m = methodsMap[code] || "—";
        const cnt = countsMap[code] ?? 0;
        return `<span class="pill mono" title="${escapeHtml(code)}: ${escapeHtml(cnt)}">${escapeHtml(code)}: <strong>${escapeHtml(m)}</strong> (${Number(cnt).toLocaleString()})</span>`;
      })
      .join("");

    const evalRows = (summary.evaluation || []).filter(
      (r) => r.indicator === selectedIndicator && r.gap_weeks <= (summary.max_gap_weeks || 4)
    );

    const sortedRows = [...evalRows].sort(
      (a, b) => a.gap_weeks - b.gap_weeks || METHODS.indexOf(a.method) - METHODS.indexOf(b.method)
    );

    container.innerHTML = `
      <div class="stack-lg">
        <section class="kpi-grid" style="grid-template-columns: repeat(3, minmax(0, 1fr))">
          <div class="kpi-card glass" title="${escapeHtml(t("imputation.maxGapTip"))}">
            <div class="kpi-icon-wrap">${icon("clock", 22)}</div>
            <div class="kpi-body">
              <div class="kpi-value">${escapeHtml(summary.max_gap_weeks)}w</div>
              <div class="kpi-label">
                <span>${escapeHtml(t("imputation.maxGap"))}</span>
                <span class="info-hint" title="${escapeHtml(t("imputation.maxGapTip"))}">${icon("info", 13)}</span>
              </div>
            </div>
          </div>

          <div class="kpi-card glass">
            <div class="kpi-icon-wrap ok">${icon("sparkles", 22)}</div>
            <div class="kpi-body">
              <div class="kpi-value">${escapeHtml(Number(summary.n_imputed_values || 0).toLocaleString())}</div>
              <div class="kpi-label">
                <span>${escapeHtml(t("imputation.totalCells"))}</span>
              </div>
            </div>
          </div>

          <div class="kpi-card glass">
            <div class="kpi-icon-wrap">${icon("checkCircle", 22)}</div>
            <div class="kpi-body">
              <div class="kpi-value mono">${escapeHtml(chosenMethod)}</div>
              <div class="kpi-label">
                <span>${escapeHtml(t("imputation.method"))} (${escapeHtml(selectedIndicator)})</span>
              </div>
            </div>
          </div>
        </section>

        <section class="card glass toolbar">
          <div class="chip-group" id="imp-ind-chips">
            ${indicators
              .map(
                (c) =>
                  `<button type="button" class="chip mono ${selectedIndicator === c ? "active" : ""}" data-ind="${escapeHtml(c)}" aria-pressed="${selectedIndicator === c ? "true" : "false"}">${escapeHtml(c)}</button>`
              )
              .join("")}
          </div>

          <div class="chip-group">
            ${methodChips}
          </div>

          <div class="chip-group" id="imp-metric-chips">
            ${["mae", "rmse", "nmae"]
              .map(
                (m) =>
                  `<button type="button" class="chip mono ${metric === m ? "active" : ""}" data-metric="${m}" aria-pressed="${metric === m ? "true" : "false"}">${m.toUpperCase()}</button>`
              )
              .join("")}
          </div>
        </section>

        <section class="card glass">
          <div class="card-header">
            <h2 class="card-title">
              <span class="card-title-icon">${icon("barChart", 18)}</span>
              <span>${escapeHtml(t("imputation.evalChart"))}</span>
              <span class="pill mono">${escapeHtml(selectedIndicator)} · ${metric.toUpperCase()}</span>
              <span class="info-hint" title="${escapeHtml(summary.description || t("imputation.evalTip"))}">${icon("info", 14)}</span>
            </h2>
          </div>
          <div id="imp-chart" class="chart-box-lg"></div>
        </section>

        <section class="card glass">
          <div class="card-header">
            <h2 class="card-title">
              <span class="card-title-icon">${icon("table", 18)}</span>
              <span>${escapeHtml(t("imputation.evalTable"))}</span>
            </h2>
          </div>
          ${
            sortedRows.length
              ? `
            <div class="table-wrap">
              <table class="data-table">
                <thead>
                  <tr>
                    <th scope="col">${escapeHtml(t("imputation.colGap"))}</th>
                    <th scope="col">${escapeHtml(t("imputation.colMethod"))}</th>
                    <th scope="col">${escapeHtml(t("imputation.colN"))}</th>
                    <th scope="col" class="mono">MAE</th>
                    <th scope="col" class="mono">RMSE</th>
                    <th scope="col" class="mono">NMAE</th>
                  </tr>
                </thead>
                <tbody>
                  ${sortedRows
                    .map((r) => {
                      const isChosen = r.method === chosenMethod;
                      return `
                        <tr>
                          <td class="mono">${escapeHtml(r.gap_weeks)}w</td>
                          <td>
                            <span class="pill mono ${isChosen ? "pill-river" : ""}">
                              ${isChosen ? icon("checkCircle", 12) : ""}
                              ${escapeHtml(r.method)}
                            </span>
                          </td>
                          <td class="mono">${escapeHtml(Number(r.n).toLocaleString())}</td>
                          <td class="mono">${escapeHtml(formatNumber(r.mae, 3))}</td>
                          <td class="mono">${escapeHtml(formatNumber(r.rmse, 3))}</td>
                          <td class="mono">${escapeHtml(formatNumber(r.nmae, 3))}</td>
                        </tr>
                      `;
                    })
                    .join("")}
                </tbody>
              </table>
            </div>`
              : renderEmptyState("barChart", t("common.noData"))
          }
        </section>
      </div>
    `;

    document.getElementById("imp-ind-chips")?.addEventListener("click", (e) => {
      const btn = e.target.closest("[data-ind]");
      if (!btn) return;
      selectedIndicator = btn.getAttribute("data-ind");
      render();
    });

    document.getElementById("imp-metric-chips")?.addEventListener("click", (e) => {
      const btn = e.target.closest("[data-metric]");
      if (!btn) return;
      metric = btn.getAttribute("data-metric");
      render();
    });

    renderChart(evalRows);
  }

  function renderChart(evalRows) {
    const el = document.getElementById("imp-chart");
    if (!el || typeof window.echarts === "undefined") return;
    chart = window.echarts.init(el);

    const theme = echartsThemeColors();
    const gapSet = [...new Set(evalRows.map((r) => r.gap_weeks))].sort((a, b) => a - b);
    const methodPalette = {
      locf: "#64748b",
      linear: theme.river,
      seasonal: "#0d9488",
    };

    chart.setOption({
      animationDuration: 280,
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow" },
        backgroundColor: theme.tooltipBg,
        borderColor: theme.tooltipBorder,
        textStyle: { color: theme.text },
      },
      legend: { top: 0, textStyle: { color: theme.text } },
      grid: { left: 48, right: 24, top: 38, bottom: 30 },
      xAxis: {
        type: "category",
        data: gapSet.map((g) => `${g}w`),
        axisLine: { lineStyle: { color: theme.split } },
        axisLabel: { color: theme.text, fontWeight: 600 },
      },
      yAxis: {
        type: "value",
        splitLine: { lineStyle: { color: theme.split } },
        axisLabel: { color: theme.muted, fontSize: 11 },
      },
      series: METHODS.map((m) => ({
        name: m,
        type: "bar",
        barMaxWidth: 26,
        itemStyle: { color: methodPalette[m] || theme.river, borderRadius: [6, 6, 0, 0] },
        data: gapSet.map((g) => {
          const match = evalRows.find((r) => r.gap_weeks === g && r.method === m);
          return match ? Number(match[metric].toFixed(4)) : null;
        }),
      })),
    });
  }

  await load();

  return {
    onResize() {
      chart?.resize();
    },
    onThemeOrLang: render,
    onContextChange: load,
    dispose() {
      if (chart) {
        chart.dispose();
        chart = null;
      }
    },
  };
}
