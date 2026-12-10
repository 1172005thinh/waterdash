import { getAlerts, getDataset, getHealth, getIndicators } from "./api.js";
import { hydrateIcons, icon } from "./icons.js";
import { applyStaticI18n, t } from "./i18n.js";
import { createRouter } from "./router.js";
import { getState, setPrefs, setRuntime, subscribe } from "./store.js";
import { alertRowHtml, escapeHtml, renderEmptyState, showToast } from "./ui.js";

const THEME_CYCLE = ["auto", "light", "dark"];

let drawerAlertFilter = "all";
let lastDrawerOpener = null;
let lastHealthOk = null;

function safeHttpUrl(url) {
  return typeof url === "string" && /^https?:\/\//i.test(url.trim()) ? url.trim() : null;
}

function updateHealthSrAndTitle() {
  const healthPill = document.getElementById("health-pill");
  const healthSr = document.getElementById("health-sr");
  if (lastHealthOk === null) return;
  const label = lastHealthOk ? t("header.healthOk") : t("header.healthErr");
  healthPill?.setAttribute("title", label);
  if (healthSr) healthSr.textContent = label;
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

function updateHeaderTexts() {
  applyStaticI18n(document);
  updateThemeButton();
  updateLangButton();

  const asOfPill = document.getElementById("data-as-of-pill");
  if (asOfPill) asOfPill.setAttribute("title", t("header.asOfTip"));

  const licensePill = document.getElementById("footer-license-pill");
  if (licensePill) licensePill.setAttribute("title", t("footer.licenseTip"));

  const bellBtn = document.getElementById("alerts-bell-btn");
  if (bellBtn) {
    bellBtn.setAttribute("title", t("header.alerts"));
    bellBtn.setAttribute("aria-label", t("header.alerts"));
  }

  updateHealthSrAndTitle();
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
      : rows.filter((a) => (a.reasons || []).includes(drawerAlertFilter));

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

async function hydrateAppChrome() {
  try {
    const [health, dataset, indRes, alertsRes] = await Promise.all([
      getHealth().catch(() => null),
      getDataset().catch(() => null),
      getIndicators().catch(() => null),
      getAlerts({ limit: 200 }).catch(() => null),
    ]);

    const healthDot = document.getElementById("health-dot");
    if (health && health.status === "ok" && health.database === "ok") {
      lastHealthOk = true;
      healthDot?.classList.add("ok");
      healthDot?.classList.remove("error");
    } else {
      lastHealthOk = false;
      healthDot?.classList.add("error");
      healthDot?.classList.remove("ok");
    }
    updateHealthSrAndTitle();

    if (dataset) {
      setRuntime({ dataset });
      const dateEl = document.getElementById("data-as-of-date");
      if (dateEl && dataset.data_end) dateEl.textContent = dataset.data_end;

      const citeEl = document.getElementById("footer-citation-text");
      if (citeEl && dataset.citation) citeEl.textContent = dataset.citation;

      const doiEl = document.getElementById("footer-doi-link");
      const safeDatasetUrl = safeHttpUrl(dataset.url);
      if (doiEl && safeDatasetUrl) doiEl.setAttribute("href", safeDatasetUrl);

      const licEl = document.getElementById("footer-license-pill");
      if (licEl && dataset.license_note) licEl.setAttribute("title", dataset.license_note);
    }

    if (indRes) {
      setRuntime({ indicators: indRes });
      const stdEl = document.getElementById("footer-standard-link");
      const safeStdUrl = safeHttpUrl(indRes.standard?.url);
      if (stdEl && safeStdUrl) {
        stdEl.setAttribute("href", safeStdUrl);
        stdEl.setAttribute("title", indRes.standard.name || "GB 3838-2002");
      } else if (stdEl && indRes.standard?.name) {
        stdEl.setAttribute("title", indRes.standard.name);
      }
    }

    if (alertsRes) {
      setRuntime({ alerts: alertsRes });
      updateAlertsBadge(alertsRes);
    }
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
  const router = createRouter(viewContainer, { openAlertsDrawer });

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

  // Close drawer when clicking an alert link inside it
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

  router.start();
  hydrateAppChrome();
}

bootstrap();
