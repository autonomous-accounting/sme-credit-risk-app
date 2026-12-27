"""Write the API's OpenAPI schema to frontend/openapi.json. The frontend generates its types from that file
(npm run gen:api), and backend/tests/test_contract.py fails if the committed file is out of date."""
import json
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.main import app  # noqa: E402

OUT = BACKEND.parent / "frontend" / "openapi.json"


def schema_text() -> str:
    return json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n"


if __name__ == "__main__":
    OUT.write_text(schema_text(), encoding="utf-8", newline="\n")
    print(f"wrote {OUT}")
