"""Water-quality alerts for sites with poor class or recent deterioration."""

from __future__ import annotations

import sqlite3
from datetime import date

from backend.app.domain.classes import CLASS_RANK, ClassLabel, evaluate_week_class
from backend.app.domain.indicators import INDICATOR_CODES
from backend.app.repositories import dataset as dataset_repo
from backend.app.repositories import imputation as imputation_repo
from backend.app.repositories import measurements as measurement_repo
from backend.app.repositories import sites as site_repo
from backend.app.repositories.sites import BBox
from backend.app.schemas.alerts import AlertList, AlertMeta, AlertOut, AlertReason, AlertSeverity
from backend.app.services.values import rows_to_values

_POOR_CLASSES = frozenset(("IV", "V", "worse_than_V"))
_CRITICAL_CLASSES = frozenset(("V", "worse_than_V"))


def _site_sort_key(site_id: str) -> tuple[int, int, str]:
    try:
        return (0, int(site_id), site_id)
    except ValueError:
        return (1, 0, site_id)


def _group_recent_rows(rows: list[dict]) -> dict[str, dict[str, list[dict]]]:
    by_site: dict[str, dict[str, list[dict]]] = {}
    for row in rows:
        by_site.setdefault(row["site_id"], {}).setdefault(row["date"], []).append(row)
    return by_site


def list_alerts(conn: sqlite3.Connection, bbox: BBox | None, limit: int = 200) -> AlertList:
    """Return sites whose latest class is worse than III or deteriorated vs previous week."""
    data_end = dataset_repo.get_meta(conn).get("data_end", "")
    as_of = date.fromisoformat(data_end) if data_end else None

    sites = site_repo.list_all_sites(conn, bbox)
    recent_rows = measurement_repo.list_recent_two_reported_weeks(
        conn, [site["site_id"] for site in sites]
    )
    by_site_date = _group_recent_rows(recent_rows)
    pairs = [(sid, dt) for sid, weeks_map in by_site_date.items() for dt in weeks_map]
    imputed_by_pair = imputation_repo.list_imputed_for_site_dates(conn, pairs)

    alerts: list[AlertOut] = []
    for site in sites:
        sid = site["site_id"]
        weeks_map = by_site_date.get(sid)
        if not weeks_map:
            continue

        dates = sorted(weeks_map, reverse=True)
        latest_date_str = dates[0]
        latest_values = rows_to_values(
            weeks_map[latest_date_str],
            INDICATOR_CODES,
            imputed_by_pair.get((sid, latest_date_str), ()),
        )
        latest_wc = evaluate_week_class(latest_values)
        if latest_wc.water_class is None or latest_wc.deciding_indicator is None:
            continue

        previous_date: date | None = None
        previous_class: ClassLabel | None = None
        if len(dates) >= 2:
            prev_date_str = dates[1]
            previous_date = date.fromisoformat(prev_date_str)
            prev_values = rows_to_values(
                weeks_map[prev_date_str],
                INDICATOR_CODES,
                imputed_by_pair.get((sid, prev_date_str), ()),
            )
            previous_class = evaluate_week_class(prev_values).water_class

        reasons: list[AlertReason] = []
        if latest_wc.water_class in _POOR_CLASSES:
            reasons.append("worse_than_iii")
        if (
            previous_class is not None
            and CLASS_RANK[latest_wc.water_class] > CLASS_RANK[previous_class]
        ):
            reasons.append("class_drop")
        if not reasons:
            continue

        severity: AlertSeverity = (
            "critical" if latest_wc.water_class in _CRITICAL_CLASSES else "warning"
        )
        alerts.append(
            AlertOut(
                site_id=sid,
                site_name=site["name"],
                date=date.fromisoformat(latest_date_str),
                water_class=latest_wc.water_class,
                deciding_indicator=latest_wc.deciding_indicator,
                class_estimated=latest_wc.class_estimated,
                previous_date=previous_date,
                previous_class=previous_class,
                reasons=reasons,
                severity=severity,
                is_active=bool(data_end) and site["last_date"] == data_end,
            )
        )

    alerts.sort(
        key=lambda a: (
            0 if a.severity == "critical" else 1,
            0 if a.is_active else 1,
            -CLASS_RANK[a.water_class],
            _site_sort_key(a.site_id),
        )
    )
    total = len(alerts)
    critical = sum(1 for a in alerts if a.severity == "critical")
    return AlertList(
        data=alerts[:limit],
        meta=AlertMeta(total=total, critical=critical, warning=total - critical, as_of=as_of),
    )
