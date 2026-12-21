/**
 * Single /api/v1 fetch wrapper with structured error envelope, multi-dataset/standard
 * query injection, Parquet download helpers, and protected Admin endpoints.
 */

import { getActiveContext, getAdminToken } from "./store.js";

const BASE_URL = "/api/v1";

export class ApiError extends Error {
  constructor(status, code, message, details = null) {
    super(message || `HTTP ${status}`);
    this.name = "ApiError";
    this.status = status;
    this.code = code || "http_error";
    this.details = details;
  }
}

export function buildQuery(params = {}) {
  const search = new URLSearchParams();
  for (const [key, val] of Object.entries(params)) {
    if (val === undefined || val === null || val === "") continue;
    if (Array.isArray(val)) {
      for (const item of val) {
        if (item !== undefined && item !== null && item !== "") {
          search.append(key, String(item));
        }
      }
    } else {
      search.append(key, String(val));
    }
  }
  const qs = search.toString();
  return qs ? `?${qs}` : "";
}

function bboxParams(bbox) {
  if (!bbox) return {};
  return {
    min_lon: bbox.min_lon,
    min_lat: bbox.min_lat,
    max_lon: bbox.max_lon,
    max_lat: bbox.max_lat,
  };
}

function contextParams({ includeStandard = true } = {}) {
  const ctx = getActiveContext();
  const out = { dataset_id: ctx.datasetId };
  if (includeStandard) {
    out.standard = ctx.standard;
    if (ctx.standard === "vn_wqi") {
      out.default_temp_c = ctx.vnWqiTempC;
      out.allow_partial = ctx.vnWqiAllowPartial;
    }
  }
  return out;
}

async function parseErrorResponse(response) {
  let payload = null;
  const contentType = response.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    payload = await response.json().catch(() => null);
  }
  const errBody = payload && payload.error ? payload.error : null;
  return new ApiError(
    response.status,
    errBody?.code || `http_${response.status}`,
    errBody?.message || response.statusText || "Request failed",
    errBody?.details || null
  );
}

async function request(path, params = {}, options = {}) {
  const url = `${BASE_URL}${path}${buildQuery(params)}`;
  const headers = { Accept: "application/json", ...(options.headers || {}) };
  if (options.jsonBody !== undefined) {
    headers["Content-Type"] = "application/json";
  }
  let response;
  try {
    response = await fetch(url, {
      method: options.method || "GET",
      headers,
      body:
        options.jsonBody !== undefined
          ? JSON.stringify(options.jsonBody)
          : options.body || undefined,
      signal: options.signal,
    });
  } catch (err) {
    if (err.name === "AbortError") throw err;
    throw new ApiError(0, "network_error", err.message || "Network request failed");
  }

  if (response.status === 204) {
    return null;
  }

  if (!response.ok) {
    throw await parseErrorResponse(response);
  }

  const contentType = response.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    return response.json().catch(() => null);
  }
  return response;
}

function adminHeaders(tokenOverride = null) {
  const tok = tokenOverride !== null ? tokenOverride : getAdminToken();
  return tok ? { "X-Admin-Token": tok } : {};
}

const cache = {
  indicators: null,
  standards: null,
};

export function clearDatasetCaches() {
  // Placeholder for any dataset-scoped caches if added later.
}

export function getHealth(options) {
  return request("/health", {}, options);
}

export function getConfig(options = {}) {
  return request("/config", {}, options);
}

export function getDatasets(options = {}) {
  return request("/datasets", {}, options);
}

export function getStandards(force = false) {
  if (!cache.standards || force) {
    cache.standards = request("/standards").catch((err) => {
      cache.standards = null;
      throw err;
    });
  }
  return cache.standards;
}

export function getDataset(options = {}) {
  return request("/dataset", contextParams({ includeStandard: false }), options);
}

export function getIndicators(force = false) {
  if (!cache.indicators || force) {
    cache.indicators = request("/indicators").catch((err) => {
      cache.indicators = null;
      throw err;
    });
  }
  return cache.indicators;
}

export function getImputation(options = {}) {
  return request("/imputation", contextParams({ includeStandard: false }), options);
}

export function getOverview(bbox = null, options = {}) {
  return request("/overview", { ...contextParams(), ...bboxParams(bbox) }, options);
}

export function getAlerts({ bbox = null, limit = 200 } = {}, options = {}) {
  return request("/alerts", { ...contextParams(), ...bboxParams(bbox), limit }, options);
}

export function getSites({ bbox = null, page = 1, per_page = 500 } = {}, options = {}) {
  return request("/sites", { ...contextParams(), ...bboxParams(bbox), page, per_page }, options);
}

export function getSite(siteId, options = {}) {
  return request(`/sites/${encodeURIComponent(siteId)}`, contextParams(), options);
}

export function getMeasurements(
  siteId,
  { indicator = null, start = null, end = null, include_imputed = true } = {},
  options = {}
) {
  return request(
    `/sites/${encodeURIComponent(siteId)}/measurements`,
    { ...contextParams(), indicator, start, end, include_imputed },
    options
  );
}

export function getMeasurementsCsvUrl(
  siteId,
  { indicator = null, start = null, end = null, include_imputed = true } = {}
) {
  const qs = buildQuery({ ...contextParams(), indicator, start, end, include_imputed });
  return `${BASE_URL}/sites/${encodeURIComponent(siteId)}/measurements.csv${qs}`;
}

export function getMeasurementsParquetUrl(
  siteId,
  { indicator = null, start = null, end = null, include_imputed = true } = {}
) {
  const qs = buildQuery({ ...contextParams(), indicator, start, end, include_imputed });
  return `${BASE_URL}/sites/${encodeURIComponent(siteId)}/measurements.parquet${qs}`;
}

export function getForecasts({ site_id = null, indicator = "CODMn", bbox = null } = {}, options = {}) {
  return request(
    "/forecasts",
    { ...contextParams({ includeStandard: false }), site_id, indicator, ...bboxParams(bbox) },
    options
  );
}

// ---------------------------------------------------------------------------
// Admin API helpers (protected by X-Admin-Token)
// ---------------------------------------------------------------------------

export function adminPing(token) {
  return request("/admin/ping", {}, { headers: adminHeaders(token) });
}

export function adminInspectCsv(file, token = null) {
  const form = new FormData();
  form.append("file", file);
  return request("/admin/cleaning/inspect", {}, { method: "POST", body: form, headers: adminHeaders(token) });
}

export function adminPreviewCleaning(file, configObj, token = null) {
  const form = new FormData();
  form.append("file", file);
  form.append("config_json", JSON.stringify(configObj));
  return request("/admin/cleaning/preview", {}, { method: "POST", body: form, headers: adminHeaders(token) });
}

export async function adminExportCleaned(file, configObj, format = "csv", token = null) {
  const form = new FormData();
  form.append("file", file);
  form.append("config_json", JSON.stringify(configObj));
  form.append("format", format);
  const res = await fetch(`${BASE_URL}/admin/cleaning/export`, {
    method: "POST",
    body: form,
    headers: adminHeaders(token),
  });
  if (!res.ok) {
    throw await parseErrorResponse(res);
  }
  const blob = await res.blob();
  const disp = res.headers.get("content-disposition") || "";
  const match = disp.match(/filename="([^"]+)"/);
  const filename = match ? match[1] : `cleaned.${format}`;
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  return filename;
}

export function adminIngestDataset(formData, token = null) {
  return request(
    "/admin/datasets/ingest",
    {},
    { method: "POST", body: formData, headers: adminHeaders(token) }
  );
}

export function adminDeleteDataset(datasetId, token = null) {
  return request(
    `/admin/datasets/${encodeURIComponent(datasetId)}`,
    {},
    { method: "DELETE", headers: adminHeaders(token) }
  );
}

export function adminListRuleSets(token = null) {
  return request("/admin/rule-sets", {}, { headers: adminHeaders(token) });
}

export function adminSaveRuleSet(payload, token = null) {
  return request(
    "/admin/rule-sets",
    {},
    { method: "POST", jsonBody: payload, headers: adminHeaders(token) }
  );
}

export function adminDeleteRuleSet(ruleSetId, token = null) {
  return request(
    `/admin/rule-sets/${encodeURIComponent(ruleSetId)}`,
    {},
    { method: "DELETE", headers: adminHeaders(token) }
  );
}

export function adminUpdateConfig(patch, token = null) {
  return request(
    "/admin/config",
    {},
    { method: "PUT", jsonBody: patch, headers: adminHeaders(token) }
  );
}
