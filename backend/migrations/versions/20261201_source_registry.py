"""Add source registry columns and job_source_links / job_search_history tables

Revision ID: 20261201_source_registry
Revises: 20261201_india_fields
Create Date: 2026-12-01
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "20261201_source_registry"
down_revision: Union[str, None] = "20261201_india_fields"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if insp.has_table("job_sources"):
        existing = {c["name"] for c in insp.get_columns("job_sources")}
        for name, col in [
            ("category", sa.Column("category", sa.String(length=80), nullable=False, server_default="general_portal")),
            ("search_method", sa.Column("search_method", sa.String(length=50), nullable=False, server_default="direct_search_link")),
            ("direct_search_url_template", sa.Column("direct_search_url_template", sa.String(length=1000), nullable=False, server_default="")),
            ("api_available", sa.Column("api_available", sa.Boolean(), nullable=False, server_default=sa.false())),
            ("reliability_level", sa.Column("reliability_level", sa.String(length=40), nullable=False, server_default="high")),
            ("last_error", sa.Column("last_error", sa.Text(), nullable=False, server_default="")),
        ]:
            if name not in existing:
                op.add_column("job_sources", col)


def downgrade() -> None:
    pass
