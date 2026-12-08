"""Keep application tables accessible only through the authenticated backend.

Revision ID: d81020261208
Revises: b81c16e70739
"""
from alembic import op
import sqlalchemy as sa

revision = "d81020261208"
down_revision = "b81c16e70739"
branch_labels = None
depends_on = None
TABLES = ("users", "accounts", "transactions", "devices", "merchants", "countries",
          "alerts", "labels", "audit_logs", "alembic_version")


def upgrade():
    connection = op.get_bind()
    for table in TABLES:
        op.execute(f'ALTER TABLE public."{table}" ENABLE ROW LEVEL SECURITY')
        for role in ("anon", "authenticated"):
            if connection.scalar(sa.text("SELECT EXISTS(SELECT 1 FROM pg_roles WHERE rolname=:role)"), {"role": role}):
                op.execute(f'REVOKE ALL ON TABLE public."{table}" FROM "{role}"')


def downgrade():
    # Do not restore public grants when rolling back.
    for table in TABLES:
        op.execute(f'ALTER TABLE public."{table}" DISABLE ROW LEVEL SECURITY')
