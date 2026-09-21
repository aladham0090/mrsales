"""direct WhatsApp/Telegram webhook connectors: credentials, telegram platform, shadow-customer identity

Revision ID: f6a11e264164
Revises: 3a6e4ea961e0
Create Date: 2026-09-21 00:00:00.000000+00:00
"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = 'f6a11e264164'
down_revision: str | None = '3a6e4ea961e0'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NEW_AUDIT_ACTIONS = (
    'CONNECTOR_SHADOW_CUSTOMER_CREATED',
    'CONNECTOR_MESSAGE_HANDLED',
)


def upgrade() -> None:
    # --- customers.connector_identity --------------------------------------
    op.add_column(
        'customers', sa.Column('connector_identity', sa.String(length=120), nullable=True)
    )
    op.create_unique_constraint(
        'uq_customers_connector_identity', 'customers', ['connector_identity']
    )

    # --- store_connector_settings: telegram toggle + WhatsApp/Telegram creds
    op.add_column(
        'store_connector_settings',
        sa.Column(
            'telegram_enabled', sa.Boolean(), server_default='false', nullable=False
        ),
    )
    op.add_column(
        'store_connector_settings',
        sa.Column('whatsapp_access_token', sa.String(length=512), nullable=True),
    )
    op.add_column(
        'store_connector_settings',
        sa.Column('whatsapp_phone_number_id', sa.String(length=64), nullable=True),
    )
    op.add_column(
        'store_connector_settings',
        sa.Column('whatsapp_verify_token', sa.String(length=200), nullable=True),
    )
    op.add_column(
        'store_connector_settings',
        sa.Column('telegram_bot_token', sa.String(length=200), nullable=True),
    )
    op.create_unique_constraint(
        'uq_store_connector_settings_telegram_bot_token',
        'store_connector_settings',
        ['telegram_bot_token'],
    )

    # --- enum value additions (must be outside a txn block) ----------
    # Note: ConnectorPlatform (which now includes TELEGRAM) is a Pydantic-only
    # enum used in the webhook request schema — it has no backing Postgres
    # type, so only audit_action needs a DB-side ALTER TYPE here.
    with op.get_context().autocommit_block():
        for value in _NEW_AUDIT_ACTIONS:
            op.execute(
                f"ALTER TYPE audit_action ADD VALUE IF NOT EXISTS '{value}'"
            )


def downgrade() -> None:
    op.drop_constraint(
        'uq_store_connector_settings_telegram_bot_token',
        'store_connector_settings',
        type_='unique',
    )
    op.drop_column('store_connector_settings', 'telegram_bot_token')
    op.drop_column('store_connector_settings', 'whatsapp_verify_token')
    op.drop_column('store_connector_settings', 'whatsapp_phone_number_id')
    op.drop_column('store_connector_settings', 'whatsapp_access_token')
    op.drop_column('store_connector_settings', 'telegram_enabled')

    op.drop_constraint('uq_customers_connector_identity', 'customers', type_='unique')
    op.drop_column('customers', 'connector_identity')
    # connectorplatform / audit_action enum values are left in place
    # (PostgreSQL cannot drop an enum value).
