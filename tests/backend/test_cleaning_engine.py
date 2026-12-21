"""Unit tests for the generic CSV cleaning engine and Hive-partitioned Parquet store."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq
import pytest

from backend.app.domain.cleaning import (
    CleaningConfig,
    ColumnRule,
    clean_csv_dataframe,
    dataframe_to_safe_csv_bytes,
    inspect_csv_bytes,
    read_raw_csv,
)
from backend.app.domain.parquet_store import (
    delete_dataset_parquet,
    is_parquet_available,
    write_dataset_parquet,
)


def test_inspect_detects_wide_csv_columns_and_default_rules() -> None:
    csv_bytes = (
        b"site_id,site_name,date,longitude,latitude,pH,DO,COD\n"
        b"S1,River A,2025-01-06,105.8,21.0,7.2,7.5,12.0\n"
        b"S2,River B,2025-01-06,106.7,10.8,6.9,6.2,18.0\n"
    )
    info = inspect_csv_bytes(csv_bytes)

    assert info["row_count"] == 2
    assert info["detected_format"] == "wide"
    assert info["suggested_mapping"]["site_id_col"] == "site_id"
    assert info["suggested_mapping"]["date_col"] == "date"
    assert set(info["suggested_mapping"]["value_columns"]) == {"pH", "DO", "COD"}
    rule_cols = {r["column"] for r in info["suggested_rules"]}
    assert {"pH", "DO", "COD"} <= rule_cols


def test_clean_wide_csv_applies_custom_rules_dedup_and_drop_action() -> None:
    csv_bytes = (
        b"site_id,date,pH,DO,NH4N\n"
        b"S1,2025-01-06,7.2,7.8,0.2\n"
        b"S1,2025-01-06,7.2,7.8,0.2\n"  # duplicate
        b"S2,2025-01-06,-1.0,0.0,50.0\n"  # invalid pH, suspect DO=0, NH4N>max drops row
        b"S3,not-a-date,7.0,7.0,0.3\n"  # bad date -> dropped
        b"S4,2025-01-13,abc,6.5,\n"  # non-numeric pH -> invalid, empty NH4N -> missing
    )
    raw_df, _ = read_raw_csv(csv_bytes)
    cfg = CleaningConfig(
        format="wide",
        site_id_col="site_id",
        date_col="date",
        value_columns=("pH", "DO", "NH4N"),
        rules=(
            ColumnRule("pH", invalid_min=2.0, invalid_max=13.0, invalid_action="null"),
            ColumnRule("DO", invalid_min=0.0, invalid_max=25.0, zero_is_suspect=True),
            ColumnRule("NH4N", invalid_min=0.0, invalid_max=30.0, invalid_action="drop"),
        ),
        drop_duplicates=True,
    )
    result = clean_csv_dataframe(raw_df, cfg)

    assert result.report.total_rows_in == 5
    assert result.report.invalid_date_rows_dropped == 1
    assert result.report.duplicates_removed == 1
    assert result.report.invalid_value_rows_dropped == 1
    assert result.report.total_rows_out == 2  # S1 and S4 survive
    assert result.report.counts["invalid"] == 3  # S2 pH, S2 NH4N, S4 pH(abc)
    assert result.report.counts["suspect"] == 1  # S2 DO=0.0
    assert result.report.counts["missing"] == 1  # S4 NH4N empty


def test_clean_semicolon_long_csv() -> None:
    csv_bytes = (
        b"site_id;date;indicator;value\n"
        b"A1;06/01/2025;pH;7.1\n"
        b"A1;06/01/2025;pH;99.0\n"
    )
    raw_df, delim = read_raw_csv(csv_bytes)
    assert delim == ";"
    cfg = CleaningConfig(
        format="long",
        site_id_col="site_id",
        date_col="date",
        indicator_col="indicator",
        value_col="value",
        rules=(ColumnRule("pH", invalid_min=2.0, invalid_max=13.0),),
        drop_duplicates=False,
    )
    result = clean_csv_dataframe(raw_df, cfg)
    assert result.report.counts["ok"] == 1
    assert result.report.counts["invalid"] == 1
    assert result.long_df is not None
    assert result.long_df["date"].iloc[0] == "2025-01-06"


def test_safe_csv_export_neutralizes_formula_injection() -> None:
    df = pd.DataFrame(
        {
            "site_name": ["=HYPERLINK(\"http://evil\")", "+CMD()", "-1+1", "@SUM(A1)", "Normal"],
            "value": [1.0, 2.0, 3.0, 4.0, 5.0],
        }
    )
    text = dataframe_to_safe_csv_bytes(df).decode("utf-8-sig")

    assert "'=HYPERLINK" in text
    assert "'+CMD()" in text
    assert "'-1+1" in text
    assert "'@SUM(A1)" in text
    assert "\nNormal," in text


def test_parquet_store_writes_hive_partitions_and_rejects_traversal(tmp_path: Path) -> None:
    df = pd.DataFrame(
        [
            {
                "site_id": "VN-1",
                "date": "2024-12-30",
                "indicator": "DO",
                "value": 6.5,
                "raw_value": 6.5,
                "quality_flag": "ok",
            },
            {
                "site_id": "VN-1",
                "date": "2025-01-06",
                "indicator": "DO",
                "value": 6.8,
                "raw_value": 6.8,
                "quality_flag": "ok",
            },
        ]
    )
    info = write_dataset_parquet(tmp_path / "parquet", "vn-demo", df)

    assert info["n_files"] == 2
    p2024 = tmp_path / "parquet" / "dataset_id=vn-demo" / "year=2024" / "measurements.parquet"
    p2025 = tmp_path / "parquet" / "dataset_id=vn-demo" / "year=2025" / "measurements.parquet"
    assert p2024.is_file()
    assert p2025.is_file()
    table = pq.read_table(p2025)
    assert table.num_rows == 1
    assert table.column("site_id").to_pylist() == ["VN-1"]

    with pytest.raises(ValueError, match="Invalid dataset_id"):
        write_dataset_parquet(tmp_path / "parquet", "../escape", df)


class _StubS3Client:
    """In-memory S3 stub verifying Hive-partitioned Parquet upload & cleanup without AWS."""

    def __init__(self) -> None:
        self.objects: dict[tuple[str, str], bytes] = {}

    def list_objects_v2(self, *, Bucket: str, Prefix: str, **_kwargs: object) -> dict:
        keys = [k for (b, k) in self.objects if b == Bucket and k.startswith(Prefix)]
        return {"Contents": [{"Key": k} for k in sorted(keys)], "IsTruncated": False}

    def delete_objects(self, *, Bucket: str, Delete: dict) -> dict:
        for obj in Delete.get("Objects", []):
            self.objects.pop((Bucket, obj["Key"]), None)
        return {}

    def put_object(self, *, Bucket: str, Key: str, Body: bytes, **_kwargs: object) -> dict:
        self.objects[(Bucket, Key)] = Body
        return {}


def test_parquet_store_mirrors_and_deletes_s3_hive_partitions(tmp_path: Path) -> None:
    df = pd.DataFrame(
        [
            {
                "site_id": "SG1",
                "date": "2024-12-01",
                "indicator": "DO",
                "value": 6.5,
                "raw_value": 6.5,
                "quality_flag": "ok",
            }
        ]
    )
    s3 = _StubS3Client()
    # Seed a stale year=2010 object to confirm re-write purges obsolete partitions.
    s3.put_object(
        Bucket="waterdash-test-bucket",
        Key="parquet/dataset_id=vn-hcmc/year=2010/measurements.parquet",
        Body=b"stale",
    )

    info = write_dataset_parquet(
        tmp_path / "parquet",
        "vn-hcmc",
        df,
        s3_bucket="waterdash-test-bucket",
        s3_prefix="parquet",
        s3_client=s3,
    )

    assert info["parquet_path"] == "s3://waterdash-test-bucket/parquet/dataset_id=vn-hcmc"
    assert info["s3_uploaded"] == 1
    expected_key = "parquet/dataset_id=vn-hcmc/year=2024/measurements.parquet"
    assert list(s3.objects.keys()) == [("waterdash-test-bucket", expected_key)]
    assert is_parquet_available(info["parquet_path"], tmp_path / "empty", "vn-hcmc") is True

    delete_dataset_parquet(
        tmp_path / "parquet",
        "vn-hcmc",
        s3_bucket="waterdash-test-bucket",
        s3_prefix="parquet",
        s3_client=s3,
    )
    assert s3.objects == {}
