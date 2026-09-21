"""add items, batches, combos, discounts.combo_id, cashier role (Items/Batches/Combos round)

Revision ID: 3a6e4ea961e0
Revises: a1c4e8b2f907
Create Date: 2026-09-20 00:00:00.000000+00:00
"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = '3a6e4ea961e0'
down_revision: str | None = 'a1c4e8b2f907'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NEW_AUDIT_ACTIONS = (
    'ITEM_CREATED',
    'ITEM_UPDATED',
    'ITEM_DEACTIVATED',
    'BATCH_CREATED',
    'BATCH_UPDATED',
    'BATCH_DEACTIVATED',
    'BATCH_PRODUCED',
    'COMBO_CREATED',
    'COMBO_UPDATED',
    'COMBO_DEACTIVATED',
)


def upgrade() -> None:
    # --- items -----------------------------------------------------------
    op.create_table(
        'items',
        sa.Column('store_id', sa.UUID(), nullable=False),
        sa.Column('name', sa.String(length=200), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('sku', sa.String(length=64), nullable=True),
        sa.Column('unit_quantity', sa.Numeric(12, 3), nullable=False),
        sa.Column('unit_name', sa.String(length=32), nullable=False),
        sa.Column('cost_price', sa.Numeric(12, 2), nullable=True),
        sa.Column('currency', sa.String(length=3), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            'stock_quantity', sa.Numeric(12, 3), server_default='0', nullable=False
        ),
        sa.Column('low_stock_threshold', sa.Numeric(12, 3), nullable=True),
        sa.Column(
            'track_inventory', sa.Boolean(), server_default='true', nullable=False
        ),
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
        sa.UniqueConstraint('store_id', 'sku', name='uq_items_store_sku'),
        sa.CheckConstraint('unit_quantity > 0', name='ck_items_unit_quantity_positive'),
        sa.CheckConstraint('length(currency) = 3', name='ck_items_currency_iso'),
        sa.CheckConstraint(
            'cost_price IS NULL OR cost_price >= 0',
            name='ck_items_cost_price_non_negative',
        ),
        sa.CheckConstraint('stock_quantity >= 0', name='ck_items_stock_non_negative'),
        sa.CheckConstraint(
            'low_stock_threshold IS NULL OR low_stock_threshold >= 0',
            name='ck_items_low_stock_non_negative',
        ),
    )
    op.create_index('ix_items_store_id', 'items', ['store_id'])
    op.create_index('ix_items_sku', 'items', ['sku'])
    op.create_index('ix_items_store_active', 'items', ['store_id', 'is_active'])

    # --- item_stock_movements --------------------------------------------
    op.create_table(
        'item_stock_movements',
        sa.Column('store_id', sa.UUID(), nullable=False),
        sa.Column('item_id', sa.UUID(), nullable=False),
        sa.Column('quantity_delta', sa.Numeric(12, 3), nullable=False),
        sa.Column(
            'reason',
            postgresql.ENUM(name='stock_movement_reason', create_type=False),
            nullable=False,
        ),
        sa.Column('reference_type', sa.String(length=32), nullable=True),
        sa.Column('reference_id', sa.UUID(), nullable=True),
        sa.Column('resulting_quantity', sa.Numeric(12, 3), nullable=False),
        sa.Column('created_by_user_id', sa.UUID(), nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column(
            'created_at',
            sa.DateTime(timezone=True),
            server_default=sa.text('now()'),
            nullable=False,
        ),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(['store_id'], ['stores.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['item_id'], ['items.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(
            ['created_by_user_id'], ['users.id'], ondelete='SET NULL'
        ),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(
        'ix_item_stock_movements_store_item_created',
        'item_stock_movements',
        ['store_id', 'item_id', 'created_at'],
    )
    op.create_index(
        'ix_item_stock_movements_store_created',
        'item_stock_movements',
        ['store_id', 'created_at'],
    )
    op.create_index(
        'ix_item_stock_movements_reference',
        'item_stock_movements',
        ['reference_type', 'reference_id'],
    )

    # --- batches -----------------------------------------------------------
    op.create_table(
        'batches',
        sa.Column('store_id', sa.UUID(), nullable=False),
        sa.Column('name', sa.String(length=200), nullable=False),
        sa.Column('output_product_id', sa.UUID(), nullable=False),
        sa.Column('output_quantity', sa.Numeric(12, 3), nullable=False),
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
        sa.ForeignKeyConstraint(
            ['output_product_id'], ['products.id'], ondelete='RESTRICT'
        ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('store_id', 'name', name='uq_batches_store_name'),
        sa.CheckConstraint(
            'output_quantity > 0', name='ck_batches_output_quantity_positive'
        ),
    )
    op.create_index('ix_batches_store_id', 'batches', ['store_id'])
    op.create_index(
        'ix_batches_output_product_id', 'batches', ['output_product_id']
    )
    op.create_index('ix_batches_store_active', 'batches', ['store_id', 'is_active'])

    # --- batch_items ---------------------------------------------------
    op.create_table(
        'batch_items',
        sa.Column('batch_id', sa.UUID(), nullable=False),
        sa.Column('item_id', sa.UUID(), nullable=False),
        sa.Column('quantity_required', sa.Numeric(12, 3), nullable=False),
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
        sa.ForeignKeyConstraint(['batch_id'], ['batches.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['item_id'], ['items.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('batch_id', 'item_id', name='uq_batch_items_batch_item'),
        sa.CheckConstraint(
            'quantity_required > 0', name='ck_batch_items_quantity_positive'
        ),
    )
    op.create_index('ix_batch_items_batch_id', 'batch_items', ['batch_id'])
    op.create_index('ix_batch_items_item_id', 'batch_items', ['item_id'])

    # --- batch_productions -----------------------------------------------
    op.create_table(
        'batch_productions',
        sa.Column('store_id', sa.UUID(), nullable=False),
        sa.Column('batch_id', sa.UUID(), nullable=False),
        sa.Column('runs', sa.Integer(), nullable=False),
        sa.Column('output_quantity_produced', sa.Numeric(12, 3), nullable=False),
        sa.Column('created_by_user_id', sa.UUID(), nullable=True),
        sa.Column(
            'created_at',
            sa.DateTime(timezone=True),
            server_default=sa.text('now()'),
            nullable=False,
        ),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(['store_id'], ['stores.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['batch_id'], ['batches.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(
            ['created_by_user_id'], ['users.id'], ondelete='SET NULL'
        ),
        sa.PrimaryKeyConstraint('id'),
        sa.CheckConstraint('runs > 0', name='ck_batch_productions_runs_positive'),
        sa.CheckConstraint(
            'output_quantity_produced > 0',
            name='ck_batch_productions_output_positive',
        ),
    )
    op.create_index(
        'ix_batch_productions_store_id', 'batch_productions', ['store_id']
    )
    op.create_index(
        'ix_batch_productions_batch_id', 'batch_productions', ['batch_id']
    )
    op.create_index(
        'ix_batch_productions_store_created',
        'batch_productions',
        ['store_id', 'created_at'],
    )

    # --- combos ------------------------------------------------------------
    op.create_table(
        'combos',
        sa.Column('store_id', sa.UUID(), nullable=False),
        sa.Column('name', sa.String(length=200), nullable=False),
        sa.Column('price', sa.Numeric(12, 2), nullable=False),
        sa.Column('currency', sa.String(length=3), nullable=False),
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
        sa.UniqueConstraint('store_id', 'name', name='uq_combos_store_name'),
        sa.CheckConstraint('price >= 0', name='ck_combos_price_non_negative'),
        sa.CheckConstraint('length(currency) = 3', name='ck_combos_currency_iso'),
    )
    op.create_index('ix_combos_store_id', 'combos', ['store_id'])
    op.create_index('ix_combos_store_active', 'combos', ['store_id', 'is_active'])

    # --- combo_items ---------------------------------------------------
    op.create_table(
        'combo_items',
        sa.Column('combo_id', sa.UUID(), nullable=False),
        sa.Column('product_id', sa.UUID(), nullable=False),
        sa.Column('quantity', sa.Numeric(12, 3), nullable=False),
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
        sa.ForeignKeyConstraint(['combo_id'], ['combos.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(
            ['product_id'], ['products.id'], ondelete='RESTRICT'
        ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint(
            'combo_id', 'product_id', name='uq_combo_items_combo_product'
        ),
        sa.CheckConstraint('quantity > 0', name='ck_combo_items_quantity_positive'),
    )
    op.create_index('ix_combo_items_combo_id', 'combo_items', ['combo_id'])
    op.create_index('ix_combo_items_product_id', 'combo_items', ['product_id'])

    # --- discounts.combo_id -------------------------------------------
    op.add_column('discounts', sa.Column('combo_id', sa.UUID(), nullable=True))
    op.create_foreign_key(
        'fk_discounts_combo_id',
        'discounts',
        'combos',
        ['combo_id'],
        ['id'],
        ondelete='CASCADE',
    )
    op.create_index('ix_discounts_combo_id', 'discounts', ['combo_id'])
    op.create_check_constraint(
        'ck_discounts_single_target',
        'discounts',
        'product_id IS NULL OR combo_id IS NULL',
    )

    # --- enum value additions (must be outside a txn block) ----------
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE user_role ADD VALUE IF NOT EXISTS 'STORE_CASHIER'")
        for value in _NEW_AUDIT_ACTIONS:
            op.execute(
                f"ALTER TYPE audit_action ADD VALUE IF NOT EXISTS '{value}'"
            )


def downgrade() -> None:
    op.drop_constraint('ck_discounts_single_target', 'discounts', type_='check')
    op.drop_index('ix_discounts_combo_id', table_name='discounts')
    op.drop_constraint('fk_discounts_combo_id', 'discounts', type_='foreignkey')
    op.drop_column('discounts', 'combo_id')

    op.drop_index('ix_combo_items_product_id', table_name='combo_items')
    op.drop_index('ix_combo_items_combo_id', table_name='combo_items')
    op.drop_table('combo_items')

    op.drop_index('ix_combos_store_active', table_name='combos')
    op.drop_index('ix_combos_store_id', table_name='combos')
    op.drop_table('combos')

    op.drop_index('ix_batch_productions_store_created', table_name='batch_productions')
    op.drop_index('ix_batch_productions_batch_id', table_name='batch_productions')
    op.drop_index('ix_batch_productions_store_id', table_name='batch_productions')
    op.drop_table('batch_productions')

    op.drop_index('ix_batch_items_item_id', table_name='batch_items')
    op.drop_index('ix_batch_items_batch_id', table_name='batch_items')
    op.drop_table('batch_items')

    op.drop_index('ix_batches_store_active', table_name='batches')
    op.drop_index('ix_batches_output_product_id', table_name='batches')
    op.drop_index('ix_batches_store_id', table_name='batches')
    op.drop_table('batches')

    op.drop_index(
        'ix_item_stock_movements_reference', table_name='item_stock_movements'
    )
    op.drop_index(
        'ix_item_stock_movements_store_created', table_name='item_stock_movements'
    )
    op.drop_index(
        'ix_item_stock_movements_store_item_created',
        table_name='item_stock_movements',
    )
    op.drop_table('item_stock_movements')

    op.drop_index('ix_items_store_active', table_name='items')
    op.drop_index('ix_items_sku', table_name='items')
    op.drop_index('ix_items_store_id', table_name='items')
    op.drop_table('items')
    # user_role / audit_action enum values are left in place
    # (PostgreSQL cannot drop an enum value).
