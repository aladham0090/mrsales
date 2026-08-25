"""add suppliers and product_suppliers

Revision ID: b7c4e1a95d32
Revises: a1f3c9d24e77
Create Date: 2026-08-24 23:10:00.000000+00:00
"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = 'b7c4e1a95d32'
down_revision: str | None = 'a1f3c9d24e77'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NEW_AUDIT_ACTIONS = (
    'SUPPLIER_CREATED',
    'SUPPLIER_UPDATED',
    'SUPPLIER_DEACTIVATED',
)


def upgrade() -> None:
    op.create_table('suppliers',
    sa.Column('store_id', sa.UUID(), nullable=False),
    sa.Column('name', sa.String(length=200), nullable=False),
    sa.Column('contact_person', sa.String(length=200), nullable=True),
    sa.Column('phone', sa.String(length=32), nullable=True),
    sa.Column('email', sa.String(length=255), nullable=True),
    sa.Column('address', sa.Text(), nullable=True),
    sa.Column('payment_terms_days', sa.Integer(), nullable=True),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('payment_terms_days IS NULL OR payment_terms_days >= 0', name='ck_suppliers_payment_terms_non_negative'),
    sa.ForeignKeyConstraint(['store_id'], ['stores.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_suppliers_store_active', 'suppliers', ['store_id', 'is_active'], unique=False)
    op.create_index('ix_suppliers_store_id', 'suppliers', ['store_id'], unique=False)
    op.create_table('product_suppliers',
    sa.Column('product_id', sa.UUID(), nullable=False),
    sa.Column('supplier_id', sa.UUID(), nullable=False),
    sa.Column('cost_price', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('is_primary', sa.Boolean(), nullable=False),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('cost_price >= 0', name='ck_product_suppliers_cost_non_negative'),
    sa.ForeignKeyConstraint(['product_id'], ['products.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['supplier_id'], ['suppliers.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('product_id', 'supplier_id', name='uq_product_suppliers_product_supplier')
    )
    op.create_index('ix_product_suppliers_product_id', 'product_suppliers', ['product_id'], unique=False)
    op.create_index('ix_product_suppliers_supplier_id', 'product_suppliers', ['supplier_id'], unique=False)

    # ALTER TYPE ... ADD VALUE cannot run inside Alembic's transaction.
    with op.get_context().autocommit_block():
        for value in _NEW_AUDIT_ACTIONS:
            op.execute(f"ALTER TYPE audit_action ADD VALUE IF NOT EXISTS '{value}'")


def downgrade() -> None:
    op.drop_index('ix_product_suppliers_supplier_id', table_name='product_suppliers')
    op.drop_index('ix_product_suppliers_product_id', table_name='product_suppliers')
    op.drop_table('product_suppliers')
    op.drop_index('ix_suppliers_store_id', table_name='suppliers')
    op.drop_index('ix_suppliers_store_active', table_name='suppliers')
    op.drop_table('suppliers')
    # Postgres has no ALTER TYPE ... DROP VALUE; the added audit_action values
    # simply become unused on downgrade (same reasoning as 0c6726dfa2ce).
