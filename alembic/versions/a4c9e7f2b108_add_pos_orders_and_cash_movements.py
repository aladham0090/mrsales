"""add pos_orders, pos_order_items and store_cash_movements (V1.0.0.4)

Revision ID: a4c9e7f2b108
Revises: f3a8d51c9b64
Create Date: 2026-08-31 08:30:00.000000+00:00
"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = 'a4c9e7f2b108'
down_revision: str | None = 'f3a8d51c9b64'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NEW_AUDIT_ACTIONS = (
    'POS_ORDER_CREATED',
    'POS_ORDER_COMPLETED',
    'POS_ORDER_VOIDED',
)

_POS_ORDER_STATUS = postgresql.ENUM(
    'PENDING', 'COMPLETED', 'VOIDED', name='pos_order_status'
)
_PAYMENT_METHOD = postgresql.ENUM(
    'CASH', 'CARD', 'WALLET_INSTAPAY', 'WALLET_VODAFONE', name='payment_method'
)
_CASH_DIRECTION = postgresql.ENUM('IN', 'OUT', name='cash_movement_direction')
_CASH_SOURCE = postgresql.ENUM(
    'POS_SALE', 'POS_VOID', name='cash_movement_source'
)


def upgrade() -> None:
    bind = op.get_bind()
    for enum in (_POS_ORDER_STATUS, _PAYMENT_METHOD, _CASH_DIRECTION, _CASH_SOURCE):
        enum.create(bind, checkfirst=True)

    op.create_table(
        'pos_orders',
        sa.Column('store_id', sa.UUID(), nullable=False),
        sa.Column('cashier_user_id', sa.UUID(), nullable=True),
        sa.Column('receipt_number', sa.Integer(), nullable=True),
        sa.Column('idempotency_key', sa.String(length=128), nullable=False),
        sa.Column(
            'status',
            postgresql.ENUM(name='pos_order_status', create_type=False),
            nullable=False,
        ),
        sa.Column(
            'payment_method',
            postgresql.ENUM(name='payment_method', create_type=False),
            nullable=False,
        ),
        sa.Column('subtotal', sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column('discount_total', sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column('total', sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column('currency', sa.String(length=3), nullable=False),
        sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('voided_at', sa.DateTime(timezone=True), nullable=True),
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
        sa.CheckConstraint('subtotal >= 0', name='ck_pos_orders_subtotal_non_negative'),
        sa.CheckConstraint(
            'discount_total >= 0', name='ck_pos_orders_discount_non_negative'
        ),
        sa.CheckConstraint('total >= 0', name='ck_pos_orders_total_non_negative'),
        sa.CheckConstraint(
            'discount_total <= subtotal',
            name='ck_pos_orders_discount_within_subtotal',
        ),
        sa.CheckConstraint(
            'total = subtotal - discount_total', name='ck_pos_orders_total_consistent'
        ),
        sa.CheckConstraint(
            'receipt_number IS NULL OR receipt_number > 0',
            name='ck_pos_orders_receipt_number_positive',
        ),
        sa.CheckConstraint(
            'length(idempotency_key) > 0',
            name='ck_pos_orders_idempotency_key_present',
        ),
        sa.ForeignKeyConstraint(['store_id'], ['stores.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(
            ['cashier_user_id'], ['users.id'], ondelete='SET NULL'
        ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint(
            'store_id', 'receipt_number', name='uq_pos_orders_store_receipt_number'
        ),
        sa.UniqueConstraint(
            'store_id', 'idempotency_key', name='uq_pos_orders_store_idempotency_key'
        ),
    )
    op.create_index('ix_pos_orders_store_id', 'pos_orders', ['store_id'])
    op.create_index(
        'ix_pos_orders_store_status', 'pos_orders', ['store_id', 'status']
    )
    op.create_index('ix_pos_orders_created_at', 'pos_orders', ['created_at'])

    op.create_table(
        'pos_order_items',
        sa.Column('pos_order_id', sa.UUID(), nullable=False),
        sa.Column('product_id', sa.UUID(), nullable=False),
        sa.Column('product_name_snapshot', sa.String(length=200), nullable=False),
        sa.Column(
            'unit_price_snapshot', sa.Numeric(precision=12, scale=2), nullable=False
        ),
        sa.Column('quantity', sa.Integer(), nullable=False),
        sa.Column(
            'discount_snapshot', sa.Numeric(precision=12, scale=2), nullable=False
        ),
        sa.Column('line_total', sa.Numeric(precision=12, scale=2), nullable=False),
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
        sa.CheckConstraint('quantity > 0', name='ck_pos_order_items_quantity_positive'),
        sa.CheckConstraint(
            'unit_price_snapshot >= 0', name='ck_pos_order_items_price_non_negative'
        ),
        sa.CheckConstraint(
            'discount_snapshot >= 0', name='ck_pos_order_items_discount_non_negative'
        ),
        sa.CheckConstraint(
            'line_total >= 0', name='ck_pos_order_items_line_total_non_negative'
        ),
        sa.CheckConstraint(
            'line_total = (unit_price_snapshot * quantity) - discount_snapshot',
            name='ck_pos_order_items_line_total_consistent',
        ),
        sa.ForeignKeyConstraint(
            ['pos_order_id'], ['pos_orders.id'], ondelete='CASCADE'
        ),
        sa.ForeignKeyConstraint(
            ['product_id'], ['products.id'], ondelete='RESTRICT'
        ),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(
        'ix_pos_order_items_pos_order_id', 'pos_order_items', ['pos_order_id']
    )
    op.create_index(
        'ix_pos_order_items_product_id', 'pos_order_items', ['product_id']
    )

    op.create_table(
        'store_cash_movements',
        sa.Column('store_id', sa.UUID(), nullable=False),
        sa.Column('amount', sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column(
            'direction',
            postgresql.ENUM(name='cash_movement_direction', create_type=False),
            nullable=False,
        ),
        sa.Column(
            'source',
            postgresql.ENUM(name='cash_movement_source', create_type=False),
            nullable=False,
        ),
        sa.Column('pos_order_id', sa.UUID(), nullable=True),
        sa.Column('created_by_user_id', sa.UUID(), nullable=True),
        sa.Column(
            'created_at',
            sa.DateTime(timezone=True),
            server_default=sa.text('now()'),
            nullable=False,
        ),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.CheckConstraint(
            'amount > 0', name='ck_store_cash_movements_amount_positive'
        ),
        sa.ForeignKeyConstraint(['store_id'], ['stores.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(
            ['pos_order_id'], ['pos_orders.id'], ondelete='SET NULL'
        ),
        sa.ForeignKeyConstraint(
            ['created_by_user_id'], ['users.id'], ondelete='SET NULL'
        ),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(
        'ix_store_cash_movements_store_created',
        'store_cash_movements',
        ['store_id', 'created_at'],
    )
    op.create_index(
        'ix_store_cash_movements_pos_order_id',
        'store_cash_movements',
        ['pos_order_id'],
    )

    with op.get_context().autocommit_block():
        for value in _NEW_AUDIT_ACTIONS:
            op.execute(f"ALTER TYPE audit_action ADD VALUE IF NOT EXISTS '{value}'")


def downgrade() -> None:
    op.drop_index(
        'ix_store_cash_movements_pos_order_id', table_name='store_cash_movements'
    )
    op.drop_index(
        'ix_store_cash_movements_store_created', table_name='store_cash_movements'
    )
    op.drop_table('store_cash_movements')
    op.drop_index('ix_pos_order_items_product_id', table_name='pos_order_items')
    op.drop_index('ix_pos_order_items_pos_order_id', table_name='pos_order_items')
    op.drop_table('pos_order_items')
    op.drop_index('ix_pos_orders_created_at', table_name='pos_orders')
    op.drop_index('ix_pos_orders_store_status', table_name='pos_orders')
    op.drop_index('ix_pos_orders_store_id', table_name='pos_orders')
    op.drop_table('pos_orders')
    for name in (
        'cash_movement_source',
        'cash_movement_direction',
        'payment_method',
        'pos_order_status',
    ):
        postgresql.ENUM(name=name).drop(op.get_bind(), checkfirst=True)
    # audit_action enum values are left in place (PostgreSQL cannot drop one).
