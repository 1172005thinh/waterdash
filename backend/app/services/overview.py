"""Dataset-wide or bbox-filtered water-quality overview statistics (multi-standard)."""

from __future__ import annotations

from datetime import date

from sqlalchemy import Connection

from backend.app.domain.classes import CLASS_ORDER
from backend.app.domain.standards import StandardId, levels_for_standard
from backend.app.repositories import dataset as dataset_repo
from backend.app.repositories import sites as site_repo
from backend.app.repositories.sites import BBox
from backend.app.schemas.overview import OverviewOut
from backend.app.services.config import resolve_dataset_id, resolve_eval_config
from backend.app.services.sites import evaluate_latest

_CLASS_KEYS: tuple[str, ...] = (*CLASS_ORDER, "unknown")


def get_overview(
    conn: Connection,
    bbox: BBox | None,
    *,
    dataset_id: str | None = None,
    standard: StandardId | None = None,
    default_temp_c: float | None = None,
    allow_partial: bool | None = None,
) -> OverviewOut:
    """Compute site counts and quality breakdown under GB 3838 and the active standard."""
    ds_id = resolve_dataset_id(conn, dataset_id)
    eval_cfg = resolve_eval_config(conn, ds_id, standard, default_temp_c, allow_partial)

    data_end = dataset_repo.get_meta(conn, ds_id).get("data_end", "")
    as_of = date.fromisoformat(data_end) if data_end else None

    sites = site_repo.list_all_sites(conn, bbox, dataset_id=ds_id)
    evaluated = evaluate_latest(conn, [s["site_id"] for s in sites], ds_id, eval_cfg)

    class_counts = {key: 0 for key in _CLASS_KEYS}
    all_sites_class_counts = {key: 0 for key in _CLASS_KEYS}

    level_specs = levels_for_standard(eval_cfg.standard)
    level_keys = [lvl.code for lvl in level_specs] + ["unknown"]
    level_counts = {key: 0 for key in level_keys}
    all_sites_level_counts = {key: 0 for key in level_keys}

    active_sites = 0
    active_evaluated = 0
    active_acceptable = 0

    for site in sites:
        wc, ev = evaluated[site["site_id"]]
        gb_label = wc.water_class if wc.water_class is not None else "unknown"
        all_sites_class_counts[gb_label] += 1

        ev_code = ev.level_code if ev.level_code in level_counts else "unknown"
        all_sites_level_counts[ev_code] += 1

        if data_end and site["last_date"] == data_end:
            active_sites += 1
            class_counts[gb_label] += 1
            level_counts[ev_code] += 1
            if ev.level_code is not None:
                active_evaluated += 1
                if not ev.is_poor:
                    active_acceptable += 1

    total_sites = len(sites)
    known_active = sum(class_counts[key] for key in CLASS_ORDER)
    iii_or_better = class_counts["I"] + class_counts["II"] + class_counts["III"]
    pct_gb = round(100.0 * iii_or_better / known_active, 1) if known_active else None
    pct_acc = round(100.0 * active_acceptable / active_evaluated, 1) if active_evaluated else None

    return OverviewOut(
        dataset_id=ds_id,
        standard=eval_cfg.standard,
        as_of=as_of,
        total_sites=total_sites,
        active_sites=active_sites,
        inactive_sites=total_sites - active_sites,
        class_counts=class_counts,
        all_sites_class_counts=all_sites_class_counts,
        pct_class_iii_or_better=pct_gb,
        level_counts=level_counts,
        all_sites_level_counts=all_sites_level_counts,
        pct_acceptable=pct_acc,
    )
