import { icon } from "./icons.js";
import { t, formatClass } from "./i18n.js";
import { getResolvedTheme, getState } from "./store.js";

const ESC_MAP = {
  "&": "&amp;",
  "<": "&lt;",
  ">": "&gt;",
  '"': "&quot;",
  "'": "&#39;",
};

export function escapeHtml(str) {
  if (str === null || str === undefined) return "";
  return String(str).replace(/[&<>"']/g, (ch) => ESC_MAP[ch]);
}

export const CLASS_ORDER = ["I", "II", "III", "IV", "V", "worse_than_V", "unknown"];

const LIGHT_CLASS_COLORS = {
  I: "#0284c7",
  II: "#0d9488",
  III: "#16a34a",
  IV: "#d97706",
  V: "#ea580c",
  worse_than_V: "#dc2626",
  unknown: "#64748b",
};

const DARK_CLASS_COLORS = {
  I: "#38bdf8",
  II: "#2dd4bf",
  III: "#4ade80",
  IV: "#fbbf24",
  V: "#fb923c",
  worse_than_V: "#f87171",
  unknown: "#94a3b8",
};

export function classColor(cls) {
  const palette = getResolvedTheme() === "dark" ? DARK_CLASS_COLORS : LIGHT_CLASS_COLORS;
  return palette[cls || "unknown"] || palette.unknown;
}

export function classBadge(cls, estimated = false, { lg = false } = {}) {
  const key = cls || "unknown";
  const label = escapeHtml(formatClass(key));
  const estHtml = estimated
    ? `<span class="est-tag" title="${escapeHtml(t("common.estimatedTip"))}">${icon("sparkles", 11)}${escapeHtml(t("common.estimated"))}</span>`
    : "";
  return `<span class="class-badge class-${escapeHtml(key)}${lg ? " lg" : ""}">${label}${estHtml}</span>`;
}

function hexToRgba(hex, alpha) {
  if (!hex || !/^#[0-9a-fA-F]{6}$/.test(hex)) return `rgba(100, 116, 139, ${alpha})`;
  const r = parseInt(hex.slice(1, 3), 16);
  const g = parseInt(hex.slice(3, 5), 16);
  const b = parseInt(hex.slice(5, 7), 16);
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

export function evaluationColor(ev, fallbackClass = null) {
  if (ev && ev.standard === "gb3838") {
    return classColor(ev.level_code || fallbackClass);
  }
  if (ev && ev.color_hex) {
    return ev.color_hex;
  }
  return classColor(fallbackClass);
}

export function evaluationBadge(ev, { lg = false, fallbackClass = null, fallbackEst = false } = {}) {
  if (!ev || ev.standard === "gb3838") {
    return classBadge(ev?.level_code || fallbackClass, ev?.estimated ?? fallbackEst, { lg });
  }
  const lang = getState().lang || "en";
  if (!ev.level_code) {
    const tip = ev.note ? ` title="${escapeHtml(ev.note)}"` : "";
    return `<span class="class-badge class-unknown${lg ? " lg" : ""}"${tip}>—${ev.note ? ` ${icon("info", 11)}` : ""}</span>`;
  }
  const color = ev.color_hex || "#64748b";
  const bg = hexToRgba(color, getResolvedTheme() === "dark" ? 0.22 : 0.14);
  const scoreTxt = ev.score !== null && ev.score !== undefined ? `${Number(ev.score).toFixed(1)}` : "";
  const labelTxt = lang === "vi" ? ev.level_label_vi || ev.level_code : ev.level_label_en || ev.level_code;
  const partialTag = ev.partial ? `<span class="est-tag" title="${escapeHtml(ev.note || "Partial calculation")}">~</span>` : "";
  const estTag = ev.estimated
    ? `<span class="est-tag" title="${escapeHtml(t("common.estimatedTip"))}">${icon("sparkles", 11)}</span>`
    : "";
  const tip = ev.note ? ` title="${escapeHtml(ev.note)}"` : "";
  const textColor =
    color.toLowerCase() === "#ffff00" && getResolvedTheme() === "light" ? "#92400e" : color;
  return `<span class="class-badge${lg ? " lg" : ""}" style="color:${escapeHtml(textColor)};background:${escapeHtml(bg)};border:1px solid ${escapeHtml(hexToRgba(color, 0.4))}"${tip}>${scoreTxt ? `<span>${escapeHtml(scoreTxt)}</span><span>·</span>` : ""}<span>${escapeHtml(labelTxt)}</span>${partialTag}${estTag}</span>`;
}

export function formatBbox(bbox) {
  if (!bbox) return "";
  const fmt = (n) => Number(n).toFixed(2);
  return `${fmt(bbox.min_lon)}°E..${fmt(bbox.max_lon)}°E, ${fmt(bbox.min_lat)}°N..${fmt(bbox.max_lat)}°N`;
}

export function alertRowHtml(alert) {
  const isCrit = alert.severity === "critical";
  const sevIcon = isCrit ? "alertOctagon" : "alertTriangle";
  const ev = alert.evaluation;
  const isMulti = ev && ev.standard !== "gb3838";

  let prevHtml = "";
  if (isMulti && alert.previous_score !== null && alert.previous_score !== undefined) {
    prevHtml = `<span class="mono">${escapeHtml(Number(alert.previous_score).toFixed(1))} →</span>`;
  } else if (!isMulti && alert.previous_class) {
    prevHtml = `<span class="mono">${escapeHtml(formatClass(alert.previous_class))} →</span>`;
  }

  const reasonsHtml = (alert.reasons || [])
    .map((r) => {
      const label =
        r === "class_drop" || r === "quality_drop"
          ? t("alerts.drop")
          : r === "poor_quality"
          ? t("alerts.poorQuality")
          : t("alerts.worseThanIii");
      return `<span class="pill">${escapeHtml(label)}</span>`;
    })
    .join("");

  const badgeHtml = isMulti
    ? evaluationBadge(ev)
    : classBadge(alert.class, alert.class_estimated);

  return `
    <a class="alert-row" href="#/sites/${encodeURIComponent(alert.site_id)}">
      <div class="alert-left">
        <span class="alert-sev ${isCrit ? "critical" : "warning"}" title="${escapeHtml(t(`alerts.${alert.severity}`))}">
          ${icon(sevIcon, 16)}
        </span>
        <div class="alert-info">
          <div class="alert-site" title="${escapeHtml(alert.site_name)}">${escapeHtml(alert.site_name)}</div>
          <div class="alert-meta">
            <span class="mono">#${escapeHtml(alert.site_id)}</span>
            ${alert.deciding_indicator ? `<span>·</span><span class="mono">${escapeHtml(alert.deciding_indicator)}</span>` : ""}
            <span>·</span>
            <span class="mono">${escapeHtml(alert.date)}</span>
            ${reasonsHtml}
          </div>
        </div>
      </div>
      <div class="alert-right">
        ${prevHtml}
        ${badgeHtml}
      </div>
    </a>
  `;
}

export function renderEmptyState(iconName, message) {
  return `
    <div class="empty-state">
      ${icon(iconName, 28)}
      <div>${escapeHtml(message)}</div>
    </div>
  `;
}

export function renderErrorState(err, retryId = "retry-btn") {
  const code = err?.code ? `[${err.code}] ` : "";
  const msg = err?.message || "Failed to load data";
  return `
    <div class="card glass error-state">
      ${icon("alertOctagon", 30)}
      <div class="mono">${escapeHtml(code + msg)}</div>
      <button type="button" class="btn btn-primary btn-sm" id="${escapeHtml(retryId)}">
        ${icon("rotateCcw", 14)}
        <span>${escapeHtml(t("common.retry"))}</span>
      </button>
    </div>
  `;
}

export function renderSkeleton(count = 3) {
  return `<div class="stack-md">${Array.from({ length: count }, () => '<div class="skeleton"></div>').join("")}</div>`;
}

export function showToast(message, type = "info") {
  const container = document.getElementById("toast-container");
  if (!container) return;
  const el = document.createElement("div");
  el.className = "toast";
  const iconName = type === "error" ? "alertOctagon" : type === "warn" ? "alertTriangle" : "info";
  el.innerHTML = `${icon(iconName, 16)}<span>${escapeHtml(message)}</span>`;
  container.appendChild(el);
  setTimeout(() => {
    el.remove();
  }, 3600);
}

export function echartsThemeColors() {
  const style = getComputedStyle(document.documentElement);
  return {
    text: style.getPropertyValue("--text").trim() || "#0f2933",
    muted: style.getPropertyValue("--chart-axis").trim() || "#52707c",
    split: style.getPropertyValue("--chart-split").trim() || "rgba(31,111,128,0.12)",
    river: style.getPropertyValue("--river").trim() || "#1f6f80",
    warn: style.getPropertyValue("--warn").trim() || "#b45309",
    tooltipBg: style.getPropertyValue("--chart-tooltip-bg").trim() || "#ffffff",
    tooltipBorder: style.getPropertyValue("--chart-tooltip-border").trim() || "#cbd5e1",
  };
}
