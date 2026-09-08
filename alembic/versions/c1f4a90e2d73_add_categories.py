"""add categories, products.category_id, category + password audit actions (V1.0.0.7)

Revision ID: c1f4a90e2d73
Revises: b7d1e0a4c592
Create Date: 2026-09-06 12:00:00.000000+00:00
"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = 'c1f4a90e2d73'
down_revision: str | None = 'b7d1e0a4c592'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NEW_AUDIT_ACTIONS = (
    'PASSWORD_CHANGED',
    'CATEGORY_CREATED',
    'CATEGORY_UPDATED',
    'CATEGORY_DEACTIVATED',
)


def upgrade() -> None:
    # --- categories ----------------------------------------------------
    op.create_table(
        'categories',
        sa.Column('store_id', sa.UUID(), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column(
            'sort_order',
            sa.Integer(),
            server_default='0',
            nullable=False,
        ),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            'created_at',
            sa.DateTime(timezone=True),
            server_default=sa.text('now()'),
            nullable=False,
        ),
        sa.Column(
            'updated_at',
            sa.DateTime(timezone=True),
            server_default=sa.text('now()'),
            nullable=False,
        ),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(['store_id'], ['stores.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('store_id', 'name', name='uq_categories_store_name'),
    )
    op.create_index('ix_categories_store_id', 'categories', ['store_id'])
    op.create_index(
        'ix_categories_store_active', 'categories', ['store_id', 'is_active']
    )

    # --- products.category_id ----------------------------------------
    op.add_column(
        'products', sa.Column('category_id', sa.UUID(), nullable=True)
    )
    op.create_foreign_key(
        'fk_products_category_id',
        'products',
        'categories',
        ['category_id'],
        ['id'],
        ondelete='SET NULL',
    )
    op.create_index('ix_products_category_id', 'products', ['category_id'])

    # --- enum value additions (must be outside a txn block) ----------
    with op.get_context().autocommit_block():
        for value in _NEW_AUDIT_ACTIONS:
            op.execute(
                f"ALTER TYPE audit_action ADD VALUE IF NOT EXISTS '{value}'"
            )


def downgrade() -> None:
    op.drop_index('ix_products_category_id', table_name='products')
    op.drop_constraint(
        'fk_products_category_id', 'products', type_='foreignkey'
    )
    op.drop_column('products', 'category_id')

    op.drop_index('ix_categories_store_active', table_name='categories')
    op.drop_index('ix_categories_store_id', table_name='categories')
    op.drop_table('categories')
    # audit_action enum values are left in place
    # (PostgreSQL cannot drop an enum value).
