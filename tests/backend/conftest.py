"""Shared fixtures: a tiny weekly CSV -> temp SQLite DB -> TestClient."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sample_data import build_rows, write_csv

from backend.app.config import Settings, get_settings
from backend.app.main import create_app
from backend.scripts.load_weekly import run_etl


@pytest.fixture
def weekly_csv(tmp_path: Path) -> Path:
    return write_csv(tmp_path / "weekly.csv", build_rows())


@pytest.fixture
def db_path(weekly_csv: Path, tmp_path: Path) -> Path:
    path = tmp_path / "waterdash.sqlite3"
    run_etl(weekly_csv, path)
    return path


def _client_for(db_file: Path) -> Iterator[TestClient]:
    settings = Settings(db_path=db_file, enable_docs=True)
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    with TestClient(app) as client:
        yield client


@pytest.fixture
def client(db_path: Path) -> Iterator[TestClient]:
    yield from _client_for(db_path)


@pytest.fixture
def client_without_db(tmp_path: Path) -> Iterator[TestClient]:
    yield from _client_for(tmp_path / "missing.sqlite3")


@pytest.fixture
def client_without_imputation(weekly_csv: Path, tmp_path: Path) -> Iterator[TestClient]:
    path = tmp_path / "no_impute.sqlite3"
    run_etl(weekly_csv, path, impute=False)
    yield from _client_for(path)
