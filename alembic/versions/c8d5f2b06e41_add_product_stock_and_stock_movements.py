"""add product stock columns and stock_movements

Revision ID: c8d5f2b06e41
Revises: b7c4e1a95d32
Create Date: 2026-08-24 23:40:00.000000+00:00
"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = 'c8d5f2b06e41'
down_revision: str | None = 'b7c4e1a95d32'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('products', sa.Column('stock_quantity', sa.Numeric(precision=12, scale=3), server_default='0', nullable=False))
    op.add_column('products', sa.Column('low_stock_threshold', sa.Numeric(precision=12, scale=3), nullable=True))
    op.add_column('products', sa.Column('reorder_point', sa.Numeric(precision=12, scale=3), nullable=True))
    op.add_column('products', sa.Column('track_inventory', sa.Boolean(), server_default='true', nullable=False))
    op.create_check_constraint('ck_products_stock_non_negative', 'products', 'stock_quantity >= 0')
    op.create_check_constraint('ck_products_low_stock_non_negative', 'products', 'low_stock_threshold IS NULL OR low_stock_threshold >= 0')
    op.create_check_constraint('ck_products_reorder_point_non_negative', 'products', 'reorder_point IS NULL OR reorder_point >= 0')

    op.create_table('stock_movements',
    sa.Column('store_id', sa.UUID(), nullable=False),
    sa.Column('product_id', sa.UUID(), nullable=False),
    sa.Column('quantity_delta', sa.Numeric(precision=12, scale=3), nullable=False),
    sa.Column('reason', sa.Enum('PURCHASE_RECEIVED', 'ORDER_SOLD', 'MANUAL_ADJUSTMENT', 'RETURN_RESTOCK', name='stock_movement_reason'), nullable=False),
    sa.Column('reference_type', sa.String(length=32), nullable=True),
    sa.Column('reference_id', sa.UUID(), nullable=True),
    sa.Column('resulting_quantity', sa.Numeric(precision=12, scale=3), nullable=False),
    sa.Column('created_by_user_id', sa.UUID(), nullable=True),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.ForeignKeyConstraint(['created_by_user_id'], ['users.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['product_id'], ['products.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['store_id'], ['stores.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_stock_movements_reference', 'stock_movements', ['reference_type', 'reference_id'], unique=False)
    op.create_index('ix_stock_movements_store_created', 'stock_movements', ['store_id', 'created_at'], unique=False)
    op.create_index('ix_stock_movements_store_product_created', 'stock_movements', ['store_id', 'product_id', 'created_at'], unique=False)

    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE audit_action ADD VALUE IF NOT EXISTS 'STOCK_ADJUSTED'")


def downgrade() -> None:
    op.drop_index('ix_stock_movements_store_product_created', table_name='stock_movements')
    op.drop_index('ix_stock_movements_store_created', table_name='stock_movements')
    op.drop_index('ix_stock_movements_reference', table_name='stock_movements')
    op.drop_table('stock_movements')
    sa.Enum(name='stock_movement_reason').drop(op.get_bind(), checkfirst=True)

    op.drop_constraint('ck_products_reorder_point_non_negative', 'products', type_='check')
    op.drop_constraint('ck_products_low_stock_non_negative', 'products', type_='check')
    op.drop_constraint('ck_products_stock_non_negative', 'products', type_='check')
    op.drop_column('products', 'track_inventory')
    op.drop_column('products', 'reorder_point')
    op.drop_column('products', 'low_stock_threshold')
    op.drop_column('products', 'stock_quantity')
