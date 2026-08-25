"""add owner chat sessions and messages

Revision ID: e2f7b48c9a13
Revises: d9e6a3c17b58
Create Date: 2026-08-25 00:55:00.000000+00:00
"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = 'e2f7b48c9a13'
down_revision: str | None = 'd9e6a3c17b58'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NEW_AUDIT_ACTIONS = (
    'OWNER_CHAT_SESSION_STARTED',
    'OWNER_CHAT_SESSION_ENDED',
    'OWNER_AI_MESSAGE_HANDLED',
)

# chat_session_status / sender_type / message_type already exist from the
# initial migration; reference them without trying to recreate the types.
_CHAT_SESSION_STATUS = postgresql.ENUM(name='chat_session_status', create_type=False)
_SENDER_TYPE = postgresql.ENUM(name='sender_type', create_type=False)
_MESSAGE_TYPE = postgresql.ENUM(name='message_type', create_type=False)


def upgrade() -> None:
    op.create_table('owner_chat_sessions',
    sa.Column('store_id', sa.UUID(), nullable=False),
    sa.Column('store_user_id', sa.UUID(), nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('last_activity_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('status', _CHAT_SESSION_STATUS, nullable=False),
    sa.Column('ended_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('ai_message_count', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.ForeignKeyConstraint(['store_id'], ['stores.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['store_user_id'], ['store_users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_owner_chat_sessions_expires_at', 'owner_chat_sessions', ['expires_at'], unique=False)
    op.create_index('ix_owner_chat_sessions_store_id', 'owner_chat_sessions', ['store_id'], unique=False)
    op.create_index('ix_owner_chat_sessions_store_status', 'owner_chat_sessions', ['store_id', 'status'], unique=False)
    op.create_index('ix_owner_chat_sessions_store_user_id', 'owner_chat_sessions', ['store_user_id'], unique=False)

    op.create_table('owner_chat_messages',
    sa.Column('session_id', sa.UUID(), nullable=False),
    sa.Column('sender_type', _SENDER_TYPE, nullable=False),
    sa.Column('message_type', _MESSAGE_TYPE, nullable=False),
    sa.Column('content', sa.Text(), nullable=False),
    sa.Column('audio_reference', sa.String(length=1024), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.ForeignKeyConstraint(['session_id'], ['owner_chat_sessions.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_owner_chat_messages_session_created', 'owner_chat_messages', ['session_id', 'created_at'], unique=False)
    op.create_index('ix_owner_chat_messages_session_id', 'owner_chat_messages', ['session_id'], unique=False)

    with op.get_context().autocommit_block():
        for value in _NEW_AUDIT_ACTIONS:
            op.execute(f"ALTER TYPE audit_action ADD VALUE IF NOT EXISTS '{value}'")


def downgrade() -> None:
    op.drop_index('ix_owner_chat_messages_session_id', table_name='owner_chat_messages')
    op.drop_index('ix_owner_chat_messages_session_created', table_name='owner_chat_messages')
    op.drop_table('owner_chat_messages')
    op.drop_index('ix_owner_chat_sessions_store_user_id', table_name='owner_chat_sessions')
    op.drop_index('ix_owner_chat_sessions_store_status', table_name='owner_chat_sessions')
    op.drop_index('ix_owner_chat_sessions_store_id', table_name='owner_chat_sessions')
    op.drop_index('ix_owner_chat_sessions_expires_at', table_name='owner_chat_sessions')
    op.drop_table('owner_chat_sessions')
    # The shared enum types stay: chat_sessions/chat_messages still use them.
