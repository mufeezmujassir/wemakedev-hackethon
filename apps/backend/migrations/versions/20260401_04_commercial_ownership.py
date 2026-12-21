"""Add commercial organization, project, repository, and execution ownership.

Revision ID: 20260401_04
Revises: 20260401_03
"""
from uuid import NAMESPACE_URL, uuid5

import sqlalchemy as sa
from alembic import op

revision = "20260401_04"
down_revision = "20260401_03"
branch_labels = None
depends_on = None

ORG_ID = uuid5(NAMESPACE_URL, "promisegate:organization:code-build-labs")
PROJECT_ID = uuid5(NAMESPACE_URL, "promisegate:project:minierp")
REPOSITORY_ID = uuid5(NAMESPACE_URL, "promisegate:repository:minierp")
PROFILE_ID = uuid5(NAMESPACE_URL, "promisegate:profile:minierp:1")


def _time(name):
    return sa.Column(name, sa.DateTime(timezone=True), nullable=False, server_default=sa.func.current_timestamp())


def _fk(name, target, nullable=False):
    return sa.Column(name, sa.Uuid(as_uuid=True), sa.ForeignKey(f"{target}.id", ondelete="RESTRICT"), nullable=nullable)


def upgrade():
    # Some development databases were provisioned from the Phase 04 schema
    # before Alembic's revision marker advanced. Treat that state as already
    # applied instead of attempting to recreate its tables.
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    required_tables = {
        "organizations", "organization_memberships", "projects",
        "project_memberships", "project_customers", "project_repositories",
        "project_execution_profiles",
    }
    ownership_columns = {
        "tickets": {"organization_id", "project_id"},
        "requirements": {"organization_id", "project_id"},
        "agent_jobs": {"organization_id", "project_id", "repository_id", "execution_profile_id"},
        "agent_runs": {"organization_id", "project_id", "repository_id", "execution_profile_id"},
    }
    if required_tables.issubset(set(inspector.get_table_names())) and all(
        columns.issubset({column["name"] for column in inspector.get_columns(table)})
        for table, columns in ownership_columns.items()
    ):
        return

    op.create_table(
        "organizations",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("slug", sa.String(100), nullable=False),
        sa.Column("status", sa.String(48), nullable=False, server_default="ACTIVE"),
        _time("created_at"), _time("updated_at"),
        sa.UniqueConstraint("slug", name="uq_organizations_slug"),
    )
    op.create_table(
        "organization_memberships",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        _fk("organization_id", "organizations"), _fk("user_id", "users"),
        sa.Column("role", sa.String(48), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="ACTIVE"),
        _time("created_at"), _time("updated_at"),
        sa.UniqueConstraint("organization_id", "user_id", name="uq_org_memberships_org_user"),
    )
    op.create_index("ix_org_memberships_user_status", "organization_memberships", ["user_id", "status"])
    op.create_table(
        "projects",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        _fk("organization_id", "organizations"),
        sa.Column("project_code", sa.String(80), nullable=False),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("status", sa.String(48), nullable=False, server_default="ACTIVE"),
        sa.Column("execution_policy", sa.String(48), nullable=False, server_default="BUG_FIX_ONLY"),
        sa.Column("default_branch", sa.String(150), nullable=False, server_default="main"),
        _time("created_at"), _time("updated_at"),
        sa.UniqueConstraint("organization_id", "project_code", name="uq_projects_org_code"),
    )
    op.create_index("ix_projects_org_status", "projects", ["organization_id", "status"])
    op.create_table(
        "project_memberships",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        _fk("project_id", "projects"), _fk("user_id", "users"),
        sa.Column("project_role", sa.String(48), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="ACTIVE"),
        _time("created_at"), _time("updated_at"),
        sa.UniqueConstraint("project_id", "user_id", name="uq_project_memberships_project_user"),
    )
    op.create_table(
        "project_customers",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        _fk("project_id", "projects"), _fk("customer_tenant_id", "tenants"),
        sa.Column("status", sa.String(24), nullable=False, server_default="ACTIVE"),
        _time("created_at"), _time("updated_at"),
        sa.UniqueConstraint("project_id", "customer_tenant_id", name="uq_project_customers_project_tenant"),
    )
    op.create_table(
        "project_repositories",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        _fk("project_id", "projects"),
        sa.Column("repository_name", sa.String(150), nullable=False),
        sa.Column("provider", sa.String(48), nullable=False),
        sa.Column("repository_url", sa.String(500)),
        sa.Column("workspace_reference", sa.String(500), nullable=False),
        sa.Column("default_branch", sa.String(150), nullable=False, server_default="main"),
        sa.Column("technology_stack", sa.JSON(), nullable=False),
        sa.Column("credential_reference", sa.String(255)),
        sa.Column("status", sa.String(48), nullable=False, server_default="ACTIVE"),
        _time("created_at"), _time("updated_at"),
        sa.UniqueConstraint("project_id", "repository_name", name="uq_project_repositories_project_name"),
    )
    op.create_table(
        "project_execution_profiles",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        _fk("project_id", "projects"), _fk("repository_id", "project_repositories"),
        sa.Column("profile_version", sa.Integer(), nullable=False),
        sa.Column("runner_type", sa.String(48), nullable=False),
        sa.Column("executable_reference", sa.String(500), nullable=False),
        sa.Column("working_directory", sa.String(500), nullable=False),
        sa.Column("approved_command_templates", sa.JSON(), nullable=False),
        sa.Column("approved_test_roots", sa.JSON(), nullable=False),
        sa.Column("allowed_source_roots", sa.JSON(), nullable=False),
        sa.Column("protected_paths", sa.JSON(), nullable=False),
        sa.Column("environment_config", sa.JSON(), nullable=False),
        sa.Column("timeout_seconds", sa.Integer(), nullable=False, server_default="60"),
        sa.Column("output_limit_bytes", sa.Integer(), nullable=False, server_default="65536"),
        _fk("approved_by", "users", nullable=True),
        sa.Column("status", sa.String(48), nullable=False, server_default="DRAFT"),
        _time("created_at"), _time("updated_at"),
        sa.UniqueConstraint("project_id", "repository_id", "profile_version", name="uq_project_profiles_version"),
    )
    ownership_columns = {
        "tickets": (("organization_id", "organizations"), ("project_id", "projects")),
        "requirements": (("organization_id", "organizations"), ("project_id", "projects")),
        "agent_jobs": (("organization_id", "organizations"), ("project_id", "projects"), ("repository_id", "project_repositories"), ("execution_profile_id", "project_execution_profiles")),
        "agent_runs": (("organization_id", "organizations"), ("project_id", "projects"), ("repository_id", "project_repositories"), ("execution_profile_id", "project_execution_profiles")),
    }
    for table, columns in ownership_columns.items():
        with op.batch_alter_table(table, recreate="always") as batch:
            for column, target in columns:
                batch.add_column(sa.Column(column, sa.Uuid(as_uuid=True), nullable=True))
                batch.create_foreign_key(f"fk_{table}_{column}_{target}", target, [column], ["id"], ondelete="RESTRICT")

    requirements_table = sa.Table("requirements", sa.MetaData(), autoload_with=op.get_bind())
    for constraint in list(requirements_table.constraints):
        if isinstance(constraint, sa.CheckConstraint) and "scope" in str(constraint.sqltext):
            requirements_table.constraints.remove(constraint)
    with op.batch_alter_table("requirements", copy_from=requirements_table, recreate="always") as batch:
        batch.create_check_constraint("valid_scope", "(scope = 'GLOBAL' AND tenant_id IS NULL) OR (scope = 'TENANT' AND tenant_id IS NOT NULL) OR (scope = 'ORGANIZATION' AND organization_id IS NOT NULL AND tenant_id IS NULL) OR (scope = 'PROJECT' AND project_id IS NOT NULL) OR (scope = 'CUSTOMER' AND tenant_id IS NOT NULL)")

    conn = op.get_bind()
    conn.execute(sa.text("INSERT INTO organizations (id, name, slug, status, created_at, updated_at) VALUES (:id, :name, :slug, 'ACTIVE', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"), {"id": ORG_ID.hex, "name": "Code Build Labs", "slug": "code-build-labs"})
    conn.execute(sa.text("INSERT INTO projects (id, organization_id, project_code, name, description, status, execution_policy, default_branch, created_at, updated_at) VALUES (:id, :org, 'MINIERP', 'MiniERP', 'Synthetic demonstration project registered through the commercial project model.', 'ACTIVE', 'BUG_FIX_ONLY', 'main', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"), {"id": PROJECT_ID.hex, "org": ORG_ID.hex})
    conn.execute(sa.text("INSERT INTO project_repositories (id, project_id, repository_name, provider, workspace_reference, default_branch, technology_stack, status, created_at, updated_at) VALUES (:id, :project, 'minierp-local', 'LOCAL_WORKSPACE', 'examples/MiniERP', 'main', :stack, 'ACTIVE', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"), {"id": REPOSITORY_ID.hex, "project": PROJECT_ID.hex, "stack": '["Python", "FastAPI", "SQLite"]'})
    admin = conn.execute(sa.text("SELECT id FROM users WHERE role = 'ADMIN' ORDER BY id LIMIT 1")).scalar()
    conn.execute(sa.text("INSERT INTO project_execution_profiles (id, project_id, repository_id, profile_version, runner_type, executable_reference, working_directory, approved_command_templates, approved_test_roots, allowed_source_roots, protected_paths, environment_config, timeout_seconds, output_limit_bytes, approved_by, status, created_at, updated_at) VALUES (:id, :project, :repo, 1, 'PYTEST', '.venv/Scripts/python.exe', 'examples/MiniERP', :commands, :tests, :sources, :protected, :env, 60, 65536, :admin, 'ACTIVE', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"), {"id": PROFILE_ID.hex, "project": PROJECT_ID.hex, "repo": REPOSITORY_ID.hex, "commands": '["pytest {selector} -q --maxfail=1"]', "tests": '["tests"]', "sources": '["app"]', "protected": '[".env", "data", ".git"]', "env": '{}', "admin": admin})
    conn.execute(sa.text("INSERT INTO organization_memberships (id, organization_id, user_id, role, status, created_at, updated_at) SELECT lower(hex(randomblob(16))), :org, id, CASE role WHEN 'ADMIN' THEN 'ORGANIZATION_ADMIN' WHEN 'QA_ENGINEER' THEN 'QA_ENGINEER' ELSE 'CUSTOMER' END, 'ACTIVE', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP FROM users"), {"org": ORG_ID.hex})
    conn.execute(sa.text("INSERT INTO project_memberships (id, project_id, user_id, project_role, status, created_at, updated_at) SELECT lower(hex(randomblob(16))), :project, id, CASE role WHEN 'ADMIN' THEN 'PROJECT_MANAGER' ELSE 'QA_ENGINEER' END, 'ACTIVE', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP FROM users WHERE role IN ('ADMIN', 'QA_ENGINEER')"), {"project": PROJECT_ID.hex})
    conn.execute(sa.text("INSERT INTO project_customers (id, project_id, customer_tenant_id, status, created_at, updated_at) SELECT lower(hex(randomblob(16))), :project, id, 'ACTIVE', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP FROM tenants"), {"project": PROJECT_ID.hex})
    for table in ("tickets", "requirements", "agent_jobs", "agent_runs"):
        conn.execute(sa.text(f"UPDATE {table} SET organization_id = :org, project_id = :project"), {"org": ORG_ID.hex, "project": PROJECT_ID.hex})
    conn.execute(sa.text("UPDATE agent_jobs SET repository_id = :repo, execution_profile_id = :profile"), {"repo": REPOSITORY_ID.hex, "profile": PROFILE_ID.hex})
    conn.execute(sa.text("UPDATE agent_runs SET repository_id = :repo, execution_profile_id = :profile"), {"repo": REPOSITORY_ID.hex, "profile": PROFILE_ID.hex})
    conn.execute(sa.text("UPDATE requirements SET organization_id = :org, project_id = :project, scope = CASE WHEN scope = 'GLOBAL' THEN 'ORGANIZATION' ELSE 'CUSTOMER' END"), {"org": ORG_ID.hex, "project": PROJECT_ID.hex})


def downgrade():
    conn = op.get_bind()
    conn.execute(sa.text("UPDATE requirements SET scope = CASE WHEN scope = 'ORGANIZATION' THEN 'GLOBAL' WHEN scope = 'CUSTOMER' THEN 'TENANT' ELSE scope END"))
    requirements_table = sa.Table("requirements", sa.MetaData(), autoload_with=conn)
    for constraint in list(requirements_table.constraints):
        if isinstance(constraint, sa.CheckConstraint) and "scope" in str(constraint.sqltext):
            requirements_table.constraints.remove(constraint)
    with op.batch_alter_table("requirements", copy_from=requirements_table, recreate="always") as batch:
        batch.drop_column("project_id")
        batch.drop_column("organization_id")
        batch.create_check_constraint("valid_scope", "(scope = 'GLOBAL' AND tenant_id IS NULL) OR (scope = 'TENANT' AND tenant_id IS NOT NULL)")

    for table, columns in (
        ("agent_runs", ("execution_profile_id", "repository_id", "project_id", "organization_id")),
        ("agent_jobs", ("execution_profile_id", "repository_id", "project_id", "organization_id")),
        ("tickets", ("project_id", "organization_id")),
    ):
        reflected = sa.Table(table, sa.MetaData(), autoload_with=conn)
        with op.batch_alter_table(table, copy_from=reflected, recreate="always") as batch:
            for column in columns:
                batch.drop_column(column)
    for table in ("project_execution_profiles", "project_repositories", "project_customers", "project_memberships", "projects", "organization_memberships", "organizations"):
        op.drop_table(table)
