"""add pos_shifts, order_dispatches, pos_orders.shift_id, delivery-agent role (V1.0.0.5)

Revision ID: b7d1e0a4c592
Revises: a4c9e7f2b108
Create Date: 2026-08-31 15:30:00.000000+00:00
"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = 'b7d1e0a4c592'
down_revision: str | None = 'a4c9e7f2b108'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NEW_AUDIT_ACTIONS = (
    'POS_SHIFT_OPENED',
    'POS_SHIFT_CLOSED',
    'ORDER_DISPATCH_CREATED',
    'ORDER_DISPATCH_CLAIMED',
    'ORDER_DISPATCH_STATUS_CHANGED',
)

_SHIFT_STATUS = postgresql.ENUM('RUNNING', 'ENDED', name='shift_status')
_DISPATCH_STATUS = postgresql.ENUM(
    'PENDING', 'CLAIMED', 'PICKED_UP', 'DELIVERED', 'CANCELLED',
    name='dispatch_status',
)


def upgrade() -> None:
    bind = op.get_bind()
    for enum in (_SHIFT_STATUS, _DISPATCH_STATUS):
        enum.create(bind, checkfirst=True)

    # --- pos_shifts ------------------------------------------------------
    op.create_table(
        'pos_shifts',
        sa.Column('store_id', sa.UUID(), nullable=False),
        sa.Column('employee_user_id', sa.UUID(), nullable=True),
        sa.Column(
            'status',
            postgresql.ENUM(name='shift_status', create_type=False),
            nullable=False,
        ),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('ended_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('orders_total', sa.Integer(), nullable=False),
        sa.Column('orders_completed', sa.Integer(), nullable=False),
        sa.Column('orders_voided', sa.Integer(), nullable=False),
        sa.Column('gross_sales', sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column('net_sales', sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column('currency', sa.String(length=3), nullable=False),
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
        sa.CheckConstraint(
            'ended_at IS NULL OR ended_at >= started_at',
            name='ck_pos_shifts_ended_after_started',
        ),
        sa.CheckConstraint(
            'orders_total >= 0', name='ck_pos_shifts_orders_total_non_negative'
        ),
        sa.CheckConstraint(
            'orders_completed >= 0',
            name='ck_pos_shifts_orders_completed_non_negative',
        ),
        sa.CheckConstraint(
            'orders_voided >= 0',
            name='ck_pos_shifts_orders_voided_non_negative',
        ),
        sa.CheckConstraint(
            'gross_sales >= 0', name='ck_pos_shifts_gross_non_negative'
        ),
        sa.CheckConstraint(
            'net_sales >= 0', name='ck_pos_shifts_net_non_negative'
        ),
        sa.ForeignKeyConstraint(['store_id'], ['stores.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(
            ['employee_user_id'], ['users.id'], ondelete='SET NULL'
        ),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(
        'uq_pos_shifts_one_open_per_employee',
        'pos_shifts',
        ['store_id', 'employee_user_id'],
        unique=True,
        postgresql_where=sa.text("status = 'RUNNING'"),
    )
    op.create_index(
        'ix_pos_shifts_store_status', 'pos_shifts', ['store_id', 'status']
    )
    op.create_index(
        'ix_pos_shifts_store_started_at', 'pos_shifts', ['store_id', 'started_at']
    )
    op.create_index(
        'ix_pos_shifts_employee_user_id', 'pos_shifts', ['employee_user_id']
    )

    # --- pos_orders.shift_id -------------------------------------------
    op.add_column(
        'pos_orders', sa.Column('shift_id', sa.UUID(), nullable=True)
    )
    op.create_foreign_key(
        'fk_pos_orders_shift_id',
        'pos_orders',
        'pos_shifts',
        ['shift_id'],
        ['id'],
        ondelete='SET NULL',
    )
    op.create_index('ix_pos_orders_shift_id', 'pos_orders', ['shift_id'])

    # --- order_dispatches --------------------------------------------
    op.create_table(
        'order_dispatches',
        sa.Column('order_id', sa.UUID(), nullable=False),
        sa.Column('store_id', sa.UUID(), nullable=False),
        sa.Column('assigned_user_id', sa.UUID(), nullable=True),
        sa.Column(
            'status',
            postgresql.ENUM(name='dispatch_status', create_type=False),
            nullable=False,
        ),
        sa.Column('shipping_address', sa.Text(), nullable=True),
        sa.Column('note', sa.Text(), nullable=True),
        sa.Column('claimed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('picked_up_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('delivered_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('cancelled_at', sa.DateTime(timezone=True), nullable=True),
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
        sa.ForeignKeyConstraint(['order_id'], ['orders.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['store_id'], ['stores.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(
            ['assigned_user_id'], ['users.id'], ondelete='SET NULL'
        ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('order_id', name='uq_order_dispatches_order_id'),
    )
    op.create_index(
        'ix_order_dispatches_store_status',
        'order_dispatches',
        ['store_id', 'status'],
    )
    op.create_index(
        'ix_order_dispatches_assigned_status',
        'order_dispatches',
        ['assigned_user_id', 'status'],
    )
    op.create_index(
        'ix_order_dispatches_created_at', 'order_dispatches', ['created_at']
    )

    # --- enum value additions (must be outside a txn block) ----------
    with op.get_context().autocommit_block():
        op.execute(
            "ALTER TYPE user_role ADD VALUE IF NOT EXISTS 'STORE_DELIVERY_AGENT'"
        )
        for value in _NEW_AUDIT_ACTIONS:
            op.execute(
                f"ALTER TYPE audit_action ADD VALUE IF NOT EXISTS '{value}'"
            )


def downgrade() -> None:
    op.drop_index(
        'ix_order_dispatches_created_at', table_name='order_dispatches'
    )
    op.drop_index(
        'ix_order_dispatches_assigned_status', table_name='order_dispatches'
    )
    op.drop_index(
        'ix_order_dispatches_store_status', table_name='order_dispatches'
    )
    op.drop_table('order_dispatches')

    op.drop_index('ix_pos_orders_shift_id', table_name='pos_orders')
    op.drop_constraint(
        'fk_pos_orders_shift_id', 'pos_orders', type_='foreignkey'
    )
    op.drop_column('pos_orders', 'shift_id')

    op.drop_index(
        'ix_pos_shifts_employee_user_id', table_name='pos_shifts'
    )
    op.drop_index('ix_pos_shifts_store_started_at', table_name='pos_shifts')
    op.drop_index('ix_pos_shifts_store_status', table_name='pos_shifts')
    op.drop_index(
        'uq_pos_shifts_one_open_per_employee', table_name='pos_shifts'
    )
    op.drop_table('pos_shifts')

    for name in ('dispatch_status', 'shift_status'):
        postgresql.ENUM(name=name).drop(op.get_bind(), checkfirst=True)
    # user_role / audit_action enum values are left in place
    # (PostgreSQL cannot drop an enum value).
