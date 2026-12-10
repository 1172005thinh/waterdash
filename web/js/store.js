/**
 * Reactive state store backed by localStorage for user preferences.
 */

const STORAGE_KEY = "waterdash.prefs.v1";

const DEFAULT_PREFS = {
  theme: "auto", // 'auto' | 'light' | 'dark'
  lang: "en", // 'en' | 'vi'
  defaultIndicator: "CODMn", // 'CODMn' | 'NH4N' | 'DO' | 'pH'
  includeImputed: true,
};

function loadPrefs() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return { ...DEFAULT_PREFS };
    const parsed = JSON.parse(raw);
    return {
      theme: ["auto", "light", "dark"].includes(parsed.theme) ? parsed.theme : DEFAULT_PREFS.theme,
      lang: ["en", "vi"].includes(parsed.lang) ? parsed.lang : DEFAULT_PREFS.lang,
      defaultIndicator: ["CODMn", "NH4N", "DO", "pH"].includes(parsed.defaultIndicator)
        ? parsed.defaultIndicator
        : DEFAULT_PREFS.defaultIndicator,
      includeImputed:
        typeof parsed.includeImputed === "boolean"
          ? parsed.includeImputed
          : DEFAULT_PREFS.includeImputed,
    };
  } catch {
    return { ...DEFAULT_PREFS };
  }
}

function savePrefs(prefs) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(prefs));
  } catch {
    // Ignore storage quota errors in restricted browsers.
  }
}

const initialPrefs = loadPrefs();

const state = {
  ...initialPrefs,
  bbox: null, // { min_lon, min_lat, max_lon, max_lat } | null
  dataset: null,
  indicators: null,
  health: null,
  alerts: null,
};

const listeners = new Set();
const mediaQuery = window.matchMedia
  ? window.matchMedia("(prefers-color-scheme: dark)")
  : null;

export function getResolvedTheme() {
  if (state.theme === "light" || state.theme === "dark") {
    return state.theme;
  }
  return mediaQuery && mediaQuery.matches ? "dark" : "light";
}

export function applyTheme() {
  const resolved = getResolvedTheme();
  document.documentElement.setAttribute("data-theme", resolved);
  const metaTheme = document.querySelector('meta[name="theme-color"]');
  if (metaTheme) {
    metaTheme.setAttribute("content", resolved === "dark" ? "#09161b" : "#1f6f80");
  }
}

export function getState() {
  return state;
}

export function setPrefs(patch) {
  let changed = false;
  for (const key of ["theme", "lang", "defaultIndicator", "includeImputed"]) {
    if (key in patch && state[key] !== patch[key]) {
      state[key] = patch[key];
      changed = true;
    }
  }
  if (!changed) return;
  savePrefs({
    theme: state.theme,
    lang: state.lang,
    defaultIndicator: state.defaultIndicator,
    includeImputed: state.includeImputed,
  });
  if ("theme" in patch) applyTheme();
  if ("lang" in patch) {
    document.documentElement.setAttribute("lang", state.lang);
  }
  notify({ type: "prefs", patch });
}

export function setBbox(bbox) {
  state.bbox = bbox;
  notify({ type: "bbox", bbox });
}

export function setRuntime(patch) {
  Object.assign(state, patch);
  notify({ type: "runtime", patch });
}

export function subscribe(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

function notify(event) {
  for (const fn of listeners) {
    try {
      fn(state, event);
    } catch (err) {
      console.error("Store listener error:", err);
    }
  }
}

if (mediaQuery && mediaQuery.addEventListener) {
  mediaQuery.addEventListener("change", () => {
    if (state.theme === "auto") {
      applyTheme();
      notify({ type: "theme-resolved", theme: getResolvedTheme() });
    }
  });
}

applyTheme();
document.documentElement.setAttribute("lang", state.lang);
