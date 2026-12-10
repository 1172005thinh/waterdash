"""Write the OpenAPI schema to docs/api/openapi.json (the frontend contract).

Usage (repo root): python -m backend.scripts.export_openapi
"""

from __future__ import annotations

import json
from pathlib import Path

from backend.app.config import Settings
from backend.app.main import create_app

OUTPUT = Path(__file__).resolve().parents[2] / "docs" / "api" / "openapi.json"


def main() -> None:
    schema = create_app(Settings(enable_docs=True)).openapi()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(schema, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {OUTPUT} ({len(schema['paths'])} paths)")


if __name__ == "__main__":
    main()
