import { mountOverview } from "./views/overview.js";
import { mountSites } from "./views/sites.js";
import { mountSiteDetail } from "./views/siteDetail.js";
import { mountImputation } from "./views/imputation.js";
import { mountSettings } from "./views/settings.js";
import { mountAdmin } from "./views/admin.js";
import { mountAbout } from "./views/about.js";

export function parseRoute(hash) {
  const clean = (hash || "#/overview").replace(/^#/, "");
  const parts = clean.split("/").filter(Boolean);
  if (!parts.length || parts[0] === "overview") {
    return { name: "overview", nav: "overview", params: {} };
  }
  if (parts[0] === "sites" && parts[1]) {
    let siteId = parts[1];
    try {
      siteId = decodeURIComponent(parts[1]);
    } catch {
      // Keep raw segment if malformed percent-encoding appears in hash.
    }
    return { name: "siteDetail", nav: "sites", params: { siteId } };
  }
  if (parts[0] === "sites") {
    return { name: "sites", nav: "sites", params: {} };
  }
  if (parts[0] === "imputation") {
    return { name: "imputation", nav: "imputation", params: {} };
  }
  if (parts[0] === "settings") {
    return { name: "settings", nav: "settings", params: {} };
  }
  if (parts[0] === "admin") {
    return { name: "admin", nav: "admin", params: {} };
  }
  if (parts[0] === "about") {
    return { name: "about", nav: null, params: {} };
  }
  return { name: "overview", nav: "overview", params: {} };
}

export function createRouter(viewContainer, { openAlertsDrawer, refreshContextChrome }) {
  let currentHandle = null;
  let currentAbort = null;
  let currentCtx = null;
  let isInitialNavigation = true;

  async function navigate() {
    const shouldFocusView = !isInitialNavigation;
    isInitialNavigation = false;
    const route = parseRoute(window.location.hash);

    document.querySelectorAll(".nav-tab[data-route]").forEach((el) => {
      const isActive = el.getAttribute("data-route") === route.nav;
      el.classList.toggle("active", isActive);
      if (isActive) {
        el.setAttribute("aria-current", "page");
      } else {
        el.removeAttribute("aria-current");
      }
    });

    if (currentAbort) currentAbort.abort();
    if (currentCtx) currentCtx.disposed = true;
    if (currentHandle?.dispose) {
      try {
        currentHandle.dispose();
      } catch (err) {
        console.error("View dispose error:", err);
      }
    }
    currentHandle = null;

    currentAbort = new AbortController();
    const ctx = {
      signal: currentAbort.signal,
      disposed: false,
      openAlertsDrawer,
      refreshContextChrome,
    };
    currentCtx = ctx;

    if (route.name === "overview") {
      currentHandle = await mountOverview(viewContainer, ctx);
    } else if (route.name === "sites") {
      currentHandle = await mountSites(viewContainer, ctx);
    } else if (route.name === "siteDetail") {
      currentHandle = await mountSiteDetail(viewContainer, ctx, route.params.siteId);
    } else if (route.name === "imputation") {
      currentHandle = await mountImputation(viewContainer, ctx);
    } else if (route.name === "settings") {
      currentHandle = await mountSettings(viewContainer, ctx);
    } else if (route.name === "admin") {
      currentHandle = await mountAdmin(viewContainer, ctx);
    } else if (route.name === "about") {
      currentHandle = await mountAbout(viewContainer, ctx);
    }

    if (shouldFocusView) {
      viewContainer.focus({ preventScroll: true });
    }
  }

  function start() {
    window.addEventListener("hashchange", navigate);
    if (!window.location.hash) {
      window.location.hash = "#/overview";
    } else {
      navigate();
    }
  }

  return {
    start,
    getHandle: () => currentHandle,
  };
}
