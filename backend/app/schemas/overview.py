from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field

from backend.app.domain.standards.base import StandardId


class OverviewOut(BaseModel):
    dataset_id: str = "cnemc-weekly"
    standard: StandardId = "gb3838"
    as_of: date | None
    total_sites: int
    active_sites: int
    inactive_sites: int
    class_counts: dict[str, int] = Field(
        description="Counts by GB 3838 class (I..V, worse_than_V, unknown) for active sites."
    )
    all_sites_class_counts: dict[str, int] = Field(
        description="Counts by each site's latest GB 3838 class across all sites in bbox."
    )
    pct_class_iii_or_better: float | None = Field(
        description="Percentage of active sites with known GB 3838 class that are I, II, or III."
    )
    level_counts: dict[str, int] = Field(
        default_factory=dict,
        description="Counts by active standard level for active sites at data_end.",
    )
    all_sites_level_counts: dict[str, int] = Field(
        default_factory=dict,
        description="Counts by active standard level across all sites in the bounding box.",
    )
    pct_acceptable: float | None = Field(
        default=None,
        description="Percentage of evaluated active sites in non-poor levels of active standard.",
    )
