"""add campaigns and campaign_products (V1.0.0.4)

Revision ID: f3a8d51c9b64
Revises: e2f7b48c9a13
Create Date: 2026-08-30 23:55:00.000000+00:00
"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = 'f3a8d51c9b64'
down_revision: str | None = 'e2f7b48c9a13'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NEW_AUDIT_ACTIONS = (
    'CAMPAIGN_CREATED',
    'CAMPAIGN_UPDATED',
    'CAMPAIGN_CANCELLED',
    'CAMPAIGN_CREATIVE_REGENERATED',
)

_CAMPAIGN_STATUS = postgresql.ENUM(
    'DRAFT', 'SCHEDULED', 'RUNNING', 'ENDED', 'CANCELLED',
    name='campaign_status',
)


def upgrade() -> None:
    bind = op.get_bind()
    _CAMPAIGN_STATUS.create(bind, checkfirst=True)

    op.create_table(
        'campaigns',
        sa.Column('store_id', sa.UUID(), nullable=False),
        sa.Column('name', sa.String(length=200), nullable=False),
        sa.Column(
            'status',
            postgresql.ENUM(name='campaign_status', create_type=False),
            nullable=False,
        ),
        sa.Column('daily_budget', sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column('currency', sa.String(length=3), nullable=False),
        sa.Column('target_audience', sa.Text(), nullable=False),
        sa.Column('duration_days', sa.Integer(), nullable=False),
        sa.Column('facebook_page', sa.String(length=500), nullable=True),
        sa.Column('instagram_page', sa.String(length=500), nullable=True),
        sa.Column('tiktok_page', sa.String(length=500), nullable=True),
        sa.Column('whatsapp_business_number', sa.String(length=32), nullable=True),
        sa.Column('meta_api_key', sa.String(length=512), nullable=True),
        sa.Column('starts_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('ends_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('ad_creative', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('creative_model', sa.String(length=120), nullable=True),
        sa.Column('creative_generated_at', sa.DateTime(timezone=True), nullable=True),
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
        sa.CheckConstraint('daily_budget > 0', name='ck_campaigns_daily_budget_positive'),
        sa.CheckConstraint('duration_days > 0', name='ck_campaigns_duration_positive'),
        sa.CheckConstraint('duration_days <= 3650', name='ck_campaigns_duration_within_10y'),
        sa.CheckConstraint(
            'ends_at IS NULL OR starts_at IS NULL OR ends_at > starts_at',
            name='ck_campaigns_window_valid',
        ),
        sa.CheckConstraint('length(name) > 0', name='ck_campaigns_name_present'),
        sa.CheckConstraint(
            'length(target_audience) > 0', name='ck_campaigns_audience_present'
        ),
        sa.ForeignKeyConstraint(['store_id'], ['stores.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_campaigns_store_id', 'campaigns', ['store_id'], unique=False)
    op.create_index('ix_campaigns_status', 'campaigns', ['status'], unique=False)
    op.create_index(
        'ix_campaigns_store_status', 'campaigns', ['store_id', 'status'], unique=False
    )
    op.create_index(
        'ix_campaigns_created_at', 'campaigns', ['created_at'], unique=False
    )

    op.create_table(
        'campaign_products',
        sa.Column('campaign_id', sa.UUID(), nullable=False),
        sa.Column('product_id', sa.UUID(), nullable=False),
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
        sa.ForeignKeyConstraint(['product_id'], ['products.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint(
            'campaign_id', 'product_id', name='uq_campaign_products_campaign_product'
        ),
    )
    op.create_index(
        'ix_campaign_products_campaign_id',
        'campaign_products',
        ['campaign_id'],
        unique=False,
    )
    op.create_index(
        'ix_campaign_products_product_id',
        'campaign_products',
        ['product_id'],
        unique=False,
    )

    with op.get_context().autocommit_block():
        for value in _NEW_AUDIT_ACTIONS:
            op.execute(f"ALTER TYPE audit_action ADD VALUE IF NOT EXISTS '{value}'")


def downgrade() -> None:
    op.drop_index('ix_campaign_products_product_id', table_name='campaign_products')
    op.drop_index('ix_campaign_products_campaign_id', table_name='campaign_products')
    op.drop_table('campaign_products')
    op.drop_index('ix_campaigns_created_at', table_name='campaigns')
    op.drop_index('ix_campaigns_store_status', table_name='campaigns')
    op.drop_index('ix_campaigns_status', table_name='campaigns')
    op.drop_index('ix_campaigns_store_id', table_name='campaigns')
    op.drop_table('campaigns')
    postgresql.ENUM(name='campaign_status').drop(op.get_bind(), checkfirst=True)
    # audit_action enum values are left in place: PostgreSQL cannot drop a
    # single enum value, and leaving them is harmless.
