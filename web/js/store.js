/**
 * Reactive state store backed by localStorage for user preferences
 * and sessionStorage for temporary Admin authentication tokens.
 */

const STORAGE_KEY = "waterdash.prefs.v2";
const ADMIN_TOKEN_KEY = "waterdash.admin.token";

const DEFAULT_PREFS = {
  theme: "auto", // 'auto' | 'light' | 'dark'
  lang: "en", // 'en' | 'vi'
  defaultIndicator: "DO",
  includeImputed: true,
  datasetId: null, // null -> server active_dataset_id
  standard: null, // null -> server active_standard ('vn_wqi' | 'awqi' | 'gb3838')
  vnWqiTempC: null, // null -> server vn_wqi_default_temp_c
  vnWqiAllowPartial: null, // null -> server vn_wqi_allow_partial
};

function loadPrefs() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY) || localStorage.getItem("waterdash.prefs.v1");
    if (!raw) return { ...DEFAULT_PREFS };
    const parsed = JSON.parse(raw);
    return {
      theme: ["auto", "light", "dark"].includes(parsed.theme) ? parsed.theme : DEFAULT_PREFS.theme,
      lang: ["en", "vi"].includes(parsed.lang) ? parsed.lang : DEFAULT_PREFS.lang,
      defaultIndicator:
        typeof parsed.defaultIndicator === "string" && parsed.defaultIndicator
          ? parsed.defaultIndicator
          : DEFAULT_PREFS.defaultIndicator,
      includeImputed:
        typeof parsed.includeImputed === "boolean"
          ? parsed.includeImputed
          : DEFAULT_PREFS.includeImputed,
      datasetId:
        typeof parsed.datasetId === "string" && parsed.datasetId ? parsed.datasetId : null,
      standard: ["vn_wqi", "awqi", "gb3838"].includes(parsed.standard) ? parsed.standard : null,
      vnWqiTempC:
        typeof parsed.vnWqiTempC === "number" && parsed.vnWqiTempC >= 0 && parsed.vnWqiTempC <= 45
          ? parsed.vnWqiTempC
          : DEFAULT_PREFS.vnWqiTempC,
      vnWqiAllowPartial:
        typeof parsed.vnWqiAllowPartial === "boolean"
          ? parsed.vnWqiAllowPartial
          : DEFAULT_PREFS.vnWqiAllowPartial,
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

export function getAdminToken() {
  try {
    return sessionStorage.getItem(ADMIN_TOKEN_KEY) || "";
  } catch {
    return "";
  }
}

export function setAdminToken(token) {
  try {
    if (token) {
      sessionStorage.setItem(ADMIN_TOKEN_KEY, token);
    } else {
      sessionStorage.removeItem(ADMIN_TOKEN_KEY);
    }
  } catch {
    // Ignore storage errors.
  }
}

const initialPrefs = loadPrefs();

const state = {
  ...initialPrefs,
  bbox: null, // { min_lon, min_lat, max_lon, max_lat } | null
  dataset: null,
  datasets: [],
  standards: [],
  appConfig: null,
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

export function getActiveContext() {
  const cfg = state.appConfig;
  const datasetId = state.datasetId || cfg?.active_dataset_id || "vn-hcmc-2013-2024";
  const standard = state.standard || cfg?.active_standard || "vn_wqi";
  const vnWqiTempC =
    state.vnWqiTempC !== undefined && state.vnWqiTempC !== null
      ? state.vnWqiTempC
      : cfg?.vn_wqi_default_temp_c ?? 27;
  const vnWqiAllowPartial =
    typeof state.vnWqiAllowPartial === "boolean"
      ? state.vnWqiAllowPartial
      : cfg?.vn_wqi_allow_partial ?? true;
  return { datasetId, standard, vnWqiTempC, vnWqiAllowPartial };
}

export function getStandardSpec(standardId = null) {
  const id = standardId || getActiveContext().standard;
  return (state.standards || []).find((s) => s.id === id) || null;
}

const PREF_KEYS = [
  "theme",
  "lang",
  "defaultIndicator",
  "includeImputed",
  "datasetId",
  "standard",
  "vnWqiTempC",
  "vnWqiAllowPartial",
];

const DATA_CONTEXT_KEYS = new Set([
  "datasetId",
  "standard",
  "vnWqiTempC",
  "vnWqiAllowPartial",
]);

export function setPrefs(patch) {
  let changed = false;
  let dataContextChanged = false;
  for (const key of PREF_KEYS) {
    if (key in patch && state[key] !== patch[key]) {
      state[key] = patch[key];
      changed = true;
      if (DATA_CONTEXT_KEYS.has(key)) {
        dataContextChanged = true;
      }
    }
  }
  if (!changed) return;
  if ("datasetId" in patch) {
    // Reset map bounding box when switching datasets so map zooms to the new geography.
    state.bbox = null;
  }
  savePrefs({
    theme: state.theme,
    lang: state.lang,
    defaultIndicator: state.defaultIndicator,
    includeImputed: state.includeImputed,
    datasetId: state.datasetId,
    standard: state.standard,
    vnWqiTempC: state.vnWqiTempC,
    vnWqiAllowPartial: state.vnWqiAllowPartial,
  });
  if ("theme" in patch) applyTheme();
  if ("lang" in patch) {
    document.documentElement.setAttribute("lang", state.lang);
  }
  notify({ type: dataContextChanged ? "context" : "prefs", patch });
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
