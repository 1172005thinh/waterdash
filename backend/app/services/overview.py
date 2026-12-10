"""Dataset-wide or bbox-filtered water-quality overview statistics."""

from __future__ import annotations

import sqlite3
from datetime import date

from backend.app.domain.classes import CLASS_ORDER
from backend.app.repositories import dataset as dataset_repo
from backend.app.repositories import sites as site_repo
from backend.app.repositories.sites import BBox
from backend.app.schemas.overview import OverviewOut
from backend.app.services.sites import evaluate_latest_classes

_CLASS_KEYS: tuple[str, ...] = (*CLASS_ORDER, "unknown")


def get_overview(conn: sqlite3.Connection, bbox: BBox | None) -> OverviewOut:
    """Compute site counts and GB 3838-2002 class breakdown for the given bounding box."""
    data_end = dataset_repo.get_meta(conn).get("data_end", "")
    as_of = date.fromisoformat(data_end) if data_end else None

    sites = site_repo.list_all_sites(conn, bbox)
    classes_by_site = evaluate_latest_classes(conn, [s["site_id"] for s in sites])

    class_counts = {key: 0 for key in _CLASS_KEYS}
    all_sites_class_counts = {key: 0 for key in _CLASS_KEYS}
    active_sites = 0

    for site in sites:
        wc = classes_by_site[site["site_id"]]
        label = wc.water_class if wc.water_class is not None else "unknown"
        all_sites_class_counts[label] += 1
        if data_end and site["last_date"] == data_end:
            active_sites += 1
            class_counts[label] += 1

    total_sites = len(sites)
    known_active = sum(class_counts[key] for key in CLASS_ORDER)
    iii_or_better = class_counts["I"] + class_counts["II"] + class_counts["III"]
    pct = round(100.0 * iii_or_better / known_active, 1) if known_active else None

    return OverviewOut(
        as_of=as_of,
        total_sites=total_sites,
        active_sites=active_sites,
        inactive_sites=total_sites - active_sites,
        class_counts=class_counts,
        all_sites_class_counts=all_sites_class_counts,
        pct_class_iii_or_better=pct,
    )
