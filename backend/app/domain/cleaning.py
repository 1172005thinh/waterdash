"""Generic user-configurable CSV cleaning engine for arbitrary datasets (wide or long)."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from typing import Any, Literal

import numpy as np
import pandas as pd

from backend.app.domain.indicators import INDICATORS
from backend.app.domain.standards.base import canonical_indicator

TableFormat = Literal["wide", "long"]
InvalidAction = Literal["null", "drop"]
NonNumericAction = Literal["invalid", "drop"]

# Sensible default cleaning bounds suggested during inspection for common water indicators.
DEFAULT_RULE_HINTS: dict[str, dict[str, Any]] = {
    "pH": {"invalid_min": 2.0, "invalid_max": 13.0, "suspect_min": 5.0, "suspect_max": 10.0},
    "DO": {"invalid_min": 0.0, "invalid_max": 25.0, "suspect_max": 20.0, "zero_is_suspect": True},
    "CODMn": {"invalid_min": 0.0, "suspect_max": 50.0, "zero_is_suspect": True},
    "COD": {"invalid_min": 0.0, "invalid_max": 1000.0, "suspect_max": 200.0},
    "BOD5": {"invalid_min": 0.0, "invalid_max": 500.0, "suspect_max": 100.0},
    "NH4N": {"invalid_min": 0.0, "invalid_max": 100.0, "suspect_max": 30.0},
    "NO3N": {"invalid_min": 0.0, "invalid_max": 200.0, "suspect_max": 50.0},
    "NO2N": {"invalid_min": 0.0, "invalid_max": 50.0, "suspect_max": 5.0},
    "PO4P": {"invalid_min": 0.0, "invalid_max": 50.0, "suspect_max": 10.0},
    "Coliform": {"invalid_min": 0.0, "invalid_max": 1_000_000.0, "suspect_max": 100_000.0},
    "Ecoli": {"invalid_min": 0.0, "invalid_max": 500_000.0, "suspect_max": 50_000.0},
    "Temp": {"invalid_min": 0.0, "invalid_max": 50.0, "suspect_min": 2.0, "suspect_max": 42.0},
}

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


@dataclass(frozen=True)
class ColumnRule:
    column: str
    invalid_min: float | None = None
    invalid_max: float | None = None
    suspect_min: float | None = None
    suspect_max: float | None = None
    zero_is_suspect: bool = False
    invalid_action: InvalidAction = "null"

    def evaluate(self, value: float) -> Literal["ok", "suspect", "invalid"]:
        if not np.isfinite(value):
            return "invalid"
        if (self.invalid_min is not None and value < self.invalid_min) or (
            self.invalid_max is not None and value > self.invalid_max
        ):
            return "invalid"
        if (
            (self.zero_is_suspect and value == 0.0)
            or (self.suspect_min is not None and value < self.suspect_min)
            or (self.suspect_max is not None and value > self.suspect_max)
        ):
            return "suspect"
        return "ok"


@dataclass(frozen=True)
class CleaningConfig:
    format: TableFormat = "wide"
    site_id_col: str | None = None
    site_name_col: str | None = None
    date_col: str | None = None
    date_format: str = "auto"
    lon_col: str | None = None
    lat_col: str | None = None
    source_col: str | None = None
    indicator_col: str | None = None
    value_col: str | None = None
    value_columns: tuple[str, ...] = ()
    rules: tuple[ColumnRule, ...] = ()
    drop_duplicates: bool = True
    dedup_keys: tuple[str, ...] = ()
    strip_whitespace: bool = True
    coerce_non_numeric: NonNumericAction = "invalid"


@dataclass
class CleaningReport:
    total_rows_in: int
    total_rows_out: int
    duplicates_removed: int
    invalid_date_rows_dropped: int
    invalid_value_rows_dropped: int
    counts: dict[str, int]
    by_column: dict[str, dict[str, int]]
    issue_samples: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class CleanedResult:
    cleaned_df: pd.DataFrame
    long_df: pd.DataFrame | None
    report: CleaningReport


def decode_csv_bytes(raw_bytes: bytes) -> tuple[str, str]:
    """Decode CSV bytes trying UTF-8 BOM, UTF-8, then Latin-1, and detect delimiter."""
    text: str | None = None
    for enc in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            text = raw_bytes.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None or not text.strip():
        raise ValueError("Uploaded CSV file is empty or unreadable.")

    sample = text[:4096]
    delimiter = ","
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        delimiter = dialect.delimiter
    except csv.Error:
        if sample.count(";") > sample.count(",") and "\n" in sample:
            delimiter = ";"
    return text, delimiter


def read_raw_csv(raw_bytes: bytes) -> tuple[pd.DataFrame, str]:
    text, delimiter = decode_csv_bytes(raw_bytes)
    df = pd.read_csv(io.StringIO(text), sep=delimiter, dtype=str, keep_default_na=True)
    if df.empty or len(df.columns) == 0:
        raise ValueError("CSV contains no data rows or columns.")
    df.columns = [str(c).strip() for c in df.columns]
    return df, delimiter


def _guess_column(columns: list[str], candidates: tuple[str, ...]) -> str | None:
    lower_map = {c.lower(): c for c in columns}
    for cand in candidates:
        if cand in lower_map:
            return lower_map[cand]
    for col in columns:
        low = col.lower()
        for cand in candidates:
            if cand in low:
                return col
    return None


def inspect_csv_bytes(raw_bytes: bytes) -> dict[str, Any]:
    """Inspect an arbitrary CSV file and suggest column mappings and default cleaning rules."""
    df, delimiter = read_raw_csv(raw_bytes)
    cols = list(df.columns)

    col_profiles: list[dict[str, Any]] = []
    numeric_cols: list[str] = []
    for col in cols:
        series = df[col]
        non_empty = series.dropna().astype(str).str.strip()
        non_empty = non_empty[non_empty != ""]
        n_non_empty = len(non_empty)
        n_missing = len(df) - n_non_empty
        nums = pd.to_numeric(non_empty, errors="coerce")
        numeric_ratio = float(nums.notna().mean()) if n_non_empty else 0.0
        inferred = "numeric" if numeric_ratio >= 0.7 and n_non_empty > 0 else "text"
        if inferred == "numeric":
            numeric_cols.append(col)
        valid_nums = nums.dropna()
        col_profiles.append(
            {
                "name": col,
                "inferred_type": inferred,
                "non_empty": n_non_empty,
                "missing": n_missing,
                "unique": int(non_empty.nunique()),
                "min": round(float(valid_nums.min()), 4) if not valid_nums.empty else None,
                "max": round(float(valid_nums.max()), 4) if not valid_nums.empty else None,
                "canonical_indicator": canonical_indicator(col),
            }
        )

    site_id_col = _guess_column(
        cols, ("site_id", "monitoringlocationidentifier", "station_id", "station", "site")
    )
    site_name_col = _guess_column(
        cols, ("site_name", "name", "monitoringlocationdescriptiontext", "station_name", "location")
    )
    date_col = _guess_column(cols, ("date", "monitoringdate", "sampled_at", "timestamp", "time"))
    lon_col = _guess_column(cols, ("longitude", "longitudemeasure_wgs84", "lon", "lng"))
    lat_col = _guess_column(cols, ("latitude", "latitudemeasure_wgs84", "lat"))
    source_col = _guess_column(cols, ("source", "sourceprovider", "provider", "agency"))
    indicator_col = _guess_column(cols, ("indicator", "indicatorsname", "parameter", "metric"))
    value_col = _guess_column(cols, ("value", "val", "reading", "measurement"))

    detected_format: TableFormat = (
        "long" if (indicator_col is not None and value_col is not None) else "wide"
    )

    meta_cols = {
        c
        for c in (site_id_col, site_name_col, date_col, lon_col, lat_col, source_col)
        if c is not None
    }
    suggested_value_cols: list[str] = []
    suggested_rules: list[dict[str, Any]] = []

    if detected_format == "long" and indicator_col is not None:
        raw_inds = sorted(
            {str(v).strip() for v in df[indicator_col].dropna().unique() if str(v).strip()}
        )
        for ind in raw_inds[:30]:
            canon = canonical_indicator(ind)
            hint = DEFAULT_RULE_HINTS.get(canon, {})
            if not hint and canon in INDICATORS:
                spec = INDICATORS[canon]
                hint = {
                    "invalid_min": spec.invalid_min,
                    "invalid_max": spec.invalid_max,
                    "suspect_min": spec.suspect_min,
                    "suspect_max": spec.suspect_max,
                    "zero_is_suspect": spec.zero_is_suspect,
                }
            suggested_rules.append({"column": ind, "invalid_action": "null", **hint})
    else:
        for col in numeric_cols:
            if col in meta_cols:
                continue
            suggested_value_cols.append(col)
            canon = canonical_indicator(col)
            hint = DEFAULT_RULE_HINTS.get(canon, {})
            suggested_rules.append({"column": col, "invalid_action": "null", **hint})

    sample_rows = df.head(15).fillna("").to_dict(orient="records")
    return {
        "row_count": len(df),
        "column_count": len(cols),
        "delimiter": delimiter,
        "detected_format": detected_format,
        "columns": col_profiles,
        "suggested_mapping": {
            "format": detected_format,
            "site_id_col": site_id_col,
            "site_name_col": site_name_col,
            "date_col": date_col,
            "lon_col": lon_col,
            "lat_col": lat_col,
            "source_col": source_col,
            "indicator_col": indicator_col,
            "value_col": value_col,
            "value_columns": suggested_value_cols,
        },
        "suggested_rules": suggested_rules,
        "sample_rows": sample_rows,
    }


def _parse_dates(series: pd.Series, date_format: str) -> pd.Series:
    cleaned = series.astype(str).str.strip()
    if date_format and date_format != "auto":
        return pd.to_datetime(cleaned, format=date_format, errors="coerce")
    parsed = pd.to_datetime(cleaned, format="ISO8601", errors="coerce")
    if parsed.isna().mean() > 0.3:
        alt = pd.to_datetime(cleaned, dayfirst=True, errors="coerce")
        if alt.notna().sum() > parsed.notna().sum():
            parsed = alt
    return parsed


def _sanitize_formula_cell(val: Any) -> Any:
    """Neutralize Excel/Sheets formula injection when exporting user-supplied CSV text."""
    if isinstance(val, str) and val and val[0] in _FORMULA_PREFIXES:
        return "'" + val
    return val


def dataframe_to_safe_csv_bytes(df: pd.DataFrame) -> bytes:
    safe = df.copy()
    for col in safe.columns:
        if pd.api.types.is_string_dtype(safe[col]) or safe[col].dtype == object:
            safe[col] = safe[col].map(_sanitize_formula_cell)
    return safe.to_csv(index=False, lineterminator="\n").encode("utf-8-sig")


def clean_csv_dataframe(raw_df: pd.DataFrame, config: CleaningConfig) -> CleanedResult:
    """Apply user-defined cleaning rules to any wide- or long-form DataFrame."""
    df = raw_df.copy()
    total_in = len(df)
    if config.strip_whitespace:
        for col in df.columns:
            df[col] = df[col].map(lambda v: v.strip() if isinstance(v, str) else v)

    df["_orig_row"] = np.arange(2, total_in + 2)  # 1-based CSV line number including header

    # Optional date normalization
    invalid_date_dropped = 0
    if config.date_col:
        if config.date_col not in df.columns:
            raise ValueError(f"Date column {config.date_col!r} not found in CSV.")
        parsed_dates = _parse_dates(df[config.date_col], config.date_format)
        bad_mask = parsed_dates.isna()
        invalid_date_dropped = int(bad_mask.sum())
        df = df.loc[~bad_mask].copy()
        df[config.date_col] = parsed_dates.loc[~bad_mask].dt.strftime("%Y-%m-%d")

    # Optional deduplication
    duplicates_removed = 0
    if config.drop_duplicates:
        keys = [k for k in config.dedup_keys if k in df.columns]
        if not keys:
            if (
                config.format == "long"
                and config.site_id_col
                and config.date_col
                and config.indicator_col
            ):
                keys = [config.site_id_col, config.date_col, config.indicator_col]
            elif config.format == "wide" and config.site_id_col and config.date_col:
                keys = [config.site_id_col, config.date_col]
            else:
                keys = [c for c in df.columns if c != "_orig_row"]
        before = len(df)
        df = df.drop_duplicates(subset=keys, keep="first").copy()
        duplicates_removed = before - len(df)

    rule_map = {r.column: r for r in config.rules}
    counts = {"ok": 0, "suspect": 0, "invalid": 0, "missing": 0}
    by_column: dict[str, dict[str, int]] = {}
    issues: list[dict[str, Any]] = []
    max_issues = 50
    rows_to_drop: set[int] = set()

    def _record_col(col_name: str, flag: str) -> None:
        counts[flag] += 1
        bucket = by_column.setdefault(col_name, {"ok": 0, "suspect": 0, "invalid": 0, "missing": 0})
        bucket[flag] += 1

    def _add_issue(orig_row: int, col_name: str, raw_val: Any, flag: str, reason: str) -> None:
        if len(issues) < max_issues:
            issues.append(
                {
                    "row_number": int(orig_row),
                    "column": col_name,
                    "raw_value": "" if pd.isna(raw_val) else str(raw_val),
                    "flag": flag,
                    "reason": reason,
                }
            )

    def _describe_reason(rule: ColumnRule, num_val: float, flag: str) -> str:
        if flag == "invalid":
            if rule.invalid_min is not None and num_val < rule.invalid_min:
                return f"value {num_val:g} < invalid_min ({rule.invalid_min:g})"
            if rule.invalid_max is not None and num_val > rule.invalid_max:
                return f"value {num_val:g} > invalid_max ({rule.invalid_max:g})"
            return "invalid numeric value"
        if rule.zero_is_suspect and num_val == 0.0:
            return "zero flagged as suspect"
        if rule.suspect_min is not None and num_val < rule.suspect_min:
            return f"value {num_val:g} < suspect_min ({rule.suspect_min:g})"
        if rule.suspect_max is not None and num_val > rule.suspect_max:
            return f"value {num_val:g} > suspect_max ({rule.suspect_max:g})"
        return "suspect value"

    long_records: list[dict[str, Any]] = []

    if config.format == "long":
        if not config.indicator_col or not config.value_col:
            raise ValueError("Long-form cleaning requires indicator_col and value_col.")
        if config.indicator_col not in df.columns or config.value_col not in df.columns:
            raise ValueError("Configured indicator_col or value_col not found in CSV.")

        flags_col: list[str] = []
        cleaned_vals: list[float | None] = []
        raw_vals_num: list[float | None] = []

        for idx, row in df.iterrows():
            ind = str(row[config.indicator_col]).strip()
            raw_str = row[config.value_col]
            orig_row = int(row["_orig_row"])
            if pd.isna(raw_str) or str(raw_str).strip() == "":
                _record_col(ind, "missing")
                flags_col.append("missing")
                cleaned_vals.append(None)
                raw_vals_num.append(None)
                continue
            try:
                num = float(str(raw_str).strip())
            except ValueError:
                _record_col(ind, "invalid")
                _add_issue(orig_row, ind, raw_str, "invalid", "non-numeric value")
                flags_col.append("invalid")
                cleaned_vals.append(None)
                raw_vals_num.append(None)
                if config.coerce_non_numeric == "drop":
                    rows_to_drop.add(idx)
                continue

            rule = rule_map.get(ind) or rule_map.get(canonical_indicator(ind)) or ColumnRule(ind)
            flag = rule.evaluate(num)
            _record_col(ind, flag)
            raw_vals_num.append(num)
            if flag == "invalid":
                _add_issue(orig_row, ind, num, flag, _describe_reason(rule, num, flag))
                cleaned_vals.append(None)
                if rule.invalid_action == "drop":
                    rows_to_drop.add(idx)
            else:
                if flag == "suspect":
                    _add_issue(orig_row, ind, num, flag, _describe_reason(rule, num, flag))
                cleaned_vals.append(num)
            flags_col.append(flag)

        df["raw_value"] = raw_vals_num
        df[config.value_col] = cleaned_vals
        df["quality_flag"] = flags_col
        invalid_rows_dropped = len(rows_to_drop)
        if rows_to_drop:
            df = df.drop(index=list(rows_to_drop)).copy()

        # Build normalized long frame when site_id and date are mapped.
        if config.site_id_col and config.date_col and config.site_id_col in df.columns:
            for _, row in df.iterrows():
                if row["quality_flag"] == "missing" or pd.isna(row["raw_value"]):
                    continue
                long_records.append(
                    {
                        "site_id": str(row[config.site_id_col]),
                        "site_name": (
                            str(row[config.site_name_col])
                            if config.site_name_col and config.site_name_col in df.columns
                            else str(row[config.site_id_col])
                        ),
                        "date": str(row[config.date_col]),
                        "indicator": canonical_indicator(str(row[config.indicator_col])),
                        "value": (
                            None
                            if pd.isna(row[config.value_col])
                            else float(row[config.value_col])
                        ),
                        "raw_value": float(row["raw_value"]),
                        "quality_flag": str(row["quality_flag"]),
                        "longitude": (
                            float(row[config.lon_col])
                            if config.lon_col
                            and config.lon_col in df.columns
                            and pd.notna(row[config.lon_col])
                            else None
                        ),
                        "latitude": (
                            float(row[config.lat_col])
                            if config.lat_col
                            and config.lat_col in df.columns
                            and pd.notna(row[config.lat_col])
                            else None
                        ),
                        "source": (
                            str(row[config.source_col])
                            if config.source_col
                            and config.source_col in df.columns
                            and pd.notna(row[config.source_col])
                            else "Admin Upload"
                        ),
                    }
                )
    else:
        target_cols = [c for c in config.value_columns if c in df.columns]
        if not target_cols:
            target_cols = [r.column for r in config.rules if r.column in df.columns]
        if not target_cols:
            raise ValueError("Select at least one value column or rule column to clean.")

        per_col_cleaned: dict[str, list[float | None]] = {c: [] for c in target_cols}
        per_col_flags: dict[str, list[str]] = {c: [] for c in target_cols}
        per_col_raw: dict[str, list[float | None]] = {c: [] for c in target_cols}

        for idx, row in df.iterrows():
            orig_row = int(row["_orig_row"])
            for col in target_cols:
                raw_str = row[col]
                if pd.isna(raw_str) or str(raw_str).strip() == "":
                    _record_col(col, "missing")
                    per_col_cleaned[col].append(None)
                    per_col_flags[col].append("missing")
                    per_col_raw[col].append(None)
                    continue
                try:
                    num = float(str(raw_str).strip())
                except ValueError:
                    _record_col(col, "invalid")
                    _add_issue(orig_row, col, raw_str, "invalid", "non-numeric value")
                    per_col_cleaned[col].append(None)
                    per_col_flags[col].append("invalid")
                    per_col_raw[col].append(None)
                    if config.coerce_non_numeric == "drop":
                        rows_to_drop.add(idx)
                    continue

                rule = rule_map.get(col) or ColumnRule(col)
                flag = rule.evaluate(num)
                _record_col(col, flag)
                per_col_raw[col].append(num)
                if flag == "invalid":
                    _add_issue(orig_row, col, num, flag, _describe_reason(rule, num, flag))
                    per_col_cleaned[col].append(None)
                    if rule.invalid_action == "drop":
                        rows_to_drop.add(idx)
                else:
                    if flag == "suspect":
                        _add_issue(orig_row, col, num, flag, _describe_reason(rule, num, flag))
                    per_col_cleaned[col].append(num)
                per_col_flags[col].append(flag)

        for col in target_cols:
            df[col] = per_col_cleaned[col]
            df[f"{col}__raw"] = per_col_raw[col]
            df[f"{col}__flag"] = per_col_flags[col]

        invalid_rows_dropped = len(rows_to_drop)
        if rows_to_drop:
            df = df.drop(index=list(rows_to_drop)).copy()

        if config.site_id_col and config.date_col and config.site_id_col in df.columns:
            for _, row in df.iterrows():
                lon_val = None
                lat_val = None
                if config.lon_col and config.lon_col in df.columns:
                    lon_num = pd.to_numeric(row[config.lon_col], errors="coerce")
                    lon_val = None if pd.isna(lon_num) else float(lon_num)
                if config.lat_col and config.lat_col in df.columns:
                    lat_num = pd.to_numeric(row[config.lat_col], errors="coerce")
                    lat_val = None if pd.isna(lat_num) else float(lat_num)
                site_name = (
                    str(row[config.site_name_col])
                    if config.site_name_col
                    and config.site_name_col in df.columns
                    and pd.notna(row[config.site_name_col])
                    else str(row[config.site_id_col])
                )
                source_val = (
                    str(row[config.source_col])
                    if config.source_col
                    and config.source_col in df.columns
                    and pd.notna(row[config.source_col])
                    else "Admin Upload"
                )
                for col in target_cols:
                    flag = row[f"{col}__flag"]
                    raw_num = row[f"{col}__raw"]
                    if flag == "missing" or pd.isna(raw_num):
                        continue
                    long_records.append(
                        {
                            "site_id": str(row[config.site_id_col]),
                            "site_name": site_name,
                            "date": str(row[config.date_col]),
                            "indicator": canonical_indicator(col),
                            "value": None if pd.isna(row[col]) else float(row[col]),
                            "raw_value": float(raw_num),
                            "quality_flag": str(flag),
                            "longitude": lon_val,
                            "latitude": lat_val,
                            "source": source_val,
                        }
                    )

    cleaned_export = df.drop(columns=["_orig_row"], errors="ignore")
    long_df = pd.DataFrame.from_records(long_records) if long_records else None
    report = CleaningReport(
        total_rows_in=total_in,
        total_rows_out=len(cleaned_export),
        duplicates_removed=duplicates_removed,
        invalid_date_rows_dropped=invalid_date_dropped,
        invalid_value_rows_dropped=invalid_rows_dropped,
        counts=counts,
        by_column=by_column,
        issue_samples=issues,
    )
    return CleanedResult(cleaned_df=cleaned_export, long_df=long_df, report=report)
