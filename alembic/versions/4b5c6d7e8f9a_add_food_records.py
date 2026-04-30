"""add food_records

Revision ID: 4b5c6d7e8f9a
Revises: 3a1b2c3d4e5f
Create Date: 2026-05-01 01:30:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "4b5c6d7e8f9a"
down_revision: Union[str, None] = "3a1b2c3d4e5f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "food_records",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("meal_type", sa.String(16), nullable=False),
        sa.Column("raw_text", sa.String(500), nullable=False),
        sa.Column("parsed_foods", postgresql.JSONB(), nullable=True),
        sa.Column("nutrition", postgresql.JSONB(), nullable=True),
        sa.Column("calories_est", sa.Float(), nullable=True),
        sa.Column("protein_est", sa.Float(), nullable=True),
        sa.Column("carbs_est", sa.Float(), nullable=True),
        sa.Column("fat_est", sa.Float(), nullable=True),
        sa.Column("fiber_est", sa.Float(), nullable=True),
        sa.Column("health_score", sa.Float(), nullable=True),
        sa.Column("ai_confidence", sa.Float(), nullable=True),
        sa.Column(
            "recorded_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_food_records_user_id_recorded_at",
        "food_records",
        ["user_id", sa.text("recorded_at DESC")],
    )


def downgrade() -> None:
    op.drop_index("ix_food_records_user_id_recorded_at", table_name="food_records")
    op.drop_table("food_records")
