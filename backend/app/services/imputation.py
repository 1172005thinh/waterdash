"""Imputation summary service (multi-dataset)."""

from __future__ import annotations

import json

from sqlalchemy import Connection

from backend.app.errors import ServiceUnavailableError
from backend.app.repositories import dataset as dataset_repo
from backend.app.repositories import imputation as imputation_repo
from backend.app.schemas.imputation import EvaluationRow, ImputationSummary
from backend.app.services.config import resolve_dataset_id

DESCRIPTION = (
    "Temporal gap filling per site and indicator. Only gaps of at most max_gap_weeks "
    "with a real measurement on both sides are filled; leading/trailing gaps and long "
    "outages stay missing. Methods were compared by hiding real values (masked "
    "evaluation); per indicator the simplest method within 1% of the lowest MAE is used."
)


def get_summary(conn: Connection, dataset_id: str | None = None) -> ImputationSummary:
    ds_id = resolve_dataset_id(conn, dataset_id)
    meta = dataset_repo.get_meta(conn, ds_id)
    if "impute_methods" not in meta:
        raise ServiceUnavailableError("Imputation has not been run; re-run the ETL script.")
    by_indicator = imputation_repo.count_by_indicator(conn, dataset_id=ds_id)
    return ImputationSummary(
        max_gap_weeks=int(meta["impute_max_gap_weeks"]),
        methods=json.loads(meta["impute_methods"]),
        n_imputed_values=sum(by_indicator.values()),
        imputed_by_indicator=by_indicator,
        evaluation=[
            EvaluationRow(**row) for row in imputation_repo.list_evaluation(conn, dataset_id=ds_id)
        ],
        description=DESCRIPTION,
    )
