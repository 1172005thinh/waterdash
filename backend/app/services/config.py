"""System configuration, dataset resolution, and standard evaluation helpers."""

from __future__ import annotations

import json

from sqlalchemy import Connection

from backend.app.config import Settings, get_settings
from backend.app.db import DEFAULT_DATASET_ID
from backend.app.domain.indicators import INDICATOR_CODES
from backend.app.domain.standards.base import (
    STANDARD_IDS,
    EvaluationConfig,
    StandardEvaluation,
    StandardId,
)
from backend.app.errors import NotFoundError
from backend.app.repositories import app_settings as app_settings_repo
from backend.app.repositories import dataset as dataset_repo
from backend.app.repositories import measurements as measurement_repo
from backend.app.schemas.standards import AppConfigOut, AppConfigUpdate, EvaluationOut


def to_evaluation_out(ev: StandardEvaluation) -> EvaluationOut:
    return EvaluationOut(
        standard=ev.standard,
        score=ev.score,
        level_code=ev.level_code,
        level_rank=ev.level_rank,
        level_label_en=ev.level_label_en,
        level_label_vi=ev.level_label_vi,
        color_hex=ev.color_hex,
        deciding_indicator=ev.deciding_indicator,
        is_poor=ev.is_poor,
        is_critical=ev.is_critical,
        estimated=ev.estimated,
        partial=ev.partial,
        note=ev.note,
    )


def _dataset_exists(conn: Connection, dataset_id: str) -> bool:
    if dataset_repo.get_dataset_record(conn, dataset_id) is not None:
        return True
    return bool(dataset_repo.get_meta(conn, dataset_id))


def resolve_dataset_id(conn: Connection, requested: str | None = None) -> str:
    """Resolve explicit dataset_id, or persisted active dataset, or default."""
    if requested:
        if not _dataset_exists(conn, requested):
            raise NotFoundError(f"Dataset {requested!r} not found")
        return requested

    saved = app_settings_repo.get_all_settings(conn).get("active_dataset_id")
    if saved and _dataset_exists(conn, saved):
        return saved
    if _dataset_exists(conn, DEFAULT_DATASET_ID):
        return DEFAULT_DATASET_ID
    catalog = dataset_repo.list_datasets(conn)
    if catalog:
        return str(catalog[0]["dataset_id"])
    return DEFAULT_DATASET_ID


def get_dataset_indicators(conn: Connection, dataset_id: str) -> list[str]:
    """Return ordered list of indicator codes available in a dataset."""
    record = dataset_repo.get_dataset_record(conn, dataset_id)
    if record and record.get("indicators_json"):
        try:
            parsed = json.loads(record["indicators_json"])
            if isinstance(parsed, list) and parsed:
                return [str(x) for x in parsed]
        except json.JSONDecodeError:
            pass
    if dataset_id == DEFAULT_DATASET_ID:
        return list(INDICATOR_CODES)
    distinct = measurement_repo.list_distinct_indicators(conn, dataset_id)
    return distinct if distinct else list(INDICATOR_CODES)


def get_dataset_cadence(conn: Connection, dataset_id: str) -> str:
    record = dataset_repo.get_dataset_record(conn, dataset_id)
    if record and record.get("cadence"):
        return str(record["cadence"])
    return "weekly"


def resolve_eval_config(
    conn: Connection,
    dataset_id: str,
    standard: StandardId | None = None,
    default_temp_c: float | None = None,
    allow_partial: bool | None = None,
    settings: Settings | None = None,
) -> EvaluationConfig:
    """Build EvaluationConfig from query params -> persisted settings -> dataset default."""
    cfg_settings = settings or get_settings()
    stored = app_settings_repo.get_all_settings(conn)

    resolved_std: StandardId
    if standard is not None:
        resolved_std = standard
    elif stored.get("active_standard") in STANDARD_IDS:
        resolved_std = stored["active_standard"]  # type: ignore[assignment]
    else:
        record = dataset_repo.get_dataset_record(conn, dataset_id)
        ds_std = record.get("default_standard") if record else None
        if ds_std in STANDARD_IDS:
            resolved_std = ds_std  # type: ignore[assignment]
        elif cfg_settings.default_standard in STANDARD_IDS:
            resolved_std = cfg_settings.default_standard  # type: ignore[assignment]
        else:
            resolved_std = "gb3838"

    if default_temp_c is not None:
        temp_c = default_temp_c
    else:
        try:
            temp_c = float(stored.get("vn_wqi_default_temp_c", "25.0"))
        except ValueError:
            temp_c = 25.0

    if allow_partial is not None:
        partial_flag = allow_partial
    else:
        partial_flag = stored.get("vn_wqi_allow_partial", "true").lower() != "false"

    return EvaluationConfig(
        standard=resolved_std,
        default_temp_c=temp_c,
        allow_partial=partial_flag,
    )


def get_app_config(conn: Connection, settings: Settings) -> AppConfigOut:
    active_ds = resolve_dataset_id(conn)
    eval_cfg = resolve_eval_config(conn, active_ds, settings=settings)
    return AppConfigOut(
        active_dataset_id=active_ds,
        active_standard=eval_cfg.standard,
        vn_wqi_default_temp_c=eval_cfg.default_temp_c,
        vn_wqi_allow_partial=eval_cfg.allow_partial,
        database_backend=conn.dialect.name,
        parquet_enabled=True,
    )


def update_app_config(
    conn: Connection, patch: AppConfigUpdate, settings: Settings
) -> AppConfigOut:
    to_save: dict[str, str] = {}
    if patch.active_dataset_id is not None:
        if not _dataset_exists(conn, patch.active_dataset_id):
            raise NotFoundError(f"Dataset {patch.active_dataset_id!r} not found")
        to_save["active_dataset_id"] = patch.active_dataset_id
    if patch.active_standard is not None:
        to_save["active_standard"] = patch.active_standard
    if patch.vn_wqi_default_temp_c is not None:
        to_save["vn_wqi_default_temp_c"] = f"{patch.vn_wqi_default_temp_c:g}"
    if patch.vn_wqi_allow_partial is not None:
        to_save["vn_wqi_allow_partial"] = "true" if patch.vn_wqi_allow_partial else "false"
    if to_save:
        app_settings_repo.set_settings(conn, to_save)
    return get_app_config(conn, settings)
