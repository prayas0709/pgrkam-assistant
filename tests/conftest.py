import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pytest  # noqa: E402

TMP = tempfile.mkdtemp(prefix="pgrkam-test-")
os.environ["DATABASE_PATH"] = str(Path(TMP) / "app.db")
os.environ["ADMIN_EMAIL"] = "admin@example.test"
os.environ["ADMIN_PASSWORD"] = "admin-password-1"

from fastapi.testclient import TestClient  # noqa: E402

from app import db  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture()
def client():
    db.init()
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def fresh_db():
    path = Path(os.environ["DATABASE_PATH"])
    if path.exists():
        path.unlink()
    db.init()
    # The startup hook seeded the admin before the file was replaced, so seed it again.
    from app import auth
    auth.create_user(os.environ["ADMIN_EMAIL"], os.environ["ADMIN_PASSWORD"], is_admin=True)
