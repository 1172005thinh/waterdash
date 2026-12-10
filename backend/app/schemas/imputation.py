from __future__ import annotations

from pydantic import BaseModel, Field


class EvaluationRow(BaseModel):
    indicator: str
    method: str
    gap_weeks: int
    n: int = Field(description="Number of hidden real values re-filled in the evaluation.")
    mae: float
    rmse: float
    nmae: float = Field(description="MAE divided by the indicator's standard deviation.")


class ImputationSummary(BaseModel):
    max_gap_weeks: int = Field(description="Longest gap that is filled; longer gaps stay empty.")
    methods: dict[str, str] = Field(description="Method used per indicator.")
    n_imputed_values: int
    imputed_by_indicator: dict[str, int]
    evaluation: list[EvaluationRow]
    description: str
