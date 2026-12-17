"""All tests use a disposable SQLite database; never the application URL."""
import os

os.environ["JWT_SECRET"] = "test-only-jwt-secret-32-characters-minimum"
os.environ["INTERNAL_API_TOKEN"] = "test-only-worker-secret-32-characters-minimum"
os.environ["DATABASE_URL"] = "sqlite:///:memory:"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.core.database import create_engine_for_url, get_db
from app.core.security import create_access_token, hash_password
from app.main import app
from app.models import Base, Tenant, User


@pytest.fixture
def db(tmp_path):
    engine = create_engine_for_url(f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    with factory() as session:
        yield session
    engine.dispose()


@pytest.fixture
def client(db):
    def override():
        yield db
    app.dependency_overrides[get_db] = override
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def identities(db):
    a = Tenant(name="A", slug="a")
    b = Tenant(name="B", slug="b")
    db.add_all([a, b])
    db.flush()
    users = []
    for email, role, tenant in [("a@example.com", "CUSTOMER", a), ("b@example.com", "CUSTOMER", b),
                                ("qa@example.com", "QA_ENGINEER", None), ("admin@example.com", "ADMIN", None)]:
        user = User(full_name=email, email=email, password_hash=hash_password("test-password-123"),
                    role=role, tenant_id=tenant.id if tenant else None)
        db.add(user)
        users.append(user)
    db.commit()
    return a, b, *users


def headers(user):
    return {"Authorization": f"Bearer {create_access_token(user.id)}"}
