import { getOverview, getSites, getAlerts } from "../api.js";
import { icon } from "../icons.js";
import { t, formatClass } from "../i18n.js";
import { getActiveContext, getStandardSpec, getState, setBbox, setRuntime } from "../store.js";
import {
  CLASS_ORDER,
  alertRowHtml,
  classColor,
  echartsThemeColors,
  escapeHtml,
  evaluationBadge,
  evaluationColor,
  formatBbox,
  renderEmptyState,
  renderErrorState,
  renderSkeleton,
  showToast,
} from "../ui.js";

const DEFAULT_CENTER = [10.98, 106.68];
const DEFAULT_ZOOM = 10;

function getActiveLevels(standardId) {
  const spec = getStandardSpec(standardId);
  const lang = getState().lang || "en";
  if (spec && Array.isArray(spec.levels) && spec.levels.length) {
    return [
      ...spec.levels.map((lvl) => ({
        code: lvl.code,
        label: lang === "vi" ? lvl.label_vi : lvl.label_en,
        color: standardId === "gb3838" ? classColor(lvl.code) : lvl.color_hex,
      })),
      { code: "unknown", label: formatClass("unknown"), color: classColor("unknown") },
    ];
  }
  return CLASS_ORDER.map((c) => ({
    code: c,
    label: formatClass(c),
    color: classColor(c),
  }));
}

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
    const activeCtx = getActiveContext();
    const stdId = overview.standard || activeCtx.standard || "gb3838";
    const stdSpec = getStandardSpec(stdId);
    const levels = getActiveLevels(stdId);

    const pctRaw =
      stdId === "gb3838" ? overview.pct_class_iii_or_better : overview.pct_acceptable;
    const pct =
      pctRaw === null || pctRaw === undefined ? "—" : `${Number(pctRaw).toFixed(1)}%`;
    const pctLabel = stdId === "gb3838" ? t("kpi.classIii") : t("kpi.acceptable");
    const pctTip = stdId === "gb3838" ? t("kpi.classIiiTip") : t("kpi.acceptableTip");

    const alertTotal = alertsRes?.meta?.total ?? 0;
    const alertCrit = alertsRes?.meta?.critical ?? 0;
    const topAlerts = (alertsRes?.data || []).slice(0, 6);

    const legendHtml = levels
      .map(
        (lvl) =>
          `<span class="legend-item"><span class="legend-dot" style="background:${escapeHtml(lvl.color)}"></span>${escapeHtml(lvl.label)}</span>`
      )
      .join("");

    container.innerHTML = `
      <div class="stack-lg">
        <section class="kpi-grid" aria-label="Summary metrics">
          <div class="kpi-card glass">
            <div class="kpi-icon-wrap">${icon("mapPin", 22)}</div>
            <div class="kpi-body">
              <div class="kpi-value">${escapeHtml(overview.total_sites)}</div>
              <div class="kpi-label">
                <span>${escapeHtml(t("kpi.totalSites"))}</span>
                <span class="kpi-sub mono">${escapeHtml(overview.dataset_id || activeCtx.datasetId)}</span>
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

          <div class="kpi-card glass" title="${escapeHtml(pctTip)}">
            <div class="kpi-icon-wrap">${icon("shieldCheck", 22)}</div>
            <div class="kpi-body">
              <div class="kpi-value">${escapeHtml(pct)}</div>
              <div class="kpi-label">
                <span>${escapeHtml(pctLabel)}</span>
                <span class="kpi-sub mono">${escapeHtml(stdSpec?.short_name || stdId)}</span>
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
                  <span class="pill mono">${escapeHtml(stdSpec?.short_name || stdId)}</span>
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
      center: DEFAULT_CENTER,
      zoom: DEFAULT_ZOOM,
      zoomControl: true,
    });

    // Esri World Topo Map: crisp river network & Vietnamese place names without disputed OSM labels.
    window.L.tileLayer(
      "https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{z}/{y}/{x}",
      {
        attribution: "Tiles &copy; Esri",
        maxZoom: 18,
      }
    ).addTo(map);

    // Standardized Vietnam East Sea & archipelago labels (Hoang Sa & Truong Sa).
    const isVi = (getState().lang || "en") === "vi";
    const seaLabels = [
      {
        coords: [16.5, 112.0],
        text: isVi ? "Quần đảo Hoàng Sa<br><span>(Việt Nam)</span>" : "Hoang Sa Islands<br><span>(Vietnam)</span>",
        cls: "map-geo-label map-geo-island",
      },
      {
        coords: [10.0, 114.2],
        text: isVi ? "Quần đảo Trường Sa<br><span>(Việt Nam)</span>" : "Truong Sa Islands<br><span>(Vietnam)</span>",
        cls: "map-geo-label map-geo-island",
      },
      {
        coords: [13.4, 113.4],
        text: isVi ? "Biển Đông" : "East Sea",
        cls: "map-geo-label map-geo-sea",
      },
    ];
    const geoLabelsLayer = window.L.layerGroup().addTo(map);
    for (const item of seaLabels) {
      window.L.marker(item.coords, {
        interactive: false,
        keyboard: false,
        icon: window.L.divIcon({
          className: item.cls,
          html: item.text,
          iconSize: [160, 32],
          iconAnchor: [80, 16],
        }),
      }).addTo(geoLabelsLayer);
    }

    markersLayer = window.L.layerGroup().addTo(map);
    bboxLayer = window.L.layerGroup().addTo(map);

    const bounds = [];
    for (const site of sites) {
      if (site.latitude == null || site.longitude == null) continue;
      const ev = site.latest_evaluation;
      const color = evaluationColor(ev, site.latest_class);
      const isActive = Boolean(site.is_active);
      const marker = window.L.circleMarker([site.latitude, site.longitude], {
        radius: isActive ? 7 : 6,
        color,
        weight: 1.75,
        dashArray: isActive ? null : "3 3",
        fillColor: color,
        fillOpacity: isActive ? 0.86 : 0.32,
      });

      const deciding = ev?.deciding_indicator || site.latest_deciding_indicator || "—";
      const popupHtml = `
        <div class="map-popup">
          <div class="map-popup-title">${escapeHtml(site.name)}</div>
          <div class="map-popup-meta">
            <span class="mono">#${escapeHtml(site.site_id)}</span>
            ${evaluationBadge(ev, { fallbackClass: site.latest_class, fallbackEst: site.latest_class_estimated })}
          </div>
          <div class="map-popup-meta">
            <span>${escapeHtml(t("overview.deciding"))}: <strong class="mono">${escapeHtml(deciding)}</strong></span>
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
      map.fitBounds(bounds, { padding: [28, 28], maxZoom: 12 });
    }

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
    const stdId = overview.standard || getActiveContext().standard || "gb3838";
    const counts =
      overview.level_counts && Object.keys(overview.level_counts).length
        ? overview.level_counts
        : overview.class_counts || {};
    const ordered = [...getActiveLevels(stdId)].reverse();

    distChart.setOption({
      animationDuration: 300,
      grid: { left: 92, right: 32, top: 8, bottom: 18 },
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
        data: ordered.map((lvl) => lvl.label),
        axisLine: { lineStyle: { color: theme.split } },
        axisLabel: { color: theme.text, fontWeight: 600, fontSize: 11 },
      },
      series: [
        {
          type: "bar",
          barMaxWidth: 18,
          data: ordered.map((lvl) => ({
            value: counts[lvl.code] ?? 0,
            itemStyle: {
              color: lvl.color,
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

  function onContextChange() {
    loadAndRender();
  }

  function onResize() {
    distChart?.resize();
    map?.invalidateSize();
  }

  await loadAndRender();

  return {
    onResize,
    onThemeOrLang,
    onContextChange,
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
