"""add missing audit_action enum values

Revision ID: 0c6726dfa2ce
Revises: 99dedc537d78
Create Date: 2026-08-22 17:15:00.000000+00:00

The Python AuditAction enum (app/core/enums.py) gained six members after the
initial migration was generated, but no follow-up migration ever added them
to the Postgres `audit_action` type - any code path recording one of these
actions (e.g. ChatService.start_session -> CHAT_SESSION_STARTED) failed
outright with `invalid input value for enum audit_action`.
"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = '0c6726dfa2ce'
down_revision: str | None = '99dedc537d78'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NEW_VALUES = (
    'STORE_PROFILE_UPDATED',
    'ORDER_IDEMPOTENT_REPLAY',
    'DELIVERY_SETTINGS_UPDATED',
    'CHAT_SESSION_STARTED',
    'CHAT_SESSION_ENDED',
    'AI_MESSAGE_HANDLED',
)


def upgrade() -> None:
    # ALTER TYPE ... ADD VALUE cannot run inside the transaction Alembic
    # wraps migrations in by default (PostgreSQL restriction pre-12; even on
    # newer versions it cannot be combined with a use of the new value in
    # the same transaction), so autocommit each ALTER individually.
    with op.get_context().autocommit_block():
        for value in _NEW_VALUES:
            op.execute(f"ALTER TYPE audit_action ADD VALUE IF NOT EXISTS '{value}'")


def downgrade() -> None:
    # Postgres has no ALTER TYPE ... DROP VALUE; removing an enum value
    # requires rebuilding the type, which is not worth the risk for a
    # dev-only additive migration. Values simply become unused on downgrade.
    pass
