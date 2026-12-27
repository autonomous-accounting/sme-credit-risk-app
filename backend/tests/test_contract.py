"""The frontend's API types are generated from frontend/openapi.json. If a route or schema changes without
regenerating that file (python scripts/export_openapi.py, then npm run gen:api), this test fails."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))


def test_frontend_openapi_matches_backend():
    from export_openapi import OUT, schema_text
    assert OUT.exists(), "run python scripts/export_openapi.py"
    assert OUT.read_text(encoding="utf-8").replace("\r\n", "\n") == schema_text(), \
        "API changed: run `python scripts/export_openapi.py` (backend) and `npm run gen:api` (frontend)"
