from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field


class OverviewOut(BaseModel):
    as_of: date | None
    total_sites: int
    active_sites: int
    inactive_sites: int
    class_counts: dict[str, int] = Field(
        description="Counts by class (I..V, worse_than_V, unknown) for active sites at data_end."
    )
    all_sites_class_counts: dict[str, int] = Field(
        description="Counts by each site's latest class across all sites in the bounding box."
    )
    pct_class_iii_or_better: float | None = Field(
        description="Percentage of active sites with known class that are Class I, II, or III."
    )
