import {
  adminDeleteDataset,
  adminDeleteRuleSet,
  adminExportCleaned,
  adminIngestDataset,
  adminInspectCsv,
  adminListRuleSets,
  adminPing,
  adminPreviewCleaning,
  adminSaveRuleSet,
  adminUpdateConfig,
  getDatasets,
} from "../api.js";
import { icon } from "../icons.js";
import { t } from "../i18n.js";
import { getAdminToken, setAdminToken, setPrefs, setRuntime } from "../store.js";
import { escapeHtml, renderEmptyState, showToast } from "../ui.js";

function parseNullableFloat(val) {
  const s = String(val ?? "").trim();
  if (!s) return null;
  const n = Number(s);
  return Number.isFinite(n) ? n : null;
}

export async function mountAdmin(container, ctx) {
  let unlocked = false;
  let selectedFile = null;
  let inspectData = null;
  let cleaningConfig = null;
  let previewReport = null;
  let ingestResult = null;
  let ruleSets = [];
  let datasets = [];
  let activeDatasetId = "cnemc-weekly";
  let busyMsg = "";

  async function tryVerifyExistingToken() {
    const tok = getAdminToken();
    if (!tok) return;
    try {
      await adminPing(tok);
      unlocked = true;
      await refreshAdminLists();
    } catch {
      unlocked = false;
      setAdminToken("");
    }
  }

  async function refreshAdminLists() {
    const [dsRes, rsRes] = await Promise.all([
      getDatasets({ signal: ctx.signal }).catch(() => null),
      unlocked ? adminListRuleSets().catch(() => null) : Promise.resolve(null),
    ]);
    if (ctx.disposed) return;
    if (dsRes) {
      datasets = dsRes.data || [];
      activeDatasetId = dsRes.active_dataset_id || "cnemc-weekly";
      setRuntime({ datasets });
    }
    if (rsRes) {
      ruleSets = rsRes.data || [];
    }
  }

  function buildConfigFromInspect(info) {
    const m = info.suggested_mapping || {};
    return {
      format: m.format || info.detected_format || "wide",
      site_id_col: m.site_id_col || null,
      site_name_col: m.site_name_col || null,
      date_col: m.date_col || null,
      date_format: "auto",
      lon_col: m.lon_col || null,
      lat_col: m.lat_col || null,
      source_col: m.source_col || null,
      indicator_col: m.indicator_col || null,
      value_col: m.value_col || null,
      value_columns: Array.isArray(m.value_columns) ? [...m.value_columns] : [],
      rules: (info.suggested_rules || []).map((r) => ({
        column: r.column,
        invalid_min: r.invalid_min ?? null,
        invalid_max: r.invalid_max ?? null,
        suspect_min: r.suspect_min ?? null,
        suspect_max: r.suspect_max ?? null,
        zero_is_suspect: Boolean(r.zero_is_suspect),
        invalid_action: r.invalid_action || "null",
      })),
      drop_duplicates: true,
      dedup_keys: [],
      strip_whitespace: true,
      coerce_non_numeric: "invalid",
    };
  }

  function syncConfigFromDom() {
    if (!cleaningConfig) return;
    const valOrNull = (id) => {
      const v = document.getElementById(id)?.value ?? "";
      return v.trim() ? v.trim() : null;
    };
    cleaningConfig.format = document.getElementById("map-format")?.value || "wide";
    cleaningConfig.site_id_col = valOrNull("map-site-id");
    cleaningConfig.site_name_col = valOrNull("map-site-name");
    cleaningConfig.date_col = valOrNull("map-date");
    cleaningConfig.lon_col = valOrNull("map-lon");
    cleaningConfig.lat_col = valOrNull("map-lat");
    cleaningConfig.source_col = valOrNull("map-source");
    cleaningConfig.indicator_col = valOrNull("map-indicator");
    cleaningConfig.value_col = valOrNull("map-value");
    cleaningConfig.drop_duplicates = Boolean(document.getElementById("opt-dedup")?.checked);
    cleaningConfig.strip_whitespace = Boolean(document.getElementById("opt-strip")?.checked);

    const rows = [...document.querySelectorAll("#rules-tbody tr[data-rule-idx]")];
    const nextRules = [];
    for (const tr of rows) {
      const col = tr.querySelector('[data-field="column"]')?.value?.trim();
      if (!col) continue;
      nextRules.push({
        column: col,
        invalid_min: parseNullableFloat(tr.querySelector('[data-field="invalid_min"]')?.value),
        invalid_max: parseNullableFloat(tr.querySelector('[data-field="invalid_max"]')?.value),
        suspect_min: parseNullableFloat(tr.querySelector('[data-field="suspect_min"]')?.value),
        suspect_max: parseNullableFloat(tr.querySelector('[data-field="suspect_max"]')?.value),
        zero_is_suspect: Boolean(tr.querySelector('[data-field="zero_is_suspect"]')?.checked),
        invalid_action: tr.querySelector('[data-field="invalid_action"]')?.value || "null",
      });
    }
    cleaningConfig.rules = nextRules;
    if (cleaningConfig.format === "wide") {
      cleaningConfig.value_columns = nextRules.map((r) => r.column);
    }
  }

  function renderSelectOptions(columns, selected) {
    const opts = ['<option value="">— none —</option>'];
    for (const c of columns) {
      const sel = c.name === selected ? " selected" : "";
      opts.push(`<option value="${escapeHtml(c.name)}"${sel}>${escapeHtml(c.name)}</option>`);
    }
    return opts.join("");
  }

  function render() {
    const cols = inspectData?.columns || [];
    const rules = cleaningConfig?.rules || [];

    container.innerHTML = `
      <div class="stack-lg">
        <section class="card glass">
          <div class="card-header">
            <h1 class="card-title">
              <span class="card-title-icon">${icon("key", 18)}</span>
              <span>${escapeHtml(t("admin.title"))}</span>
            </h1>
            <div class="chip-group">
              ${
                unlocked
                  ? `<span class="pill pill-river">${icon("checkCircle", 12)} Authenticated</span>
                     <button type="button" class="btn btn-sm" id="admin-lock-btn">${icon("lock", 13)} ${escapeHtml(t("admin.lock"))}</button>`
                  : `<span class="pill pill-warn">${icon("lock", 12)} Locked</span>`
              }
            </div>
          </div>

          ${
            !unlocked
              ? `
            <form id="admin-auth-form" class="toolbar" style="justify-content:flex-start">
              <input
                type="password"
                id="admin-token-input"
                class="input"
                style="max-width:360px"
                placeholder="${escapeHtml(t("admin.tokenPlaceholder"))}"
                autocomplete="off"
                required
              />
              <button type="submit" class="btn btn-primary">
                ${icon("key", 15)}
                <span>${escapeHtml(t("admin.unlock"))}</span>
              </button>
              <span style="font-size:0.8rem;color:var(--text-muted)">
                Set <code class="mono">WATERDASH_ADMIN_TOKEN</code> on backend to enable Admin endpoints.
              </span>
            </form>`
              : ""
          }
        </section>

        ${
          unlocked
            ? `
        <section class="card glass stack-md">
          <div class="card-header" style="margin-bottom:0">
            <h2 class="card-title">
              <span class="card-title-icon">${icon("upload", 18)}</span>
              <span>${escapeHtml(t("admin.step1"))}</span>
            </h2>
            ${busyMsg ? `<span class="pill pill-river mono">${escapeHtml(busyMsg)}</span>` : ""}
          </div>

          <div class="toolbar" style="justify-content:flex-start">
            <input type="file" id="admin-csv-file" accept=".csv,text/csv" class="input" style="max-width:380px;padding-top:6px" />
            <button type="button" id="admin-inspect-btn" class="btn btn-primary" ${selectedFile ? "" : "disabled"}>
              ${icon("search", 15)}
              <span>${escapeHtml(t("admin.inspectBtn"))}</span>
            </button>
            ${
              selectedFile
                ? `<span class="pill mono">${escapeHtml(selectedFile.name)} (${Math.max(1, Math.round(selectedFile.size / 1024))} KB)</span>`
                : ""
            }
          </div>

          ${
            inspectData
              ? `
            <div class="chip-group">
              <span class="pill pill-river mono">Rows: ${escapeHtml(inspectData.row_count)}</span>
              <span class="pill mono">Columns: ${escapeHtml(inspectData.column_count)}</span>
              <span class="pill mono">Format: ${escapeHtml(inspectData.detected_format)}</span>
              <span class="pill mono">Delimiter: ${escapeHtml(JSON.stringify(inspectData.delimiter))}</span>
            </div>
            <div class="table-wrap" style="max-height:220px;overflow:auto">
              <table class="data-table">
                <thead>
                  <tr>
                    ${cols.map((c) => `<th scope="col" class="mono">${escapeHtml(c.name)}</th>`).join("")}
                  </tr>
                </thead>
                <tbody>
                  ${(inspectData.sample_rows || [])
                    .slice(0, 6)
                    .map(
                      (row) =>
                        `<tr>${cols.map((c) => `<td class="mono">${escapeHtml(row[c.name] ?? "")}</td>`).join("")}</tr>`
                    )
                    .join("")}
                </tbody>
              </table>
            </div>`
              : ""
          }
        </section>

        ${
          inspectData && cleaningConfig
            ? `
        <section class="card glass stack-md">
          <div class="card-header" style="margin-bottom:0">
            <h2 class="card-title">
              <span class="card-title-icon">${icon("sliders", 18)}</span>
              <span>${escapeHtml(t("admin.step2"))}</span>
            </h2>
            <div class="chip-group">
              ${
                ruleSets.length
                  ? `<select id="preset-select" class="input input-date">
                      <option value="">${escapeHtml(t("admin.presets"))}…</option>
                      ${ruleSets.map((rs) => `<option value="${escapeHtml(rs.rule_set_id)}">${escapeHtml(rs.name)}</option>`).join("")}
                    </select>
                    <button type="button" class="btn btn-sm" id="delete-preset-btn" title="Delete selected preset">${icon("trash", 13)}</button>`
                  : ""
              }
              <button type="button" class="btn btn-sm" id="save-preset-btn">
                ${icon("save", 13)}
                <span>${escapeHtml(t("admin.savePreset"))}</span>
              </button>
            </div>
          </div>

          <div class="admin-grid">
            <label class="admin-field"><span>Format</span>
              <select id="map-format" class="input">
                <option value="wide" ${cleaningConfig.format === "wide" ? "selected" : ""}>wide (1 column per indicator)</option>
                <option value="long" ${cleaningConfig.format === "long" ? "selected" : ""}>long (indicator + value columns)</option>
              </select>
            </label>
            <label class="admin-field"><span>Site ID Column</span>
              <select id="map-site-id" class="input">${renderSelectOptions(cols, cleaningConfig.site_id_col)}</select>
            </label>
            <label class="admin-field"><span>Site Name Column</span>
              <select id="map-site-name" class="input">${renderSelectOptions(cols, cleaningConfig.site_name_col)}</select>
            </label>
            <label class="admin-field"><span>Date Column</span>
              <select id="map-date" class="input">${renderSelectOptions(cols, cleaningConfig.date_col)}</select>
            </label>
            <label class="admin-field"><span>Longitude (WGS84)</span>
              <select id="map-lon" class="input">${renderSelectOptions(cols, cleaningConfig.lon_col)}</select>
            </label>
            <label class="admin-field"><span>Latitude (WGS84)</span>
              <select id="map-lat" class="input">${renderSelectOptions(cols, cleaningConfig.lat_col)}</select>
            </label>
            <label class="admin-field"><span>Source Column</span>
              <select id="map-source" class="input">${renderSelectOptions(cols, cleaningConfig.source_col)}</select>
            </label>
            ${
              cleaningConfig.format === "long"
                ? `
              <label class="admin-field"><span>Indicator Column</span>
                <select id="map-indicator" class="input">${renderSelectOptions(cols, cleaningConfig.indicator_col)}</select>
              </label>
              <label class="admin-field"><span>Value Column</span>
                <select id="map-value" class="input">${renderSelectOptions(cols, cleaningConfig.value_col)}</select>
              </label>`
                : ""
            }
          </div>

          <div class="chip-group">
            <label class="chip"><input type="checkbox" id="opt-dedup" ${cleaningConfig.drop_duplicates ? "checked" : ""} /> Drop duplicates</label>
            <label class="chip"><input type="checkbox" id="opt-strip" ${cleaningConfig.strip_whitespace ? "checked" : ""} /> Trim whitespace</label>
            <button type="button" class="btn btn-sm" id="add-rule-btn">${icon("plus", 13)} ${escapeHtml(t("admin.addRule"))}</button>
          </div>

          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th>Column / Indicator</th>
                  <th>Invalid Min</th>
                  <th>Invalid Max</th>
                  <th>Suspect Min</th>
                  <th>Suspect Max</th>
                  <th>Zero Suspect</th>
                  <th>Invalid Action</th>
                  <th></th>
                </tr>
              </thead>
              <tbody id="rules-tbody">
                ${rules
                  .map(
                    (r, idx) => `
                  <tr data-rule-idx="${idx}">
                    <td><input type="text" class="input input-sm mono" data-field="column" value="${escapeHtml(r.column)}" /></td>
                    <td><input type="number" step="any" class="input input-sm mono" data-field="invalid_min" value="${r.invalid_min ?? ""}" /></td>
                    <td><input type="number" step="any" class="input input-sm mono" data-field="invalid_max" value="${r.invalid_max ?? ""}" /></td>
                    <td><input type="number" step="any" class="input input-sm mono" data-field="suspect_min" value="${r.suspect_min ?? ""}" /></td>
                    <td><input type="number" step="any" class="input input-sm mono" data-field="suspect_max" value="${r.suspect_max ?? ""}" /></td>
                    <td style="text-align:center"><input type="checkbox" data-field="zero_is_suspect" ${r.zero_is_suspect ? "checked" : ""} /></td>
                    <td>
                      <select class="input input-sm" data-field="invalid_action">
                        <option value="null" ${r.invalid_action === "null" ? "selected" : ""}>Set NULL</option>
                        <option value="drop" ${r.invalid_action === "drop" ? "selected" : ""}>Drop row</option>
                      </select>
                    </td>
                    <td><button type="button" class="icon-btn" data-remove-rule="${idx}" aria-label="Remove rule">${icon("trash", 14)}</button></td>
                  </tr>`
                  )
                  .join("")}
              </tbody>
            </table>
          </div>

          <div class="toolbar">
            <button type="button" id="run-preview-btn" class="btn btn-primary">
              ${icon("activity", 15)}
              <span>${escapeHtml(t("admin.previewBtn"))}</span>
            </button>
            <div class="chip-group">
              <button type="button" id="export-csv-btn" class="btn">
                ${icon("download", 14)}
                <span>${escapeHtml(t("admin.exportCsv"))}</span>
              </button>
              <button type="button" id="export-parquet-btn" class="btn">
                ${icon("database", 14)}
                <span>${escapeHtml(t("admin.exportParquet"))}</span>
              </button>
            </div>
          </div>
        </section>

        ${
          previewReport
            ? `
        <section class="card glass stack-md">
          <div class="card-header" style="margin-bottom:0">
            <h2 class="card-title">
              <span class="card-title-icon">${icon("barChart", 18)}</span>
              <span>${escapeHtml(t("admin.step3"))}</span>
            </h2>
            <span class="pill mono">Rows: ${escapeHtml(previewReport.total_rows_in)} → ${escapeHtml(previewReport.total_rows_out)} (dedup: ${escapeHtml(previewReport.duplicates_removed)})</span>
          </div>

          <div class="kpi-grid">
            <div class="kpi-card glass">
              <div class="kpi-icon-wrap ok">${icon("checkCircle", 20)}</div>
              <div class="kpi-body"><div class="kpi-value">${escapeHtml(previewReport.counts.ok ?? 0)}</div><div class="kpi-label">OK cells</div></div>
            </div>
            <div class="kpi-card glass">
              <div class="kpi-icon-wrap warn">${icon("alertTriangle", 20)}</div>
              <div class="kpi-body"><div class="kpi-value">${escapeHtml(previewReport.counts.suspect ?? 0)}</div><div class="kpi-label">Suspect</div></div>
            </div>
            <div class="kpi-card glass">
              <div class="kpi-icon-wrap danger">${icon("alertOctagon", 20)}</div>
              <div class="kpi-body"><div class="kpi-value">${escapeHtml(previewReport.counts.invalid ?? 0)}</div><div class="kpi-label">Invalid</div></div>
            </div>
            <div class="kpi-card glass">
              <div class="kpi-icon-wrap">${icon("xCircle", 20)}</div>
              <div class="kpi-body"><div class="kpi-value">${escapeHtml(previewReport.counts.missing ?? 0)}</div><div class="kpi-label">Missing</div></div>
            </div>
          </div>

          ${
            previewReport.issue_samples?.length
              ? `
            <div class="table-wrap" style="max-height:240px;overflow:auto">
              <table class="data-table">
                <thead>
                  <tr><th>CSV Line</th><th>Column</th><th>Raw Value</th><th>Flag</th><th>Reason</th></tr>
                </thead>
                <tbody>
                  ${previewReport.issue_samples
                    .map(
                      (it) => `
                    <tr>
                      <td class="mono">${escapeHtml(it.row_number)}</td>
                      <td class="mono">${escapeHtml(it.column)}</td>
                      <td class="mono">${escapeHtml(it.raw_value)}</td>
                      <td><span class="pill ${it.flag === "invalid" ? "pill-danger" : "pill-warn"}">${escapeHtml(it.flag)}</span></td>
                      <td>${escapeHtml(it.reason)}</td>
                    </tr>`
                    )
                    .join("")}
                </tbody>
              </table>
            </div>`
              : `<span class="pill pill-river">${icon("checkCircle", 12)} Zero anomalies flagged</span>`
          }
        </section>`
            : ""
        }

        <section class="card glass stack-md">
          <div class="card-header" style="margin-bottom:0">
            <h2 class="card-title">
              <span class="card-title-icon">${icon("database", 18)}</span>
              <span>${escapeHtml(t("admin.step4"))}</span>
            </h2>
          </div>

          <form id="admin-ingest-form" class="stack-md">
            <div class="admin-grid">
              <label class="admin-field"><span>Dataset ID (slug)</span>
                <input type="text" id="ingest-id" class="input mono" required pattern="^[a-z0-9][a-z0-9_-]{0,62}$" value="vn-rivers-demo" />
              </label>
              <label class="admin-field"><span>Dataset Name</span>
                <input type="text" id="ingest-name" class="input" required value="Vietnam Surface Water Demo" />
              </label>
              <label class="admin-field"><span>Source / Agency</span>
                <input type="text" id="ingest-source" class="input" value="MONRE / Admin Upload" />
              </label>
              <label class="admin-field"><span>Default Evaluation Standard</span>
                <select id="ingest-standard" class="input">
                  <option value="vn_wqi" selected>VN_WQI (1460/QĐ-TCMT)</option>
                  <option value="awqi">AWQI (QCVN 08:2023)</option>
                  <option value="gb3838">GB 3838-2002</option>
                </select>
              </label>
            </div>
            <div class="toolbar">
              <label class="chip"><input type="checkbox" id="ingest-impute" checked /> Run linear weekly imputation (&le; 4w)</label>
              <button type="submit" class="btn btn-primary">
                ${icon("upload", 15)}
                <span>${escapeHtml(t("admin.ingestBtn"))}</span>
              </button>
            </div>
          </form>

          ${
            ingestResult
              ? `
            <div class="card glass" style="border-color:var(--ok)">
              <div class="toolbar">
                <div>
                  <strong class="mono">${escapeHtml(ingestResult.dataset_id)}</strong> — ${escapeHtml(ingestResult.name)}
                  <div style="font-size:0.82rem;color:var(--text-muted);margin-top:4px">
                    Sites: <strong class="mono">${escapeHtml(ingestResult.n_sites)}</strong> ·
                    Measurements: <strong class="mono">${escapeHtml(ingestResult.n_measurements)}</strong> ·
                    Imputed: <strong class="mono">${escapeHtml(ingestResult.n_imputed)}</strong> ·
                    Parquet files: <strong class="mono">${escapeHtml(ingestResult.parquet_files)}</strong>
                  </div>
                </div>
                <button type="button" id="open-ingested-btn" class="btn btn-primary">
                  ${icon("arrowRight", 15)}
                  <span>${escapeHtml(t("admin.openOverview"))}</span>
                </button>
              </div>
            </div>`
              : ""
          }
        </section>`
            : ""
        }

        <section class="card glass stack-md">
          <div class="card-header" style="margin-bottom:0">
            <h2 class="card-title">
              <span class="card-title-icon">${icon("layers", 18)}</span>
              <span>${escapeHtml(t("admin.catalogTitle"))}</span>
            </h2>
          </div>

          ${
            datasets.length
              ? `
            <div class="table-wrap">
              <table class="data-table">
                <thead>
                  <tr>
                    <th>Dataset</th>
                    <th>Standard</th>
                    <th>Sites</th>
                    <th>Rows</th>
                    <th>Span</th>
                    <th>Parquet</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  ${datasets
                    .map(
                      (ds) => `
                    <tr>
                      <td>
                        <div class="mono" style="font-weight:700">${escapeHtml(ds.dataset_id)} ${ds.dataset_id === activeDatasetId ? '<span class="pill pill-river">default</span>' : ""}</div>
                        <div style="font-size:0.78rem;color:var(--text-muted)">${escapeHtml(ds.name)}</div>
                      </td>
                      <td class="mono">${escapeHtml(ds.default_standard)}</td>
                      <td class="mono">${escapeHtml(ds.n_sites)}</td>
                      <td class="mono">${escapeHtml(ds.n_measurements)}</td>
                      <td class="mono">${escapeHtml(ds.data_start)} → ${escapeHtml(ds.data_end)}</td>
                      <td>${ds.parquet_available ? '<span class="pill pill-river">Parquet</span>' : '<span class="pill">—</span>'}</td>
                      <td>
                        <div class="chip-group">
                          <button type="button" class="btn btn-sm" data-use-ds="${escapeHtml(ds.dataset_id)}" data-use-std="${escapeHtml(ds.default_standard)}">View</button>
                          <button type="button" class="btn btn-sm" data-default-ds="${escapeHtml(ds.dataset_id)}" data-default-std="${escapeHtml(ds.default_standard)}">${escapeHtml(t("admin.setDefault"))}</button>
                          ${
                            ds.dataset_id !== "cnemc-weekly"
                              ? `<button type="button" class="btn btn-sm" data-delete-ds="${escapeHtml(ds.dataset_id)}" aria-label="Delete">${icon("trash", 13)}</button>`
                              : ""
                          }
                        </div>
                      </td>
                    </tr>`
                    )
                    .join("")}
                </tbody>
              </table>
            </div>`
              : renderEmptyState("database", t("common.noData"))
          }
        </section>`
            : ""
        }
      </div>
    `;

    bindEvents();
  }

  function bindEvents() {
    document.getElementById("admin-auth-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const tok = document.getElementById("admin-token-input")?.value?.trim() || "";
      if (!tok) return;
      try {
        await adminPing(tok);
        setAdminToken(tok);
        unlocked = true;
        showToast("Admin unlocked");
        await refreshAdminLists();
        render();
      } catch (err) {
        showToast(err.message || "Invalid admin token", "error");
      }
    });

    document.getElementById("admin-lock-btn")?.addEventListener("click", () => {
      setAdminToken("");
      unlocked = false;
      render();
    });

    document.getElementById("admin-csv-file")?.addEventListener("change", (e) => {
      selectedFile = e.target.files?.[0] || null;
      inspectData = null;
      cleaningConfig = null;
      previewReport = null;
      ingestResult = null;
      render();
    });

    document.getElementById("admin-inspect-btn")?.addEventListener("click", async () => {
      if (!selectedFile) return;
      busyMsg = "Inspecting CSV…";
      render();
      try {
        inspectData = await adminInspectCsv(selectedFile);
        cleaningConfig = buildConfigFromInspect(inspectData);
        previewReport = null;
        ingestResult = null;
        showToast(`Inspected ${inspectData.row_count} rows`);
      } catch (err) {
        showToast(err.message || "Inspect failed", "error");
      } finally {
        busyMsg = "";
        render();
      }
    });

    document.getElementById("map-format")?.addEventListener("change", () => {
      syncConfigFromDom();
      render();
    });

    document.getElementById("add-rule-btn")?.addEventListener("click", () => {
      syncConfigFromDom();
      cleaningConfig.rules.push({
        column: "",
        invalid_min: null,
        invalid_max: null,
        suspect_min: null,
        suspect_max: null,
        zero_is_suspect: false,
        invalid_action: "null",
      });
      render();
    });

    container.querySelectorAll("[data-remove-rule]").forEach((btn) => {
      btn.addEventListener("click", () => {
        syncConfigFromDom();
        const idx = Number(btn.getAttribute("data-remove-rule"));
        cleaningConfig.rules.splice(idx, 1);
        render();
      });
    });

    document.getElementById("preset-select")?.addEventListener("change", (e) => {
      const id = e.target.value;
      const found = ruleSets.find((r) => r.rule_set_id === id);
      if (found) {
        cleaningConfig = structuredClone(found.config);
        showToast(`Loaded preset: ${found.name}`);
        render();
      }
    });

    document.getElementById("delete-preset-btn")?.addEventListener("click", async () => {
      const id = document.getElementById("preset-select")?.value;
      if (!id) return;
      try {
        await adminDeleteRuleSet(id);
        await refreshAdminLists();
        showToast(`Deleted preset ${id}`);
        render();
      } catch (err) {
        showToast(err.message || "Delete preset failed", "error");
      }
    });

    document.getElementById("save-preset-btn")?.addEventListener("click", async () => {
      syncConfigFromDom();
      const name = window.prompt("Preset name (e.g. VN Rivers QCVN 08):");
      if (!name || !name.trim()) return;
      const slug = name
        .trim()
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, "-")
        .replace(/^-|-$/g, "")
        .slice(0, 50) || "preset";
      try {
        await adminSaveRuleSet({
          rule_set_id: slug,
          name: name.trim(),
          description: "Saved from Admin UI",
          config: cleaningConfig,
        });
        await refreshAdminLists();
        showToast(`Saved preset: ${name.trim()}`);
        render();
      } catch (err) {
        showToast(err.message || "Save preset failed", "error");
      }
    });

    document.getElementById("run-preview-btn")?.addEventListener("click", async () => {
      if (!selectedFile || !cleaningConfig) return;
      syncConfigFromDom();
      busyMsg = "Running cleaning preview…";
      render();
      try {
        previewReport = await adminPreviewCleaning(selectedFile, cleaningConfig);
        showToast("Dry-run cleaning complete");
      } catch (err) {
        showToast(err.message || "Cleaning preview failed", "error");
      } finally {
        busyMsg = "";
        render();
      }
    });

    document.getElementById("export-csv-btn")?.addEventListener("click", async () => {
      if (!selectedFile || !cleaningConfig) return;
      syncConfigFromDom();
      try {
        const fn = await adminExportCleaned(selectedFile, cleaningConfig, "csv");
        showToast(`Downloaded ${fn}`);
      } catch (err) {
        showToast(err.message || "CSV export failed", "error");
      }
    });

    document.getElementById("export-parquet-btn")?.addEventListener("click", async () => {
      if (!selectedFile || !cleaningConfig) return;
      syncConfigFromDom();
      try {
        const fn = await adminExportCleaned(selectedFile, cleaningConfig, "parquet");
        showToast(`Downloaded ${fn}`);
      } catch (err) {
        showToast(err.message || "Parquet export failed", "error");
      }
    });

    document.getElementById("admin-ingest-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (!selectedFile || !cleaningConfig) return;
      syncConfigFromDom();
      const form = new FormData();
      form.append("file", selectedFile);
      form.append("dataset_id", document.getElementById("ingest-id")?.value?.trim() || "");
      form.append("name", document.getElementById("ingest-name")?.value?.trim() || "");
      form.append("source", document.getElementById("ingest-source")?.value?.trim() || "");
      form.append("default_standard", document.getElementById("ingest-standard")?.value || "vn_wqi");
      form.append("run_impute", document.getElementById("ingest-impute")?.checked ? "true" : "false");
      form.append("config_json", JSON.stringify(cleaningConfig));

      busyMsg = "Ingesting to DB & Parquet…";
      render();
      try {
        ingestResult = await adminIngestDataset(form);
        previewReport = ingestResult.report;
        await refreshAdminLists();
        ctx.refreshContextChrome?.();
        showToast(`Ingested ${ingestResult.dataset_id} (${ingestResult.n_sites} sites)`);
      } catch (err) {
        showToast(err.message || "Ingest failed", "error");
      } finally {
        busyMsg = "";
        render();
      }
    });

    document.getElementById("open-ingested-btn")?.addEventListener("click", () => {
      if (!ingestResult) return;
      setPrefs({
        datasetId: ingestResult.dataset_id,
        standard: ingestResult.default_standard,
      });
      window.location.hash = "#/overview";
    });

    container.querySelectorAll("[data-use-ds]").forEach((btn) => {
      btn.addEventListener("click", () => {
        setPrefs({
          datasetId: btn.getAttribute("data-use-ds"),
          standard: btn.getAttribute("data-use-std"),
        });
        window.location.hash = "#/overview";
      });
    });

    container.querySelectorAll("[data-default-ds]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const dsId = btn.getAttribute("data-default-ds");
        const std = btn.getAttribute("data-default-std");
        try {
          const cfg = await adminUpdateConfig({
            active_dataset_id: dsId,
            active_standard: std,
          });
          activeDatasetId = cfg.active_dataset_id;
          setRuntime({ appConfig: cfg });
          showToast(`System default set to ${dsId} (${std})`);
          render();
        } catch (err) {
          showToast(err.message || "Update config failed", "error");
        }
      });
    });

    container.querySelectorAll("[data-delete-ds]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const dsId = btn.getAttribute("data-delete-ds");
        if (!window.confirm(`Delete dataset "${dsId}" and its Parquet partitions?`)) return;
        try {
          await adminDeleteDataset(dsId);
          await refreshAdminLists();
          ctx.refreshContextChrome?.();
          showToast(`Deleted dataset ${dsId}`);
          render();
        } catch (err) {
          showToast(err.message || "Delete failed", "error");
        }
      });
    });
  }

  await tryVerifyExistingToken();
  await refreshAdminLists();
  render();

  return {
    onThemeOrLang: render,
    dispose() {},
  };
}
