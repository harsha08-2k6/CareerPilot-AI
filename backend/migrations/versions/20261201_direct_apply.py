"""Add application profile fields and submission log table

Revision ID: 20261201_direct_apply
Revises: 20261201_source_registry
Create Date: 2026-12-01
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "20261201_direct_apply"
down_revision: Union[str, None] = "20261201_source_registry"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if insp.has_table("candidate_profiles"):
        existing = {c["name"] for c in insp.get_columns("candidate_profiles")}
        for name, col in [
            ("current_city", sa.Column("current_city", sa.String(length=120), nullable=False, server_default="")),
            ("state", sa.Column("state", sa.String(length=120), nullable=False, server_default="")),
            ("country", sa.Column("country", sa.String(length=80), nullable=False, server_default="India")),
            ("specialization", sa.Column("specialization", sa.String(length=255), nullable=False, server_default="")),
            ("education_status", sa.Column("education_status", sa.String(length=120), nullable=False, server_default="")),
            ("work_authorization_india", sa.Column("work_authorization_india", sa.String(length=120), nullable=False, server_default="")),
            ("willing_to_relocate_india", sa.Column("willing_to_relocate_india", sa.Boolean(), nullable=False, server_default=sa.true())),
            ("expected_stipend_salary", sa.Column("expected_stipend_salary", sa.String(length=120), nullable=False, server_default="")),
        ]:
            if name not in existing:
                op.add_column("candidate_profiles", col)
    if insp.has_table("applications"):
        existing = {c["name"] for c in insp.get_columns("applications")}
        if "portal_name" not in existing:
            op.add_column("applications", sa.Column("portal_name", sa.String(length=120), nullable=False, server_default=""))
        if "application_form_data" not in existing:
            op.add_column("applications", sa.Column("application_form_data", sa.JSON(), nullable=False, server_default="{}"))


def downgrade() -> None:
    pass
