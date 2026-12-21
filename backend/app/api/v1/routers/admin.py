"""Protected Admin endpoints for generic CSV cleaning, dataset ingestion, and config."""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, Path, Response, UploadFile, status
from pydantic import ValidationError

from backend.app.auth import AdminAuth
from backend.app.config import Settings, get_settings
from backend.app.db import DbConnection, DbWriteConnection
from backend.app.domain.standards.base import StandardId
from backend.app.errors import InvalidRequestError
from backend.app.schemas.admin import (
    CleaningConfigIn,
    CleaningReportOut,
    IngestResponseOut,
    InspectOut,
    RuleSetIn,
    RuleSetList,
    RuleSetOut,
)
from backend.app.schemas.common import ERROR_RESPONSES
from backend.app.schemas.standards import AppConfigOut, AppConfigUpdate
from backend.app.services import admin as admin_service
from backend.app.services import config as config_service

router = APIRouter(prefix="/admin", tags=["admin"])

DatasetSlug = Annotated[
    str, Path(min_length=1, max_length=64, pattern=r"^[a-z0-9][a-z0-9_-]{0,62}$")
]
RuleSetSlug = Annotated[
    str, Path(min_length=1, max_length=64, pattern=r"^[a-z0-9][a-z0-9_-]{0,62}$")
]


def _parse_cleaning_config(config_json: str) -> CleaningConfigIn:
    try:
        return CleaningConfigIn.model_validate_json(config_json)
    except ValidationError as exc:
        details = [
            {
                "field": ".".join(str(p) for p in err["loc"]),
                "message": err["msg"],
                "type": err["type"],
            }
            for err in exc.errors()
        ]
        raise InvalidRequestError("Invalid cleaning configuration JSON.", details) from exc


@router.get("/ping")
def admin_ping(_: AdminAuth) -> dict[str, str]:
    """Verify Admin token without modifying state."""
    return {"status": "ok"}


@router.post(
    "/cleaning/inspect",
    response_model=InspectOut,
    responses=ERROR_RESPONSES,
)
async def inspect_csv(
    _: AdminAuth,
    settings: Annotated[Settings, Depends(get_settings)],
    file: Annotated[UploadFile, File(...)],
) -> InspectOut:
    """Inspect an arbitrary uploaded CSV and suggest schema mapping and cleaning rules."""
    raw_bytes = await admin_service.read_upload_bytes(file, settings.max_upload_mb)
    return admin_service.inspect_upload(raw_bytes)


@router.post(
    "/cleaning/preview",
    response_model=CleaningReportOut,
    responses=ERROR_RESPONSES,
)
async def preview_cleaning(
    _: AdminAuth,
    settings: Annotated[Settings, Depends(get_settings)],
    file: Annotated[UploadFile, File(...)],
    config_json: Annotated[str, Form(...)],
) -> CleaningReportOut:
    """Dry-run user-defined cleaning rules against an uploaded CSV without storing it."""
    raw_bytes = await admin_service.read_upload_bytes(file, settings.max_upload_mb)
    cfg = _parse_cleaning_config(config_json)
    return admin_service.preview_cleaning(raw_bytes, cfg)


@router.post(
    "/cleaning/export",
    response_class=Response,
    responses=ERROR_RESPONSES,
)
async def export_cleaned(
    _: AdminAuth,
    settings: Annotated[Settings, Depends(get_settings)],
    file: Annotated[UploadFile, File(...)],
    config_json: Annotated[str, Form(...)],
    export_format: Annotated[Literal["csv", "parquet"], Form(alias="format")] = "csv",
) -> Response:
    """Clean an arbitrary CSV with custom rules and download as safe CSV or Snappy Parquet."""
    raw_bytes = await admin_service.read_upload_bytes(file, settings.max_upload_mb)
    cfg = _parse_cleaning_config(config_json)
    content, media_type, filename = admin_service.export_cleaned(
        raw_bytes, cfg, fmt=export_format, original_filename=file.filename or "dataset.csv"
    )
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post(
    "/datasets/ingest",
    response_model=IngestResponseOut,
    status_code=status.HTTP_201_CREATED,
    responses=ERROR_RESPONSES,
)
async def ingest_dataset(
    _: AdminAuth,
    conn: DbWriteConnection,
    settings: Annotated[Settings, Depends(get_settings)],
    file: Annotated[UploadFile, File(...)],
    dataset_id: Annotated[str, Form(...)],
    name: Annotated[str, Form(min_length=1, max_length=160)],
    config_json: Annotated[str, Form(...)],
    description: Annotated[str, Form(max_length=500)] = "",
    source: Annotated[str, Form(max_length=160)] = "",
    citation: Annotated[str, Form(max_length=500)] = "",
    default_standard: Annotated[StandardId, Form()] = "vn_wqi",
    run_impute: Annotated[bool, Form()] = True,
) -> IngestResponseOut:
    """Clean and ingest a custom CSV dataset into PostgreSQL and Hive-partitioned Parquet."""
    raw_bytes = await admin_service.read_upload_bytes(file, settings.max_upload_mb)
    cfg = _parse_cleaning_config(config_json)
    return admin_service.ingest_dataset(
        conn,
        settings,
        raw_bytes,
        dataset_id=dataset_id.strip(),
        name=name.strip(),
        description=description.strip(),
        source=source.strip(),
        citation=citation.strip(),
        default_standard=default_standard,
        config_in=cfg,
        run_impute=run_impute,
    )


@router.delete(
    "/datasets/{dataset_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=ERROR_RESPONSES,
)
def delete_dataset(
    _: AdminAuth,
    conn: DbWriteConnection,
    settings: Annotated[Settings, Depends(get_settings)],
    dataset_id: DatasetSlug,
) -> Response:
    """Delete a custom dataset from the database and its Parquet partitions."""
    admin_service.delete_dataset(conn, settings, dataset_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/rule-sets", response_model=RuleSetList, responses=ERROR_RESPONSES)
def list_rule_sets(_: AdminAuth, conn: DbConnection) -> RuleSetList:
    """List reusable Admin cleaning rule presets."""
    return admin_service.list_rule_sets(conn)


@router.post(
    "/rule-sets",
    response_model=RuleSetOut,
    status_code=status.HTTP_201_CREATED,
    responses=ERROR_RESPONSES,
)
def save_rule_set(_: AdminAuth, conn: DbWriteConnection, payload: RuleSetIn) -> RuleSetOut:
    """Create or update a reusable cleaning rule preset."""
    return admin_service.upsert_rule_set(conn, payload)


@router.delete(
    "/rule-sets/{rule_set_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=ERROR_RESPONSES,
)
def delete_rule_set(
    _: AdminAuth, conn: DbWriteConnection, rule_set_id: RuleSetSlug
) -> Response:
    """Remove a saved cleaning rule preset."""
    admin_service.delete_rule_set(conn, rule_set_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/config", response_model=AppConfigOut, responses=ERROR_RESPONSES)
def update_config(
    _: AdminAuth,
    conn: DbWriteConnection,
    settings: Annotated[Settings, Depends(get_settings)],
    payload: AppConfigUpdate,
) -> AppConfigOut:
    """Persist system-wide default dataset, evaluation standard, and VN_WQI settings."""
    return config_service.update_app_config(conn, payload, settings)
