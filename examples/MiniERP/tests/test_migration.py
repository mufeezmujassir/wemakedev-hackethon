from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect


def test_fresh_migration_creates_all_seven_tables(tmp_path, monkeypatch):
    path = tmp_path / "migrated.sqlite"
    monkeypatch.setenv("MINIERP_DATABASE_URL", f"sqlite:///{path.as_posix()}")
    config = Config("alembic.ini")
    command.upgrade(config, "head")
    tables = set(inspect(create_engine(f"sqlite:///{path.as_posix()}")).get_table_names())
    assert tables == {"alembic_version", "erp_tenants", "erp_users", "products", "inventory", "sales_orders", "sales_order_items", "invoices"}
