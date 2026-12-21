import {
  getAlerts,
  getConfig,
  getDataset,
  getDatasets,
  getHealth,
  getIndicators,
  getStandards,
} from "./api.js";
import { hydrateIcons, icon } from "./icons.js";
import { applyStaticI18n, t } from "./i18n.js";
import { createRouter } from "./router.js";
import {
  getActiveContext,
  getStandardSpec,
  getState,
  setPrefs,
  setRuntime,
  subscribe,
} from "./store.js";
import { alertRowHtml, renderEmptyState, showToast } from "./ui.js";

const THEME_CYCLE = ["auto", "light", "dark"];

let drawerAlertFilter = "all";
let lastDrawerOpener = null;

function safeHttpUrl(url) {
  return typeof url === "string" && /^https?:\/\//i.test(url.trim()) ? url.trim() : null;
}

function updateThemeButton() {
  const { theme } = getState();
  const iconWrap = document.getElementById("theme-icon");
  const btn = document.getElementById("theme-toggle-btn");
  const iconName = theme === "light" ? "sun" : theme === "dark" ? "moon" : "monitor";
  if (iconWrap) iconWrap.innerHTML = icon(iconName, 17);
  if (btn) {
    const label = t(`header.theme.${theme}`);
    btn.setAttribute("title", label);
    btn.setAttribute("aria-label", label);
  }
}

function updateLangButton() {
  const { lang } = getState();
  const label = document.getElementById("lang-label");
  if (label) label.textContent = lang.toUpperCase();
}

function updateContextPill() {
  const ctx = getActiveContext();
  const stdSpec = getStandardSpec(ctx.standard);
  const labelEl = document.getElementById("active-standard-label");
  if (labelEl) {
    const short =
      ctx.standard === "vn_wqi"
        ? "VN_WQI"
        : ctx.standard === "awqi"
        ? "AWQI"
        : "GB 3838";
    const defaultDs = getState().appConfig?.active_dataset_id || "vn-hcmc-2013-2024";
    labelEl.textContent =
      ctx.datasetId && ctx.datasetId !== defaultDs ? `${short} · ${ctx.datasetId}` : short;
  }
  const footerStd = document.getElementById("footer-standard-link");
  if (footerStd && stdSpec) {
    const safeUrl = safeHttpUrl(stdSpec.url);
    if (safeUrl) footerStd.setAttribute("href", safeUrl);
    footerStd.setAttribute("title", stdSpec.name);
    const firstSpan = footerStd.querySelector("span");
    if (firstSpan) firstSpan.textContent = stdSpec.short_name;
  }
}

function updateHeaderTexts() {
  applyStaticI18n(document);
  updateThemeButton();
  updateLangButton();
  updateContextPill();

  const asOfPill = document.getElementById("data-as-of-pill");
  if (asOfPill) asOfPill.setAttribute("title", t("header.asOfTip"));

  const licensePill = document.getElementById("footer-license-pill");
  if (licensePill) licensePill.setAttribute("title", t("footer.licenseTip"));

  const bellBtn = document.getElementById("alerts-bell-btn");
  if (bellBtn) {
    bellBtn.setAttribute("title", t("header.alerts"));
    bellBtn.setAttribute("aria-label", t("header.alerts"));
  }
}

function updateAlertsBadge(alertsRes) {
  const badge = document.getElementById("alerts-badge");
  const summaryPill = document.getElementById("drawer-summary-pill");
  const total = alertsRes?.meta?.total ?? 0;
  if (badge) {
    badge.textContent = total > 99 ? "99+" : String(total);
    badge.classList.toggle("hidden", total === 0);
  }
  if (summaryPill) {
    summaryPill.textContent = String(total);
  }
}

function renderDrawerBody() {
  const body = document.getElementById("drawer-body");
  if (!body) return;
  const alertsRes = getState().alerts;
  const rows = alertsRes?.data || [];
  const filtered =
    drawerAlertFilter === "all"
      ? rows
      : drawerAlertFilter === "worse_than_iii"
      ? rows.filter((a) =>
          (a.reasons || []).some((r) => r === "worse_than_iii" || r === "poor_quality")
        )
      : rows.filter((a) =>
          (a.reasons || []).some((r) => r === "class_drop" || r === "quality_drop")
        );

  body.innerHTML = filtered.length
    ? filtered.map(alertRowHtml).join("")
    : renderEmptyState("checkCircle", t("alerts.empty"));
}

function setBackgroundInert(isInert) {
  document.querySelectorAll("body > header, body > main, body > footer").forEach((el) => {
    el.inert = isInert;
    if (isInert) {
      el.setAttribute("aria-hidden", "true");
    } else {
      el.removeAttribute("aria-hidden");
    }
  });
}

function getDrawerFocusable(drawer) {
  const selector = [
    "a[href]",
    "button:not([disabled])",
    "input:not([disabled])",
    "select:not([disabled])",
    "textarea:not([disabled])",
    '[tabindex]:not([tabindex="-1"])',
  ].join(",");
  return [...drawer.querySelectorAll(selector)].filter(
    (el) => !el.hasAttribute("disabled") && el.getClientRects().length > 0
  );
}

function openAlertsDrawer(opener = null) {
  const drawer = document.getElementById("alerts-drawer");
  const backdrop = document.getElementById("drawer-backdrop");
  const bellBtn = document.getElementById("alerts-bell-btn");
  if (!drawer || !backdrop) return;

  if (drawer.classList.contains("hidden")) {
    lastDrawerOpener =
      opener instanceof HTMLElement
        ? opener
        : document.activeElement instanceof HTMLElement
        ? document.activeElement
        : null;
  }

  renderDrawerBody();
  drawer.classList.remove("hidden");
  backdrop.classList.remove("hidden");
  setBackgroundInert(true);
  bellBtn?.setAttribute("aria-expanded", "true");
  document.getElementById("drawer-close-btn")?.focus();
}

function closeAlertsDrawer() {
  const drawer = document.getElementById("alerts-drawer");
  const backdrop = document.getElementById("drawer-backdrop");
  const bellBtn = document.getElementById("alerts-bell-btn");
  if (!drawer || !backdrop || drawer.classList.contains("hidden")) return;

  drawer.classList.add("hidden");
  backdrop.classList.add("hidden");
  setBackgroundInert(false);
  bellBtn?.setAttribute("aria-expanded", "false");

  const target = lastDrawerOpener;
  lastDrawerOpener = null;
  if (target && target.isConnected) {
    target.focus();
  } else {
    bellBtn?.focus();
  }
}

async function refreshContextChrome() {
  try {
    const [dataset, alertsRes, datasetsRes] = await Promise.all([
      getDataset().catch(() => null),
      getAlerts({ limit: 200 }).catch(() => null),
      getDatasets().catch(() => null),
    ]);

    if (datasetsRes) {
      setRuntime({ datasets: datasetsRes.data || [] });
    }

    if (dataset) {
      setRuntime({ dataset });
      const dateEl = document.getElementById("data-as-of-date");
      if (dateEl && dataset.data_end) dateEl.textContent = dataset.data_end;

      const citeEl = document.getElementById("footer-citation-text");
      if (citeEl && dataset.citation) citeEl.textContent = dataset.citation;

      const doiEl = document.getElementById("footer-doi-link");
      const safeDatasetUrl = safeHttpUrl(dataset.url);
      if (doiEl) {
        if (safeDatasetUrl) {
          doiEl.setAttribute("href", safeDatasetUrl);
          doiEl.classList.remove("hidden");
        } else {
          doiEl.classList.add("hidden");
        }
      }
    }

    if (alertsRes) {
      setRuntime({ alerts: alertsRes });
      updateAlertsBadge(alertsRes);
    }
    updateContextPill();
  } catch (err) {
    showToast(err.message || "Refresh warning", "warn");
  }
}

async function hydrateAppChrome() {
  try {
    const [health, appConfig, standardsRes, indRes] = await Promise.all([
      getHealth().catch(() => null),
      getConfig().catch(() => null),
      getStandards().catch(() => null),
      getIndicators().catch(() => null),
    ]);

    if (!health || health.status !== "ok" || health.database !== "ok") {
      showToast("API / DB unavailable", "warn");
    }

    if (appConfig) {
      setRuntime({ appConfig });
    }
    if (standardsRes) {
      setRuntime({ standards: standardsRes.data || [] });
    }
    if (indRes) {
      setRuntime({ indicators: indRes });
    }

    await refreshContextChrome();
  } catch (err) {
    showToast(err.message || "Initialization warning", "warn");
  }
}

function bootstrap() {
  const brandIcon = document.getElementById("brand-icon");
  if (brandIcon) brandIcon.innerHTML = icon("droplet", 18);
  hydrateIcons(document);
  updateHeaderTexts();

  const viewContainer = document.getElementById("view");
  const router = createRouter(viewContainer, { openAlertsDrawer, refreshContextChrome });

  document.getElementById("theme-toggle-btn")?.addEventListener("click", () => {
    const current = getState().theme;
    const next = THEME_CYCLE[(THEME_CYCLE.indexOf(current) + 1) % THEME_CYCLE.length];
    setPrefs({ theme: next });
  });

  document.getElementById("lang-toggle-btn")?.addEventListener("click", () => {
    const next = getState().lang === "en" ? "vi" : "en";
    setPrefs({ lang: next });
  });

  const bellBtn = document.getElementById("alerts-bell-btn");
  bellBtn?.addEventListener("click", () => openAlertsDrawer(bellBtn));
  document.getElementById("drawer-close-btn")?.addEventListener("click", closeAlertsDrawer);
  document.getElementById("drawer-backdrop")?.addEventListener("click", closeAlertsDrawer);

  document.getElementById("drawer-filters")?.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-alert-filter]");
    if (!btn) return;
    drawerAlertFilter = btn.getAttribute("data-alert-filter");
    document.querySelectorAll("#drawer-filters [data-alert-filter]").forEach((el) => {
      const isActive = el === btn;
      el.classList.toggle("active", isActive);
      el.setAttribute("aria-pressed", String(isActive));
    });
    renderDrawerBody();
  });

  document.getElementById("drawer-body")?.addEventListener("click", (e) => {
    if (e.target.closest("a.alert-row")) {
      closeAlertsDrawer();
    }
  });

  document.addEventListener("keydown", (e) => {
    const drawer = document.getElementById("alerts-drawer");
    if (!drawer || drawer.classList.contains("hidden")) return;

    if (e.key === "Escape") {
      e.preventDefault();
      closeAlertsDrawer();
      return;
    }

    if (e.key === "Tab") {
      const focusables = getDrawerFocusable(drawer);
      if (!focusables.length) {
        e.preventDefault();
        return;
      }
      const first = focusables[0];
      const last = focusables[focusables.length - 1];
      if (e.shiftKey) {
        if (document.activeElement === first || !drawer.contains(document.activeElement)) {
          e.preventDefault();
          last.focus();
        }
      } else if (document.activeElement === last || !drawer.contains(document.activeElement)) {
        e.preventDefault();
        first.focus();
      }
    }
  });

  subscribe((st, event) => {
    if (event.type === "runtime" && event.patch?.alerts) {
      updateAlertsBadge(event.patch.alerts);
      if (!document.getElementById("alerts-drawer")?.classList.contains("hidden")) {
        renderDrawerBody();
      }
    }
    if (event.type === "context") {
      updateContextPill();
      refreshContextChrome();
      const handle = router.getHandle();
      if (handle?.onContextChange) {
        handle.onContextChange(st);
      }
    }
    if (event.type === "prefs" || event.type === "theme-resolved") {
      updateHeaderTexts();
      const handle = router.getHandle();
      if (handle?.onThemeOrLang) {
        handle.onThemeOrLang(st);
      }
    }
  });

  let resizeTimer = null;
  window.addEventListener("resize", () => {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(() => {
      router.getHandle()?.onResize?.();
    }, 120);
  });

  hydrateAppChrome().finally(() => {
    router.start();
  });
}

bootstrap();
