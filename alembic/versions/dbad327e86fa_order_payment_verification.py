"""orders.payment_method/payment_verified_at, order_payment_verifications table

Revision ID: dbad327e86fa
Revises: f6a11e264164
Create Date: 2026-09-21 00:00:00.000000+00:00
"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = 'dbad327e86fa'
down_revision: str | None = 'f6a11e264164'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NEW_AUDIT_ACTIONS = (
    'ORDER_PAYMENT_PHOTO_SUBMITTED',
    'ORDER_PAYMENT_VERIFIED',
    'ORDER_PAYMENT_VERIFICATION_FAILED',
)


def upgrade() -> None:
    # --- orders.payment_method / payment_verified_at ----------------------
    # payment_method already exists as a Postgres enum type (created by the
    # POS orders migration a4c9e7f2b108) — reuse it, never re-create it.
    op.add_column(
        'orders',
        sa.Column(
            'payment_method',
            postgresql.ENUM(name='payment_method', create_type=False),
            server_default='CASH',
            nullable=False,
        ),
    )
    op.add_column(
        'orders',
        sa.Column('payment_verified_at', sa.DateTime(timezone=True), nullable=True),
    )

    # --- order_payment_verifications ---------------------------------------
    op.execute(
        "CREATE TYPE payment_verification_status AS ENUM "
        "('PENDING', 'PASSED', 'FAILED')"
    )
    op.create_table(
        'order_payment_verifications',
        sa.Column('order_id', sa.UUID(), nullable=False),
        sa.Column('photo_storage_url', sa.String(length=1024), nullable=False),
        sa.Column(
            'status',
            postgresql.ENUM(name='payment_verification_status', create_type=False),
            server_default='PENDING',
            nullable=False,
        ),
        sa.Column('extracted_payment_id', sa.String(length=200), nullable=True),
        sa.Column('extracted_amount', sa.Numeric(12, 2), nullable=True),
        sa.Column('extracted_date', sa.Date(), nullable=True),
        sa.Column('ai_edited_suspected', sa.Boolean(), nullable=True),
        sa.Column('reasoning', sa.Text(), nullable=True),
        sa.Column('ocr_text', sa.Text(), nullable=True),
        sa.Column(
            'created_at',
            sa.DateTime(timezone=True),
            server_default=sa.text('now()'),
            nullable=False,
        ),
        sa.Column('resolved_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(['order_id'], ['orders.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.CheckConstraint(
            'extracted_amount IS NULL OR extracted_amount >= 0',
            name='ck_order_payment_verifications_amount_non_negative',
        ),
    )
    op.create_index(
        'ix_order_payment_verifications_order_id',
        'order_payment_verifications',
        ['order_id'],
    )
    op.create_index(
        'ix_order_payment_verifications_status',
        'order_payment_verifications',
        ['status'],
    )

    # --- enum value additions (must be outside a txn block) ----------
    with op.get_context().autocommit_block():
        for value in _NEW_AUDIT_ACTIONS:
            op.execute(
                f"ALTER TYPE audit_action ADD VALUE IF NOT EXISTS '{value}'"
            )


def downgrade() -> None:
    op.drop_index(
        'ix_order_payment_verifications_status',
        table_name='order_payment_verifications',
    )
    op.drop_index(
        'ix_order_payment_verifications_order_id',
        table_name='order_payment_verifications',
    )
    op.drop_table('order_payment_verifications')
    op.execute('DROP TYPE payment_verification_status')

    op.drop_column('orders', 'payment_verified_at')
    op.drop_column('orders', 'payment_method')
    # audit_action enum values are left in place
    # (PostgreSQL cannot drop an enum value).
