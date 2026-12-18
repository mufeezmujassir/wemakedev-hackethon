from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.api.dependencies import db_session
from app.database import create_engine_for_url
from app.main import app
from app.models import Base, Product, Tenant
from app.seed import seed


def setup_client(tmp_path):
    engine = create_engine_for_url(f"sqlite:///{(tmp_path / 'api.sqlite').as_posix()}")
    Base.metadata.create_all(engine)
    from sqlalchemy.orm import sessionmaker
    factory = sessionmaker(engine, expire_on_commit=False)
    session = factory()
    seed(session)
    app.dependency_overrides[db_session] = lambda: session
    return TestClient(app), session, engine


def auth(client, email):
    response = client.post("/api/v1/auth/login", json={"email": email, "password": "demo-" + "minierp" + "-2026"})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['data']['access_token']}"}


def test_login_me_and_tenant_scoped_products(tmp_path):
    client, session, engine = setup_client(tmp_path)
    try:
        headers = auth(client, "retail_a.staff@example.com")
        me = client.get("/api/v1/auth/me", headers=headers)
        assert me.json()["data"]["tenant_code"] == "RETAIL_A"
        products = client.get("/api/v1/products", headers=headers)
        assert products.status_code == 200
        assert len(products.json()["data"]) == 3
        assert all(row["tenant_id"] == str(session.scalar(select(Tenant).where(Tenant.code == "RETAIL_A")).id) for row in products.json()["data"])
    finally:
        app.dependency_overrides.clear()
        session.close()
        engine.dispose()


def test_invalid_login_and_unauthenticated_access(tmp_path):
    client, session, engine = setup_client(tmp_path)
    try:
        assert client.post("/api/v1/auth/login", json={"email": "retail_a.staff@example.com", "password": "wrong-password"}).status_code == 400
        assert client.get("/api/v1/products").status_code == 401
    finally:
        app.dependency_overrides.clear()
        session.close()
        engine.dispose()


def test_cross_tenant_product_and_inventory_are_not_reachable(tmp_path):
    client, session, engine = setup_client(tmp_path)
    try:
        headers = auth(client, "retail_a.staff@example.com")
        foreign = session.scalar(select(Product).join(Tenant).where(Tenant.code == "WHOLESALE_B"))
        assert client.get(f"/api/v1/products/{foreign.id}", headers=headers).status_code == 400
        assert client.get(f"/api/v1/inventory/{foreign.id}", headers=headers).status_code == 400
    finally:
        app.dependency_overrides.clear()
        session.close()
        engine.dispose()


def test_manager_action_requires_manager_role(tmp_path):
    client, session, engine = setup_client(tmp_path)
    try:
        headers = auth(client, "supermarket_c.staff@example.com")
        assert client.post("/api/v1/orders/00000000-0000-0000-0000-000000000000/approve", headers=headers).status_code == 401
    finally:
        app.dependency_overrides.clear()
        session.close()
        engine.dispose()


def test_authorized_backorder_error_is_visible(tmp_path):
    client, session, engine = setup_client(tmp_path)
    try:
        headers = auth(client, "wholesale_b.manager@example.com")
        product = session.scalar(select(Product).join(Tenant).where(Tenant.code == "WHOLESALE_B", Product.sku == "P001"))
        response = client.post("/api/v1/orders", headers=headers, json={"items": [{"product_id": str(product.id), "quantity": 15}], "authorize_backorder": True})
        assert response.status_code == 400
        assert response.json()["detail"]["message"] == "Insufficient inventory"
    finally:
        app.dependency_overrides.clear()
        session.close()
        engine.dispose()


def test_support_submission_uses_server_side_tenant_mapping(tmp_path, monkeypatch):
    client, session, engine = setup_client(tmp_path)
    captured = {}

    class FakeClient:
        def create_ticket(self, tenant_code, payload, *, correlation_id):
            captured.update({"tenant_code": tenant_code, "payload": payload, "correlation_id": correlation_id})
            return {"ticket_number": "PG-TEST-001", "status": "RECEIVED"}

    from app.api import routes
    monkeypatch.setattr(routes, "_support_client", lambda: FakeClient())
    try:
        response = client.post("/api/v1/auth/login", json={"email": "retail_a.staff@example.com", "password": "demo-" + "minierp" + "-2026"})
        headers = {"Authorization": f"Bearer {response.json()['data']['access_token']}"}
        submitted = client.post("/api/v1/support/tickets", headers=headers, json={"title": "Stock issue", "description": "Expected stock to remain available", "reproduction_steps": ["safe", {"secret": "removed"}]})
        assert submitted.status_code == 200
        assert captured["tenant_code"] == "RETAIL_A"
        assert captured["payload"]["reproduction_steps"] == ["safe"]
        assert "Authorization" not in captured["payload"]
    finally:
        app.dependency_overrides.clear()
        session.close()
        engine.dispose()
