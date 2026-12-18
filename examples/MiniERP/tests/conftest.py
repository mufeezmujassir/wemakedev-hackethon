from __future__ import annotations

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.database import create_engine_for_url
from app.models import Base, Product, Tenant, User
from app.seed import seed


@pytest.fixture
def db(tmp_path) -> Session:
    engine = create_engine_for_url(f"sqlite:///{(tmp_path / 'minierp.db').as_posix()}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    with factory() as session:
        seed(session)
        yield session
    engine.dispose()


@pytest.fixture
def tenants(db):
    return {tenant.code: tenant for tenant in db.scalars(select(Tenant))}


@pytest.fixture
def users(db):
    return {user.email: user for user in db.scalars(select(User))}


@pytest.fixture
def products(db):
    return {(product.tenant_id, product.sku): product for product in db.scalars(select(Product))}
