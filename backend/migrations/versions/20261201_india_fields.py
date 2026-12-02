"""Add India location and experience fields to jobs

Revision ID: 20261201_india_fields
Revises:
Create Date: 2026-12-01
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "20261201_india_fields"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if insp.has_table("jobs"):
        existing = {c["name"] for c in insp.get_columns("jobs")}
        if "country" not in existing:
            op.add_column("jobs", sa.Column("country", sa.String(length=80), nullable=False, server_default=""))
        if "city" not in existing:
            op.add_column("jobs", sa.Column("city", sa.String(length=120), nullable=False, server_default=""))
        if "is_india_verified" not in existing:
            op.add_column("jobs", sa.Column("is_india_verified", sa.Boolean(), nullable=False, server_default=sa.false()))
        if "required_experience" not in existing:
            op.add_column("jobs", sa.Column("required_experience", sa.String(length=120), nullable=False, server_default=""))
        if "internship_duration" not in existing:
            op.add_column("jobs", sa.Column("internship_duration", sa.String(length=80), nullable=False, server_default=""))


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if insp.has_table("jobs"):
        existing = {c["name"] for c in insp.get_columns("jobs")}
        for col in ["internship_duration", "required_experience", "is_india_verified", "city", "country"]:
            if col in existing:
                op.drop_column("jobs", col)
