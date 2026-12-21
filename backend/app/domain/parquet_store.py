"""Hive-partitioned Apache Parquet storage (local + optional AWS S3 sync for Glue/Athena)."""

from __future__ import annotations

import io
import re
import shutil
from pathlib import Path
from typing import Any

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

DATASET_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,62}$")


def _safe_dataset_dir(parquet_dir: Path, dataset_id: str) -> Path:
    if not DATASET_ID_RE.match(dataset_id):
        raise ValueError(f"Invalid dataset_id for Parquet storage: {dataset_id!r}")
    root = parquet_dir.resolve()
    target = (root / f"dataset_id={dataset_id}").resolve()
    if not target.is_relative_to(root):
        raise ValueError("Refusing to access path outside parquet_dir")
    return target


def _s3_dataset_prefix(s3_prefix: str, dataset_id: str) -> str:
    if not DATASET_ID_RE.match(dataset_id):
        raise ValueError(f"Invalid dataset_id for S3 Parquet storage: {dataset_id!r}")
    clean_prefix = s3_prefix.strip("/")
    return f"{clean_prefix}/dataset_id={dataset_id}" if clean_prefix else f"dataset_id={dataset_id}"


def _resolve_s3_client(s3_client: Any | None) -> Any:
    if s3_client is not None:
        return s3_client
    import boto3

    return boto3.client("s3")


def _delete_s3_prefix(s3_client: Any, bucket: str, prefix: str) -> int:
    """Remove all existing objects under a dataset's S3 Parquet partition prefix."""
    deleted = 0
    continuation: str | None = None
    prefix_slash = prefix.rstrip("/") + "/"
    while True:
        kwargs: dict[str, Any] = {"Bucket": bucket, "Prefix": prefix_slash}
        if continuation:
            kwargs["ContinuationToken"] = continuation
        resp = s3_client.list_objects_v2(**kwargs)
        contents = resp.get("Contents") or []
        if contents:
            keys = [{"Key": obj["Key"]} for obj in contents]
            s3_client.delete_objects(Bucket=bucket, Delete={"Objects": keys, "Quiet": True})
            deleted += len(keys)
        if not resp.get("IsTruncated"):
            break
        continuation = resp.get("NextContinuationToken")
    return deleted


def is_parquet_available(parquet_path: str, parquet_dir: Path, dataset_id: str) -> bool:
    """Check whether a dataset's Parquet partitions exist in S3 or local storage."""
    if parquet_path.startswith("s3://"):
        return True
    if parquet_path and Path(parquet_path).exists():
        return True
    if DATASET_ID_RE.match(dataset_id):
        return (parquet_dir / f"dataset_id={dataset_id}").exists()
    return False


def write_dataset_parquet(
    parquet_dir: Path,
    dataset_id: str,
    measurements_df: pd.DataFrame,
    imputed_df: pd.DataFrame | None = None,
    *,
    s3_bucket: str | None = None,
    s3_prefix: str = "parquet",
    s3_client: Any | None = None,
) -> dict[str, Any]:
    """Write cleaned measurements (partitioned by year) and imputed cells as Snappy Parquet.

    Layout matches AWS Glue / Athena Hive partitions:
        <parquet_dir>/dataset_id=<id>/year=<YYYY>/measurements.parquet
        <parquet_dir>/dataset_id=<id>/imputed.parquet

    When `s3_bucket` is configured, all generated partitions are mirrored to S3 under
    `s3://<s3_bucket>/<s3_prefix>/dataset_id=<id>/...`.
    """
    ds_dir = _safe_dataset_dir(parquet_dir, dataset_id)
    if ds_dir.exists():
        shutil.rmtree(ds_dir)
    ds_dir.mkdir(parents=True, exist_ok=True)

    files_written: list[Path] = []
    if not measurements_df.empty:
        df = measurements_df[
            ["site_id", "date", "indicator", "value", "raw_value", "quality_flag"]
        ].copy()
        df["site_id"] = df["site_id"].astype(str)
        df["date"] = df["date"].astype(str)
        df["indicator"] = df["indicator"].astype(str)
        df["quality_flag"] = df["quality_flag"].astype(str)
        df["_year"] = df["date"].str.slice(0, 4).fillna("unknown")

        for year, group in df.groupby("_year", sort=True):
            year_dir = ds_dir / f"year={year}"
            year_dir.mkdir(parents=True, exist_ok=True)
            out_path = year_dir / "measurements.parquet"
            table = pa.Table.from_pandas(group.drop(columns=["_year"]), preserve_index=False)
            pq.write_table(table, out_path, compression="snappy")
            files_written.append(out_path)

    if imputed_df is not None and not imputed_df.empty:
        imp_path = ds_dir / "imputed.parquet"
        imp_table = pa.Table.from_pandas(imputed_df, preserve_index=False)
        pq.write_table(imp_table, imp_path, compression="snappy")
        files_written.append(imp_path)

    total_bytes = sum(p.stat().st_size for p in files_written if p.is_file())
    canonical_path = str(ds_dir)
    s3_uploaded = 0

    bucket = (s3_bucket or "").strip()
    if bucket:
        client = _resolve_s3_client(s3_client)
        ds_prefix = _s3_dataset_prefix(s3_prefix, dataset_id)
        _delete_s3_prefix(client, bucket, ds_prefix)
        for path in files_written:
            rel = path.relative_to(ds_dir).as_posix()
            key = f"{ds_prefix}/{rel}"
            client.put_object(
                Bucket=bucket,
                Key=key,
                Body=path.read_bytes(),
                ContentType="application/vnd.apache.parquet",
            )
            s3_uploaded += 1
        canonical_path = f"s3://{bucket}/{ds_prefix}"

    return {
        "parquet_path": canonical_path,
        "local_path": str(ds_dir),
        "n_files": len(files_written),
        "total_bytes": total_bytes,
        "s3_uploaded": s3_uploaded,
    }


def delete_dataset_parquet(
    parquet_dir: Path,
    dataset_id: str,
    *,
    s3_bucket: str | None = None,
    s3_prefix: str = "parquet",
    s3_client: Any | None = None,
) -> None:
    ds_dir = _safe_dataset_dir(parquet_dir, dataset_id)
    if ds_dir.exists():
        shutil.rmtree(ds_dir)
    bucket = (s3_bucket or "").strip()
    if bucket:
        client = _resolve_s3_client(s3_client)
        _delete_s3_prefix(client, bucket, _s3_dataset_prefix(s3_prefix, dataset_id))


def dataframe_to_parquet_bytes(df: pd.DataFrame) -> bytes:
    """Serialize any DataFrame as a Snappy-compressed Parquet buffer."""
    buf = io.BytesIO()
    table = pa.Table.from_pandas(df, preserve_index=False)
    pq.write_table(table, buf, compression="snappy")
    return buf.getvalue()
