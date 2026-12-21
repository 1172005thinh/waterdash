"""Water-quality alerts for sites with poor quality or recent deterioration (multi-standard)."""

from __future__ import annotations

from datetime import date

from sqlalchemy import Connection

from backend.app.domain.classes import CLASS_RANK, ClassLabel, evaluate_week_class
from backend.app.domain.standards import StandardId, evaluate_water_quality
from backend.app.repositories import dataset as dataset_repo
from backend.app.repositories import imputation as imputation_repo
from backend.app.repositories import measurements as measurement_repo
from backend.app.repositories import sites as site_repo
from backend.app.repositories.sites import BBox
from backend.app.schemas.alerts import AlertList, AlertMeta, AlertOut, AlertReason, AlertSeverity
from backend.app.services.config import (
    get_dataset_indicators,
    resolve_dataset_id,
    resolve_eval_config,
    to_evaluation_out,
)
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


def list_alerts(
    conn: Connection,
    bbox: BBox | None,
    limit: int = 200,
    *,
    dataset_id: str | None = None,
    standard: StandardId | None = None,
    default_temp_c: float | None = None,
    allow_partial: bool | None = None,
) -> AlertList:
    """Return sites whose latest evaluation is poor or deteriorated vs previous reported date."""
    ds_id = resolve_dataset_id(conn, dataset_id)
    eval_cfg = resolve_eval_config(conn, ds_id, standard, default_temp_c, allow_partial)
    indicators = get_dataset_indicators(conn, ds_id)

    data_end = dataset_repo.get_meta(conn, ds_id).get("data_end", "")
    as_of = date.fromisoformat(data_end) if data_end else None

    sites = site_repo.list_all_sites(conn, bbox, dataset_id=ds_id)
    recent_rows = measurement_repo.list_recent_two_reported_weeks(
        conn, [site["site_id"] for site in sites], dataset_id=ds_id
    )
    by_site_date = _group_recent_rows(recent_rows)
    pairs = [(sid, dt) for sid, weeks_map in by_site_date.items() for dt in weeks_map]
    imputed_by_pair = imputation_repo.list_imputed_for_site_dates(conn, pairs, dataset_id=ds_id)

    alerts_with_rank: list[tuple[int, AlertOut]] = []
    for site in sites:
        sid = site["site_id"]
        weeks_map = by_site_date.get(sid)
        if not weeks_map:
            continue

        dates = sorted(weeks_map, reverse=True)
        latest_date_str = dates[0]
        latest_values = rows_to_values(
            weeks_map[latest_date_str],
            indicators,
            imputed_by_pair.get((sid, latest_date_str), ()),
        )
        latest_wc = evaluate_week_class(latest_values)
        latest_ev = evaluate_water_quality(latest_values, eval_cfg)

        previous_date: date | None = None
        previous_class: ClassLabel | None = None
        prev_ev = None
        if len(dates) >= 2:
            prev_date_str = dates[1]
            previous_date = date.fromisoformat(prev_date_str)
            prev_values = rows_to_values(
                weeks_map[prev_date_str],
                indicators,
                imputed_by_pair.get((sid, prev_date_str), ()),
            )
            previous_class = evaluate_week_class(prev_values).water_class
            prev_ev = evaluate_water_quality(prev_values, eval_cfg)

        reasons: list[AlertReason] = []
        severity: AlertSeverity
        rank_for_sort: int

        if eval_cfg.standard == "gb3838":
            if latest_wc.water_class is None or latest_wc.deciding_indicator is None:
                continue
            if latest_wc.water_class in _POOR_CLASSES:
                reasons.append("worse_than_iii")
            if (
                previous_class is not None
                and CLASS_RANK[latest_wc.water_class] > CLASS_RANK[previous_class]
            ):
                reasons.append("class_drop")
            if not reasons:
                continue
            severity = "critical" if latest_wc.water_class in _CRITICAL_CLASSES else "warning"
            rank_for_sort = CLASS_RANK[latest_wc.water_class]
        else:
            if latest_ev.level_code is None or latest_ev.level_rank is None:
                continue
            if latest_ev.is_poor:
                reasons.append("poor_quality")
            if (
                prev_ev is not None
                and prev_ev.level_rank is not None
                and latest_ev.level_rank > prev_ev.level_rank
            ):
                reasons.append("quality_drop")
            if not reasons:
                continue
            severity = "critical" if latest_ev.is_critical else "warning"
            rank_for_sort = latest_ev.level_rank

        alert = AlertOut(
            site_id=sid,
            site_name=site["name"],
            date=date.fromisoformat(latest_date_str),
            water_class=latest_wc.water_class,
            deciding_indicator=latest_wc.deciding_indicator or latest_ev.deciding_indicator,
            class_estimated=(
                latest_wc.class_estimated
                if eval_cfg.standard == "gb3838"
                else latest_ev.estimated
            ),
            previous_date=previous_date,
            previous_class=previous_class,
            evaluation=to_evaluation_out(latest_ev),
            previous_level=prev_ev.level_code if prev_ev else None,
            previous_score=prev_ev.score if prev_ev else None,
            reasons=reasons,
            severity=severity,
            is_active=bool(data_end) and site["last_date"] == data_end,
        )
        alerts_with_rank.append((rank_for_sort, alert))

    alerts_with_rank.sort(
        key=lambda item: (
            0 if item[1].severity == "critical" else 1,
            0 if item[1].is_active else 1,
            -item[0],
            _site_sort_key(item[1].site_id),
        )
    )
    sorted_alerts = [item[1] for item in alerts_with_rank]
    total = len(sorted_alerts)
    critical = sum(1 for a in sorted_alerts if a.severity == "critical")
    return AlertList(
        data=sorted_alerts[:limit],
        meta=AlertMeta(total=total, critical=critical, warning=total - critical, as_of=as_of),
    )
