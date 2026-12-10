import { getOverview, getSites, getAlerts } from "../api.js";
import { icon } from "../icons.js";
import { t, formatClass } from "../i18n.js";
import { getState, setBbox, setRuntime } from "../store.js";
import {
  CLASS_ORDER,
  alertRowHtml,
  classBadge,
  classColor,
  echartsThemeColors,
  escapeHtml,
  formatBbox,
  renderEmptyState,
  renderErrorState,
  renderSkeleton,
  showToast,
} from "../ui.js";

const CHINA_CENTER = [35.5, 105.0];
const CHINA_ZOOM = 4;

export async function mountOverview(container, ctx) {
  let map = null;
  let markersLayer = null;
  let bboxLayer = null;
  let distChart = null;
  let selecting = false;
  let dragStart = null;
  let draftRect = null;
  let cachedOverview = null;
  let cachedSites = [];

  container.innerHTML = renderSkeleton(3);

  async function loadAndRender() {
    const { bbox } = getState();
    try {
      const [overview, sitesRes, alertsRes] = await Promise.all([
        getOverview(bbox, { signal: ctx.signal }),
        getSites({ bbox, page: 1, per_page: 500 }, { signal: ctx.signal }),
        getAlerts({ bbox, limit: 200 }, { signal: ctx.signal }),
      ]);
      if (ctx.disposed) return;

      cachedOverview = overview;
      cachedSites = sitesRes.data || [];
      setRuntime({ alerts: alertsRes });

      renderShell(overview, alertsRes);
      initMap(cachedSites, bbox);
      renderDistChart(overview);
    } catch (err) {
      if (err.name === "AbortError" || ctx.disposed) return;
      container.innerHTML = renderErrorState(err, "overview-retry-btn");
      document.getElementById("overview-retry-btn")?.addEventListener("click", loadAndRender);
    }
  }

  function renderShell(overview, alertsRes) {
    const { bbox } = getState();
    const pct =
      overview.pct_class_iii_or_better === null || overview.pct_class_iii_or_better === undefined
        ? "—"
        : `${Number(overview.pct_class_iii_or_better).toFixed(1)}%`;
    const alertTotal = alertsRes?.meta?.total ?? 0;
    const alertCrit = alertsRes?.meta?.critical ?? 0;
    const topAlerts = (alertsRes?.data || []).slice(0, 6);

    const legendHtml = CLASS_ORDER.map((cls) => {
      const label = formatClass(cls);
      return `<span class="legend-item"><span class="legend-dot" style="background:${classColor(cls)}"></span>${escapeHtml(label)}</span>`;
    }).join("");

    container.innerHTML = `
      <div class="stack-lg">
        <section class="kpi-grid" aria-label="Summary metrics">
          <div class="kpi-card glass">
            <div class="kpi-icon-wrap">${icon("mapPin", 22)}</div>
            <div class="kpi-body">
              <div class="kpi-value">${escapeHtml(overview.total_sites)}</div>
              <div class="kpi-label">
                <span>${escapeHtml(t("kpi.totalSites"))}</span>
              </div>
            </div>
          </div>

          <div class="kpi-card glass" title="${escapeHtml(t("kpi.activeTip"))}">
            <div class="kpi-icon-wrap ok">${icon("activity", 22)}</div>
            <div class="kpi-body">
              <div class="kpi-value">${escapeHtml(overview.active_sites)}</div>
              <div class="kpi-label">
                <span>${escapeHtml(t("kpi.active"))}</span>
                <span class="kpi-sub">${escapeHtml(t("kpi.inactiveShort", { n: overview.inactive_sites }))}</span>
              </div>
            </div>
          </div>

          <div class="kpi-card glass" title="${escapeHtml(t("kpi.classIiiTip"))}">
            <div class="kpi-icon-wrap">${icon("shieldCheck", 22)}</div>
            <div class="kpi-body">
              <div class="kpi-value">${escapeHtml(pct)}</div>
              <div class="kpi-label">
                <span>${escapeHtml(t("kpi.classIii"))}</span>
              </div>
            </div>
          </div>

          <button type="button" id="kpi-alerts-card" class="glass kpi-card kpi-card--btn" aria-controls="alerts-drawer" title="${escapeHtml(t("kpi.alertsTip"))}">
            <div class="kpi-icon-wrap ${alertCrit > 0 ? "danger" : "warn"}">${icon("alertTriangle", 22)}</div>
            <div class="kpi-body">
              <div class="kpi-value">${escapeHtml(alertTotal)}</div>
              <div class="kpi-label">
                <span>${escapeHtml(t("kpi.alerts"))}</span>
                <span class="kpi-sub">${escapeHtml(t("kpi.criticalShort", { n: alertCrit }))}</span>
              </div>
            </div>
          </button>
        </section>

        <section class="overview-grid">
          <article class="card glass map-card">
            <div class="card-header">
              <h2 class="card-title">
                <span class="card-title-icon">${icon("map", 18)}</span>
                <span>${escapeHtml(t("overview.siteMap"))}</span>
              </h2>
              <div class="chip-group">
                ${
                  bbox
                    ? `<span class="pill pill-river mono" id="bbox-pill">${icon("crop", 12)} ${escapeHtml(formatBbox(bbox))}</span>`
                    : ""
                }
                <button
                  type="button"
                  id="bbox-select-btn"
                  class="btn btn-sm ${selecting ? "btn-primary" : ""}"
                  aria-pressed="${selecting ? "true" : "false"}"
                  title="${escapeHtml(t("overview.drawingTip"))}"
                >
                  ${icon("crop", 14)}
                  <span>${escapeHtml(t("overview.selectArea"))}</span>
                </button>
                ${
                  bbox
                    ? `<button type="button" id="bbox-reset-btn" class="btn btn-sm">
                        ${icon("rotateCcw", 14)}
                        <span>${escapeHtml(t("common.reset"))}</span>
                      </button>`
                    : ""
                }
              </div>
            </div>

            <div class="map-wrap">
              <div id="overview-map" class="map-canvas"></div>
            </div>

            <div class="map-legend">
              ${legendHtml}
              <span class="legend-item">
                <span class="legend-dot inactive"></span>
                ${escapeHtml(t("common.inactive"))}
              </span>
            </div>
          </article>

          <div class="stack-md">
            <article class="card glass">
              <div class="card-header">
                <h2 class="card-title">
                  <span class="card-title-icon">${icon("barChart", 18)}</span>
                  <span>${escapeHtml(t("overview.classDist"))}</span>
                  <span class="info-hint" title="${escapeHtml(t("overview.classDistTip"))}">${icon("info", 14)}</span>
                </h2>
                <span class="pill mono">${escapeHtml(overview.as_of || "")}</span>
              </div>
              <div id="overview-dist-chart" class="chart-box"></div>
            </article>

            <article class="card glass">
              <div class="card-header">
                <h2 class="card-title">
                  <span class="card-title-icon">${icon("bell", 18)}</span>
                  <span>${escapeHtml(t("overview.topAlerts"))}</span>
                </h2>
                <button type="button" class="btn btn-sm" id="overview-all-alerts-btn">
                  <span>${escapeHtml(t("overview.viewAll"))}</span>
                  ${icon("arrowRight", 14)}
                </button>
              </div>
              <div class="alert-list">
                ${
                  topAlerts.length
                    ? topAlerts.map(alertRowHtml).join("")
                    : renderEmptyState("checkCircle", t("overview.noAlerts"))
                }
              </div>
            </article>
          </div>
        </section>
      </div>
    `;

    const kpiAlerts = document.getElementById("kpi-alerts-card");
    kpiAlerts?.addEventListener("click", () => ctx.openAlertsDrawer(kpiAlerts));
    const allAlertsBtn = document.getElementById("overview-all-alerts-btn");
    allAlertsBtn?.addEventListener("click", () => ctx.openAlertsDrawer(allAlertsBtn));

    document.getElementById("bbox-select-btn")?.addEventListener("click", () => {
      selecting = !selecting;
      updateSelectMode();
    });

    document.getElementById("bbox-reset-btn")?.addEventListener("click", () => {
      selecting = false;
      setBbox(null);
      loadAndRender();
    });
  }

  function updateSelectMode() {
    const mapEl = document.getElementById("overview-map");
    const btn = document.getElementById("bbox-select-btn");
    if (btn) {
      btn.classList.toggle("btn-primary", selecting);
      btn.setAttribute("aria-pressed", String(selecting));
    }
    if (mapEl) {
      mapEl.classList.toggle("selecting", selecting);
    }
    if (map) {
      if (selecting) {
        map.dragging.disable();
        showToast(t("overview.drawingTip"));
      } else {
        map.dragging.enable();
      }
    }
  }

  function initMap(sites, bbox) {
    if (map) {
      map.remove();
      map = null;
    }
    const mapEl = document.getElementById("overview-map");
    if (!mapEl || typeof window.L === "undefined") return;

    map = window.L.map(mapEl, {
      center: CHINA_CENTER,
      zoom: CHINA_ZOOM,
      zoomControl: true,
    });

    window.L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 18,
    }).addTo(map);

    markersLayer = window.L.layerGroup().addTo(map);
    bboxLayer = window.L.layerGroup().addTo(map);

    const bounds = [];
    for (const site of sites) {
      if (site.latitude == null || site.longitude == null) continue;
      const color = classColor(site.latest_class);
      const isActive = Boolean(site.is_active);
      const marker = window.L.circleMarker([site.latitude, site.longitude], {
        radius: isActive ? 7 : 6,
        color,
        weight: isActive ? 1.75 : 1.75,
        dashArray: isActive ? null : "3 3",
        fillColor: color,
        fillOpacity: isActive ? 0.86 : 0.32,
      });

      const popupHtml = `
        <div class="map-popup">
          <div class="map-popup-title">${escapeHtml(site.name)}</div>
          <div class="map-popup-meta">
            <span class="mono">#${escapeHtml(site.site_id)}</span>
            ${classBadge(site.latest_class, site.latest_class_estimated)}
          </div>
          <div class="map-popup-meta">
            <span>${escapeHtml(t("overview.deciding"))}: <strong class="mono">${escapeHtml(site.latest_deciding_indicator || "—")}</strong></span>
            <span>·</span>
            <span class="mono">${escapeHtml(site.last_date)}</span>
          </div>
          <a class="btn btn-primary btn-sm" href="#/sites/${encodeURIComponent(site.site_id)}">
            <span>${escapeHtml(t("overview.siteDetailBtn"))}</span>
            ${icon("arrowRight", 13)}
          </a>
        </div>
      `;
      marker.bindPopup(popupHtml);
      marker.addTo(markersLayer);
      bounds.push([site.latitude, site.longitude]);
    }

    if (bbox) {
      const rectBounds = [
        [bbox.min_lat, bbox.min_lon],
        [bbox.max_lat, bbox.max_lon],
      ];
      window.L.rectangle(rectBounds, {
        color: "#1f6f80",
        weight: 2,
        dashArray: "5 4",
        fillOpacity: 0.08,
        interactive: false,
      }).addTo(bboxLayer);
      map.fitBounds(rectBounds, { padding: [24, 24] });
    } else if (bounds.length > 0) {
      map.fitBounds(bounds, { padding: [24, 24], maxZoom: 6 });
    }

    // Drag-to-select bounding box
    map.on("mousedown", (e) => {
      if (!selecting) return;
      dragStart = e.latlng;
      if (draftRect) {
        draftRect.remove();
        draftRect = null;
      }
    });

    map.on("mousemove", (e) => {
      if (!selecting || !dragStart) return;
      const b = window.L.latLngBounds(dragStart, e.latlng);
      if (!draftRect) {
        draftRect = window.L.rectangle(b, {
          color: "#1f6f80",
          weight: 2,
          dashArray: "4 4",
          fillOpacity: 0.14,
          interactive: false,
        }).addTo(map);
      } else {
        draftRect.setBounds(b);
      }
    });

    map.on("mouseup", (e) => {
      if (!selecting || !dragStart) return;
      const b = window.L.latLngBounds(dragStart, e.latlng);
      dragStart = null;
      selecting = false;
      updateSelectMode();

      const minLon = Number(b.getWest().toFixed(4));
      const minLat = Number(b.getSouth().toFixed(4));
      const maxLon = Number(b.getEast().toFixed(4));
      const maxLat = Number(b.getNorth().toFixed(4));

      // Ignore tiny accidental clicks
      if (Math.abs(maxLon - minLon) < 0.05 || Math.abs(maxLat - minLat) < 0.05) {
        if (draftRect) {
          draftRect.remove();
          draftRect = null;
        }
        return;
      }

      setBbox({ min_lon: minLon, min_lat: minLat, max_lon: maxLon, max_lat: maxLat });
      loadAndRender();
    });

    updateSelectMode();
  }

  function renderDistChart(overview) {
    const el = document.getElementById("overview-dist-chart");
    if (!el || typeof window.echarts === "undefined") return;
    if (distChart) distChart.dispose();
    distChart = window.echarts.init(el);

    const theme = echartsThemeColors();
    const counts = overview.class_counts || {};
    const ordered = [...CLASS_ORDER].reverse();

    distChart.setOption({
      animationDuration: 300,
      grid: { left: 46, right: 32, top: 8, bottom: 18 },
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow" },
        backgroundColor: theme.tooltipBg,
        borderColor: theme.tooltipBorder,
        textStyle: { color: theme.text },
      },
      xAxis: {
        type: "value",
        splitLine: { lineStyle: { color: theme.split } },
        axisLabel: { color: theme.muted, fontSize: 11 },
      },
      yAxis: {
        type: "category",
        data: ordered.map((c) => formatClass(c)),
        axisLine: { lineStyle: { color: theme.split } },
        axisLabel: { color: theme.text, fontWeight: 600, fontSize: 12 },
      },
      series: [
        {
          type: "bar",
          barMaxWidth: 18,
          data: ordered.map((cls) => ({
            value: counts[cls] ?? 0,
            itemStyle: {
              color: classColor(cls),
              borderRadius: [0, 6, 6, 0],
            },
          })),
          label: {
            show: true,
            position: "right",
            color: theme.text,
            fontFamily: "JetBrains Mono, monospace",
            fontSize: 11,
          },
        },
      ],
    });
  }

  function onThemeOrLang() {
    if (cachedOverview) {
      const alertsRes = getState().alerts;
      renderShell(cachedOverview, alertsRes);
      initMap(cachedSites, getState().bbox);
      renderDistChart(cachedOverview);
    }
  }

  function onResize() {
    distChart?.resize();
    map?.invalidateSize();
  }

  await loadAndRender();

  return {
    onResize,
    onThemeOrLang,
    dispose() {
      if (distChart) {
        distChart.dispose();
        distChart = null;
      }
      if (map) {
        map.remove();
        map = null;
      }
    },
  };
}
