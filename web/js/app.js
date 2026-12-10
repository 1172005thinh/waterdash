import { getAlerts, getDataset, getHealth, getIndicators } from "./api.js";
import { hydrateIcons, icon } from "./icons.js";
import { applyStaticI18n, t } from "./i18n.js";
import { createRouter } from "./router.js";
import { getState, setPrefs, setRuntime, subscribe } from "./store.js";
import { alertRowHtml, escapeHtml, renderEmptyState, showToast } from "./ui.js";

const THEME_CYCLE = ["auto", "light", "dark"];

let drawerAlertFilter = "all";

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

function openAlertsDrawer() {
  const drawer = document.getElementById("alerts-drawer");
  const backdrop = document.getElementById("drawer-backdrop");
  const bellBtn = document.getElementById("alerts-bell-btn");
  if (!drawer || !backdrop) return;

  renderDrawerBody();
  drawer.classList.remove("hidden");
  backdrop.classList.remove("hidden");
  bellBtn?.setAttribute("aria-expanded", "true");
  document.getElementById("drawer-close-btn")?.focus();
}

function closeAlertsDrawer() {
  const drawer = document.getElementById("alerts-drawer");
  const backdrop = document.getElementById("drawer-backdrop");
  const bellBtn = document.getElementById("alerts-bell-btn");
  if (!drawer || !backdrop) return;

  drawer.classList.add("hidden");
  backdrop.classList.add("hidden");
  bellBtn?.setAttribute("aria-expanded", "false");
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
    const healthPill = document.getElementById("health-pill");
    if (health && health.status === "ok" && health.database === "ok") {
      healthDot?.classList.add("ok");
      healthDot?.classList.remove("error");
      healthPill?.setAttribute("title", t("header.healthOk"));
    } else {
      healthDot?.classList.add("error");
      healthDot?.classList.remove("ok");
      healthPill?.setAttribute("title", t("header.healthErr"));
    }

    if (dataset) {
      setRuntime({ dataset });
      const dateEl = document.getElementById("data-as-of-date");
      if (dateEl && dataset.data_end) dateEl.textContent = dataset.data_end;

      const citeEl = document.getElementById("footer-citation-text");
      if (citeEl && dataset.citation) citeEl.textContent = dataset.citation;

      const doiEl = document.getElementById("footer-doi-link");
      if (doiEl && dataset.url) doiEl.setAttribute("href", dataset.url);

      const licEl = document.getElementById("footer-license-pill");
      if (licEl && dataset.license_note) licEl.setAttribute("title", dataset.license_note);
    }

    if (indRes) {
      setRuntime({ indicators: indRes });
      const stdEl = document.getElementById("footer-standard-link");
      if (stdEl && indRes.standard?.url) {
        stdEl.setAttribute("href", indRes.standard.url);
        stdEl.setAttribute("title", indRes.standard.name || "GB 3838-2002");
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

  document.getElementById("alerts-bell-btn")?.addEventListener("click", openAlertsDrawer);
  document.getElementById("drawer-close-btn")?.addEventListener("click", closeAlertsDrawer);
  document.getElementById("drawer-backdrop")?.addEventListener("click", closeAlertsDrawer);

  document.getElementById("drawer-filters")?.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-alert-filter]");
    if (!btn) return;
    drawerAlertFilter = btn.getAttribute("data-alert-filter");
    document.querySelectorAll("#drawer-filters [data-alert-filter]").forEach((el) => {
      el.classList.toggle("active", el === btn);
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
    if (e.key === "Escape") {
      closeAlertsDrawer();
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
