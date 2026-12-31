import os
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
os.environ["MACRO_REFRESH_HOURS"] = "0"  # tests never call the public APIs
sys.path.insert(0, str(BACKEND))


@pytest.fixture(scope="session")
def data_dir(tmp_path_factory):
    d = tmp_path_factory.mktemp("var")
    os.environ["DATA_DIR"] = str(d)
    return d


@pytest.fixture(scope="session")
def svc(data_dir):
    from app.service import Service
    return Service(BACKEND / "bundles" / "s2-2026.02", data_dir)


@pytest.fixture(scope="session")
def client(data_dir):
    from fastapi.testclient import TestClient
    from app import main
    for k in ("CLERK_PUBLISHABLE_KEY", "CLERK_ISSUER", "APP_ENV", "DATABASE_URL"):
        os.environ.pop(k, None)
    main.DATA_DIR = data_dir
    main.service.cache_clear()
    main.auth.cache_clear()
    return TestClient(main.app)
