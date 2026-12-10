/**
 * Single /api/v1 fetch wrapper with structured error envelope & cached metadata lookups.
 */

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

async function request(path, params = {}, options = {}) {
  const url = `${BASE_URL}${path}${buildQuery(params)}`;
  let response;
  try {
    response = await fetch(url, {
      headers: { Accept: "application/json" },
      signal: options.signal,
    });
  } catch (err) {
    if (err.name === "AbortError") throw err;
    throw new ApiError(0, "network_error", err.message || "Network request failed");
  }

  let payload = null;
  const contentType = response.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    payload = await response.json().catch(() => null);
  }

  if (!response.ok) {
    const errBody = payload && payload.error ? payload.error : null;
    throw new ApiError(
      response.status,
      errBody?.code || `http_${response.status}`,
      errBody?.message || response.statusText || "Request failed",
      errBody?.details || null
    );
  }

  return payload;
}

const cache = {
  dataset: null,
  indicators: null,
  imputation: null,
};

export function getHealth(options) {
  return request("/health", {}, options);
}

export function getDataset(force = false) {
  if (!cache.dataset || force) {
    cache.dataset = request("/dataset").catch((err) => {
      cache.dataset = null;
      throw err;
    });
  }
  return cache.dataset;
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

export function getImputation(force = false) {
  if (!cache.imputation || force) {
    cache.imputation = request("/imputation").catch((err) => {
      cache.imputation = null;
      throw err;
    });
  }
  return cache.imputation;
}

export function getOverview(bbox = null, options = {}) {
  return request("/overview", bboxParams(bbox), options);
}

export function getAlerts({ bbox = null, limit = 200 } = {}, options = {}) {
  return request("/alerts", { ...bboxParams(bbox), limit }, options);
}

export function getSites({ bbox = null, page = 1, per_page = 500 } = {}, options = {}) {
  return request("/sites", { ...bboxParams(bbox), page, per_page }, options);
}

export function getSite(siteId, options = {}) {
  return request(`/sites/${encodeURIComponent(siteId)}`, {}, options);
}

export function getMeasurements(
  siteId,
  { indicator = null, start = null, end = null, include_imputed = true } = {},
  options = {}
) {
  return request(
    `/sites/${encodeURIComponent(siteId)}/measurements`,
    { indicator, start, end, include_imputed },
    options
  );
}

export function getMeasurementsCsvUrl(
  siteId,
  { indicator = null, start = null, end = null, include_imputed = true } = {}
) {
  const qs = buildQuery({ indicator, start, end, include_imputed });
  return `${BASE_URL}/sites/${encodeURIComponent(siteId)}/measurements.csv${qs}`;
}

export function getForecasts({ site_id = null, indicator = "CODMn", bbox = null } = {}, options = {}) {
  return request("/forecasts", { site_id, indicator, ...bboxParams(bbox) }, options);
}
