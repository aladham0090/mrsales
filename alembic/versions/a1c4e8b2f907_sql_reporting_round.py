"""SQL reporting round: expenses, product price history, campaign performance, cost snapshots, finance permission audit actions

Revision ID: a1c4e8b2f907
Revises: d4e8b21f6a97
Create Date: 2026-09-16 18:00:00.000000+00:00
"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = 'a1c4e8b2f907'
down_revision: str | None = 'd4e8b21f6a97'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NEW_AUDIT_ACTIONS = (
    'EXPENSE_CREATED',
    'EXPENSE_UPDATED',
    'EXPENSE_DELETED',
    'PRODUCT_PRICE_CHANGED',
    'CAMPAIGN_PERFORMANCE_RECORDED',
)

_EXPENSE_STATUS = postgresql.ENUM(
    'PENDING', 'APPROVED', 'REJECTED', name='expense_status'
)


def upgrade() -> None:
    # --- cost snapshots on order_items / pos_order_items -------------------
    op.add_column(
        'order_items', sa.Column('cost_price_snapshot', sa.Numeric(12, 2), nullable=True)
    )
    op.create_check_constraint(
        'ck_order_items_cost_non_negative',
        'order_items',
        'cost_price_snapshot IS NULL OR cost_price_snapshot >= 0',
    )
    op.add_column(
        'pos_order_items',
        sa.Column('cost_price_snapshot', sa.Numeric(12, 2), nullable=True),
    )
    op.create_check_constraint(
        'ck_pos_order_items_cost_non_negative',
        'pos_order_items',
        'cost_price_snapshot IS NULL OR cost_price_snapshot >= 0',
    )

    # --- expenses ------------------------------------------------------------
    bind = op.get_bind()
    _EXPENSE_STATUS.create(bind, checkfirst=True)

    op.create_table(
        'expenses',
        sa.Column('store_id', sa.UUID(), nullable=False),
        sa.Column('category', sa.String(length=100), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('amount', sa.Numeric(12, 2), nullable=False),
        sa.Column('currency', sa.String(length=3), nullable=False, server_default='EGP'),
        sa.Column('expense_date', sa.Date(), nullable=False),
        sa.Column(
            'is_recurring', sa.Boolean(), server_default='false', nullable=False
        ),
        sa.Column(
            'status',
            postgresql.ENUM(name='expense_status', create_type=False),
            nullable=False,
            server_default='APPROVED',
        ),
        sa.Column('created_by_user_id', sa.UUID(), nullable=True),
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
        sa.ForeignKeyConstraint(
            ['created_by_user_id'], ['users.id'], ondelete='SET NULL'
        ),
        sa.PrimaryKeyConstraint('id'),
        sa.CheckConstraint('amount > 0', name='ck_expenses_amount_positive'),
        sa.CheckConstraint(
            'length(currency) = 3', name='ck_expenses_currency_iso'
        ),
        sa.CheckConstraint(
            'length(category) > 0', name='ck_expenses_category_present'
        ),
    )
    op.create_index('ix_expenses_store_id', 'expenses', ['store_id'])
    op.create_index('ix_expenses_store_date', 'expenses', ['store_id', 'expense_date'])
    op.create_index('ix_expenses_store_status', 'expenses', ['store_id', 'status'])
    op.create_index('ix_expenses_store_category', 'expenses', ['store_id', 'category'])

    # --- product_price_history ------------------------------------------------
    op.create_table(
        'product_price_history',
        sa.Column('product_id', sa.UUID(), nullable=False),
        sa.Column('old_price', sa.Numeric(12, 2), nullable=False),
        sa.Column('new_price', sa.Numeric(12, 2), nullable=False),
        sa.Column('changed_by_user_id', sa.UUID(), nullable=True),
        sa.Column(
            'changed_at',
            sa.DateTime(timezone=True),
            server_default=sa.text('now()'),
            nullable=False,
        ),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(['product_id'], ['products.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(
            ['changed_by_user_id'], ['users.id'], ondelete='SET NULL'
        ),
        sa.PrimaryKeyConstraint('id'),
        sa.CheckConstraint(
            'old_price >= 0', name='ck_product_price_history_old_non_negative'
        ),
        sa.CheckConstraint(
            'new_price >= 0', name='ck_product_price_history_new_non_negative'
        ),
    )
    op.create_index(
        'ix_product_price_history_product_id', 'product_price_history', ['product_id']
    )
    op.create_index(
        'ix_product_price_history_changed_at', 'product_price_history', ['changed_at']
    )

    # --- campaign_performance --------------------------------------------------
    op.create_table(
        'campaign_performance',
        sa.Column('campaign_id', sa.UUID(), nullable=False),
        sa.Column('reported_on', sa.Date(), nullable=False),
        sa.Column('amount_spent', sa.Numeric(12, 2), nullable=False),
        sa.Column('leads', sa.Integer(), server_default='0', nullable=False),
        sa.Column('conversions', sa.Integer(), server_default='0', nullable=False),
        sa.Column(
            'attributed_revenue',
            sa.Numeric(12, 2),
            server_default='0.00',
            nullable=False,
        ),
        sa.Column('reported_by_user_id', sa.UUID(), nullable=True),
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
        sa.ForeignKeyConstraint(['campaign_id'], ['campaigns.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(
            ['reported_by_user_id'], ['users.id'], ondelete='SET NULL'
        ),
        sa.PrimaryKeyConstraint('id'),
        sa.CheckConstraint(
            'amount_spent >= 0', name='ck_campaign_performance_spend_non_negative'
        ),
        sa.CheckConstraint(
            'leads >= 0', name='ck_campaign_performance_leads_non_negative'
        ),
        sa.CheckConstraint(
            'conversions >= 0', name='ck_campaign_performance_conversions_non_negative'
        ),
        sa.CheckConstraint(
            'attributed_revenue >= 0',
            name='ck_campaign_performance_revenue_non_negative',
        ),
    )
    op.create_index(
        'ix_campaign_performance_campaign_id', 'campaign_performance', ['campaign_id']
    )
    op.create_index(
        'ix_campaign_performance_reported_on', 'campaign_performance', ['reported_on']
    )

    # --- enum value additions (must be outside a txn block) ------------------
    with op.get_context().autocommit_block():
        for value in _NEW_AUDIT_ACTIONS:
            op.execute(
                f"ALTER TYPE audit_action ADD VALUE IF NOT EXISTS '{value}'"
            )


def downgrade() -> None:
    op.drop_index(
        'ix_campaign_performance_reported_on', table_name='campaign_performance'
    )
    op.drop_index(
        'ix_campaign_performance_campaign_id', table_name='campaign_performance'
    )
    op.drop_table('campaign_performance')

    op.drop_index(
        'ix_product_price_history_changed_at', table_name='product_price_history'
    )
    op.drop_index(
        'ix_product_price_history_product_id', table_name='product_price_history'
    )
    op.drop_table('product_price_history')

    op.drop_index('ix_expenses_store_category', table_name='expenses')
    op.drop_index('ix_expenses_store_status', table_name='expenses')
    op.drop_index('ix_expenses_store_date', table_name='expenses')
    op.drop_index('ix_expenses_store_id', table_name='expenses')
    op.drop_table('expenses')
    postgresql.ENUM(name='expense_status').drop(op.get_bind(), checkfirst=True)

    op.drop_constraint(
        'ck_pos_order_items_cost_non_negative', 'pos_order_items', type_='check'
    )
    op.drop_column('pos_order_items', 'cost_price_snapshot')
    op.drop_constraint(
        'ck_order_items_cost_non_negative', 'order_items', type_='check'
    )
    op.drop_column('order_items', 'cost_price_snapshot')
    # audit_action enum values are left in place
    # (PostgreSQL cannot drop an enum value).
