"""add purchase orders, items and payments

Revision ID: d9e6a3c17b58
Revises: c8d5f2b06e41
Create Date: 2026-08-25 00:10:00.000000+00:00
"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = 'd9e6a3c17b58'
down_revision: str | None = 'c8d5f2b06e41'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NEW_AUDIT_ACTIONS = (
    'PURCHASE_ORDER_CREATED',
    'PURCHASE_ORDER_SENT',
    'PURCHASE_ORDER_RECEIVED',
    'PURCHASE_ORDER_CANCELLED',
    'PURCHASE_ORDER_PAYMENT_RECORDED',
)


def upgrade() -> None:
    op.create_table('purchase_orders',
    sa.Column('store_id', sa.UUID(), nullable=False),
    sa.Column('supplier_id', sa.UUID(), nullable=False),
    sa.Column('po_number', sa.String(length=32), nullable=False),
    sa.Column('status', sa.Enum('DRAFT', 'SENT', 'PARTIALLY_RECEIVED', 'RECEIVED', 'CANCELLED', name='purchase_order_status'), nullable=False),
    sa.Column('payment_status', sa.Enum('UNPAID', 'PARTIALLY_PAID', 'PAID', 'OVERDUE', name='purchase_order_payment_status'), nullable=False),
    sa.Column('subtotal', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('tax_total', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('total_cost', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('amount_paid', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('remaining_amount', sa.Numeric(precision=12, scale=2), sa.Computed('total_cost - amount_paid', persisted=True), nullable=False),
    sa.Column('due_date', sa.Date(), nullable=True),
    sa.Column('expected_delivery_date', sa.Date(), nullable=True),
    sa.Column('sent_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('received_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('created_by_user_id', sa.UUID(), nullable=True),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('amount_paid >= 0 AND amount_paid <= total_cost', name='ck_purchase_orders_paid_within_total'),
    sa.CheckConstraint('subtotal >= 0 AND tax_total >= 0 AND total_cost >= 0', name='ck_purchase_orders_amounts_non_negative'),
    sa.CheckConstraint('total_cost = subtotal + tax_total', name='ck_purchase_orders_total_consistent'),
    sa.ForeignKeyConstraint(['created_by_user_id'], ['users.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['store_id'], ['stores.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['supplier_id'], ['suppliers.id'], ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('store_id', 'po_number', name='uq_purchase_orders_store_number')
    )
    op.create_index('ix_purchase_orders_store_due_date', 'purchase_orders', ['store_id', 'due_date'], unique=False)
    op.create_index('ix_purchase_orders_store_id', 'purchase_orders', ['store_id'], unique=False)
    op.create_index('ix_purchase_orders_store_status', 'purchase_orders', ['store_id', 'status'], unique=False)
    op.create_index('ix_purchase_orders_store_supplier', 'purchase_orders', ['store_id', 'supplier_id'], unique=False)

    op.create_table('purchase_order_items',
    sa.Column('purchase_order_id', sa.UUID(), nullable=False),
    sa.Column('product_id', sa.UUID(), nullable=False),
    sa.Column('quantity_ordered', sa.Numeric(precision=12, scale=3), nullable=False),
    sa.Column('quantity_received', sa.Numeric(precision=12, scale=3), nullable=False),
    sa.Column('unit_cost', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('line_total', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.CheckConstraint('line_total >= 0', name='ck_purchase_order_items_line_total_non_negative'),
    sa.CheckConstraint('quantity_ordered > 0', name='ck_purchase_order_items_quantity_positive'),
    sa.CheckConstraint('quantity_received >= 0 AND quantity_received <= quantity_ordered', name='ck_purchase_order_items_received_within_ordered'),
    sa.CheckConstraint('unit_cost >= 0', name='ck_purchase_order_items_cost_non_negative'),
    sa.ForeignKeyConstraint(['product_id'], ['products.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['purchase_order_id'], ['purchase_orders.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_purchase_order_items_product_id', 'purchase_order_items', ['product_id'], unique=False)
    op.create_index('ix_purchase_order_items_purchase_order_id', 'purchase_order_items', ['purchase_order_id'], unique=False)

    op.create_table('purchase_order_payments',
    sa.Column('purchase_order_id', sa.UUID(), nullable=False),
    sa.Column('amount', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('paid_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('method', sa.String(length=32), nullable=True),
    sa.Column('recorded_by_user_id', sa.UUID(), nullable=True),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.CheckConstraint('amount > 0', name='ck_purchase_order_payments_amount_positive'),
    sa.ForeignKeyConstraint(['purchase_order_id'], ['purchase_orders.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['recorded_by_user_id'], ['users.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_purchase_order_payments_purchase_order_id', 'purchase_order_payments', ['purchase_order_id'], unique=False)

    with op.get_context().autocommit_block():
        for value in _NEW_AUDIT_ACTIONS:
            op.execute(f"ALTER TYPE audit_action ADD VALUE IF NOT EXISTS '{value}'")


def downgrade() -> None:
    op.drop_index('ix_purchase_order_payments_purchase_order_id', table_name='purchase_order_payments')
    op.drop_table('purchase_order_payments')
    op.drop_index('ix_purchase_order_items_purchase_order_id', table_name='purchase_order_items')
    op.drop_index('ix_purchase_order_items_product_id', table_name='purchase_order_items')
    op.drop_table('purchase_order_items')
    op.drop_index('ix_purchase_orders_store_supplier', table_name='purchase_orders')
    op.drop_index('ix_purchase_orders_store_status', table_name='purchase_orders')
    op.drop_index('ix_purchase_orders_store_id', table_name='purchase_orders')
    op.drop_index('ix_purchase_orders_store_due_date', table_name='purchase_orders')
    op.drop_table('purchase_orders')
    bind = op.get_bind()
    for enum_name in ('purchase_order_status', 'purchase_order_payment_status'):
        sa.Enum(name=enum_name).drop(bind, checkfirst=True)
