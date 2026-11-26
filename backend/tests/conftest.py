import os
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

_TMP = tempfile.mkdtemp(prefix="guide-test-")
os.environ["GUIDE_ENV"] = "test"
# GUIDE_TEST_DATABASE_URL=postgresql+psycopg://... прогоняет те же тесты на PostgreSQL
os.environ["GUIDE_DATABASE_URL"] = os.environ.get("GUIDE_TEST_DATABASE_URL", f"sqlite:///{_TMP}/test.db")
os.environ["GUIDE_RATE_LIMIT_DEFAULT"] = "10000/minute"
os.environ["GUIDE_RATE_LIMIT_PLANS"] = "10000/minute"
os.environ["GUIDE_RATE_LIMIT_AI"] = "10000/minute"
os.environ["GUIDE_RATE_LIMIT_ADMIN_LOGIN"] = "10000/minute"
# Тесты никогда не ходят во внешнюю модель, даже если в backend/.env указан ключ
for k in ("GUIDE_LLM_BASE_URL", "GUIDE_LLM_API_KEY", "GUIDE_LLM_MODEL"):
    os.environ[k] = ""


@pytest.fixture(scope="session")
def catalog():
    from app.catalog import get_catalog
    return get_catalog()


@pytest.fixture()
def client():
    from fastapi.testclient import TestClient

    from app.config import get_settings
    from app.main import create_app
    from app.security import limiter

    get_settings.cache_clear()
    limiter.reset()
    with TestClient(create_app()) as c:
        yield c
