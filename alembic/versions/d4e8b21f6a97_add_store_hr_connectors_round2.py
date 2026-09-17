"""add store portfolio/category/cancellation window, HR salary fields, connector settings, and new audit actions (V1.0.0.7 round 2)

Revision ID: d4e8b21f6a97
Revises: c1f4a90e2d73
Create Date: 2026-09-16 12:00:00.000000+00:00
"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = 'd4e8b21f6a97'
down_revision: str | None = 'c1f4a90e2d73'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NEW_AUDIT_ACTIONS = (
    'CONNECTOR_SETTINGS_UPDATED',
    'EMPLOYEE_SALARY_SET',
    'EMPLOYEE_OVERTIME_RECORDED',
)


def upgrade() -> None:
    # --- stores: portfolio, category, cancellation window --------------
    op.add_column(
        'stores', sa.Column('business_category', sa.String(length=100), nullable=True)
    )
    op.add_column(
        'stores', sa.Column('portfolio_notes', sa.Text(), nullable=True)
    )
    op.add_column(
        'stores',
        sa.Column('cancellation_window_days', sa.Integer(), nullable=True),
    )
    op.create_index(
        'ix_stores_business_category', 'stores', ['business_category']
    )
    op.create_check_constraint(
        'ck_stores_cancellation_window_positive',
        'stores',
        'cancellation_window_days IS NULL OR cancellation_window_days > 0',
    )

    # --- store_users: HR salary fields -----------------------------------
    salary_basis_enum = sa.Enum(
        'MONTHLY', 'DAILY', 'HOURLY', name='salary_basis'
    )
    salary_basis_enum.create(op.get_bind(), checkfirst=True)

    op.add_column(
        'store_users',
        sa.Column('salary_basis', salary_basis_enum, nullable=True),
    )
    op.add_column(
        'store_users',
        sa.Column('monthly_salary', sa.Numeric(12, 2), nullable=True),
    )
    op.add_column(
        'store_users',
        sa.Column('daily_salary', sa.Numeric(12, 2), nullable=True),
    )
    op.add_column(
        'store_users',
        sa.Column('hourly_salary', sa.Numeric(12, 2), nullable=True),
    )
    op.add_column(
        'store_users',
        sa.Column(
            'manual_overtime_hours',
            sa.Numeric(6, 2),
            server_default='0',
            nullable=False,
        ),
    )
    op.create_check_constraint(
        'ck_store_users_monthly_salary_non_negative',
        'store_users',
        'monthly_salary IS NULL OR monthly_salary >= 0',
    )
    op.create_check_constraint(
        'ck_store_users_daily_salary_non_negative',
        'store_users',
        'daily_salary IS NULL OR daily_salary >= 0',
    )
    op.create_check_constraint(
        'ck_store_users_hourly_salary_non_negative',
        'store_users',
        'hourly_salary IS NULL OR hourly_salary >= 0',
    )
    op.create_check_constraint(
        'ck_store_users_manual_overtime_non_negative',
        'store_users',
        'manual_overtime_hours >= 0',
    )

    # --- store_connector_settings -----------------------------------------
    op.create_table(
        'store_connector_settings',
        sa.Column('store_id', sa.UUID(), nullable=False),
        sa.Column(
            'whatsapp_enabled', sa.Boolean(), server_default='false', nullable=False
        ),
        sa.Column(
            'facebook_enabled', sa.Boolean(), server_default='false', nullable=False
        ),
        sa.Column(
            'instagram_enabled', sa.Boolean(), server_default='false', nullable=False
        ),
        sa.Column('x_enabled', sa.Boolean(), server_default='false', nullable=False),
        sa.Column(
            'tiktok_enabled', sa.Boolean(), server_default='false', nullable=False
        ),
        sa.Column(
            'youtube_enabled', sa.Boolean(), server_default='false', nullable=False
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
        sa.UniqueConstraint('store_id', name='uq_store_connector_settings_store_id'),
    )
    op.create_index(
        'ix_store_connector_settings_store_id',
        'store_connector_settings',
        ['store_id'],
    )

    # --- enum value additions (must be outside a txn block) ----------
    with op.get_context().autocommit_block():
        for value in _NEW_AUDIT_ACTIONS:
            op.execute(
                f"ALTER TYPE audit_action ADD VALUE IF NOT EXISTS '{value}'"
            )


def downgrade() -> None:
    op.drop_index(
        'ix_store_connector_settings_store_id',
        table_name='store_connector_settings',
    )
    op.drop_table('store_connector_settings')

    op.drop_constraint(
        'ck_store_users_manual_overtime_non_negative', 'store_users', type_='check'
    )
    op.drop_constraint(
        'ck_store_users_hourly_salary_non_negative', 'store_users', type_='check'
    )
    op.drop_constraint(
        'ck_store_users_daily_salary_non_negative', 'store_users', type_='check'
    )
    op.drop_constraint(
        'ck_store_users_monthly_salary_non_negative', 'store_users', type_='check'
    )
    op.drop_column('store_users', 'manual_overtime_hours')
    op.drop_column('store_users', 'hourly_salary')
    op.drop_column('store_users', 'daily_salary')
    op.drop_column('store_users', 'monthly_salary')
    op.drop_column('store_users', 'salary_basis')
    sa.Enum(name='salary_basis').drop(op.get_bind(), checkfirst=True)

    op.drop_constraint(
        'ck_stores_cancellation_window_positive', 'stores', type_='check'
    )
    op.drop_index('ix_stores_business_category', table_name='stores')
    op.drop_column('stores', 'cancellation_window_days')
    op.drop_column('stores', 'portfolio_notes')
    op.drop_column('stores', 'business_category')
    # audit_action enum values are left in place
    # (PostgreSQL cannot drop an enum value).
