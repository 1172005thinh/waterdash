from __future__ import annotations

import sqlite3
from datetime import date

from backend.app.domain.indicators import INDICATOR_CODES
from backend.app.errors import InvalidRequestError, NotFoundError
from backend.app.repositories import dataset as dataset_repo
from backend.app.repositories import measurements as measurement_repo
from backend.app.repositories import sites as site_repo
from backend.app.repositories.sites import BBox
from backend.app.schemas.common import PageMeta
from backend.app.schemas.sites import LatestWeek, SiteDetail, SiteList, SiteOut
from backend.app.services.values import rows_to_values


def make_bbox(
    min_lon: float | None, min_lat: float | None, max_lon: float | None, max_lat: float | None
) -> BBox | None:
    """Build a bounding box; all four bounds or none must be given."""
    bounds = (min_lon, min_lat, max_lon, max_lat)
    if all(b is None for b in bounds):
        return None
    if any(b is None for b in bounds):
        raise InvalidRequestError(
            "Bounding box needs all of min_lon, min_lat, max_lon, max_lat",
            [{"field": "bbox", "message": "incomplete bounding box", "type": "value_error"}],
        )
    if min_lon > max_lon or min_lat > max_lat:  # type: ignore[operator]
        raise InvalidRequestError(
            "Bounding box minimum must not exceed maximum",
            [{"field": "bbox", "message": "min greater than max", "type": "value_error"}],
        )
    return BBox(min_lon, min_lat, max_lon, max_lat)  # type: ignore[arg-type]


def _data_end(conn: sqlite3.Connection) -> str:
    return dataset_repo.get_meta(conn).get("data_end", "")


def _to_site(row: dict, data_end: str) -> SiteOut:
    return SiteOut(**row, is_active=row["last_date"] == data_end)


def require_site(conn: sqlite3.Connection, site_id: str) -> dict:
    site = site_repo.get_site(conn, site_id)
    if site is None:
        raise NotFoundError(f"Site {site_id!r} not found")
    return site


def list_sites(conn: sqlite3.Connection, bbox: BBox | None, page: int, per_page: int) -> SiteList:
    data_end = _data_end(conn)
    rows = site_repo.list_sites(conn, bbox, limit=per_page, offset=(page - 1) * per_page)
    return SiteList(
        data=[_to_site(row, data_end) for row in rows],
        meta=PageMeta(total=site_repo.count_sites(conn, bbox), page=page, per_page=per_page),
    )


def get_site_detail(conn: sqlite3.Connection, site_id: str) -> SiteDetail:
    site = require_site(conn, site_id)
    last = date.fromisoformat(site["last_date"])
    rows = measurement_repo.list_measurements(conn, site_id, INDICATOR_CODES, last, last)
    latest = LatestWeek(date=last, values=rows_to_values(rows, INDICATOR_CODES)) if rows else None
    return SiteDetail(**_to_site(site, _data_end(conn)).model_dump(), latest=latest)
