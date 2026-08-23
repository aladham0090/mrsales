"""seed subscription plans

Revision ID: a1f3c9d24e77
Revises: 0c6726dfa2ce
Create Date: 2026-08-23 15:00:00.000000+00:00

Populates the platform's subscription plan catalogue (Section 17) with the
four tiers the founder confirmed: Basic/Pro/Max as real subscribable plans,
and Enterprise as a zero-priced "contact sales" tier (the mobile Subscription
screen keys off the `enterprise` code to show a Contact Sales action instead
of a Subscribe button, since the schema has no separate "call for pricing"
concept).
"""
from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime, timezone

import sqlalchemy as sa
from alembic import op

revision: str = 'a1f3c9d24e77'
down_revision: str | None = '0c6726dfa2ce'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_PLANS = (
    {
        "code": "basic",
        "name": "Basic",
        "description": "For a single store getting started with AI-driven sales.",
        "price": "1000.00",
    },
    {
        "code": "pro",
        "name": "Pro",
        "description": "For a growing store that needs deeper reporting and discounts.",
        "price": "4000.00",
    },
    {
        "code": "max",
        "name": "Max",
        "description": "For a high-volume store that needs the full feature set.",
        "price": "7000.00",
    },
    {
        "code": "enterprise",
        "name": "Enterprise",
        "description": "Contact sales for pricing.",
        "price": "0.00",
    },
)

_plans_table = sa.table(
    "subscription_plans",
    sa.column("id", sa.dialects.postgresql.UUID(as_uuid=True)),
    sa.column("code", sa.String),
    sa.column("name", sa.String),
    sa.column("description", sa.Text),
    sa.column("price", sa.Numeric),
    sa.column("currency", sa.String),
    sa.column("billing_period_days", sa.Integer),
    sa.column("is_active", sa.Boolean),
    sa.column("created_at", sa.DateTime(timezone=True)),
    sa.column("updated_at", sa.DateTime(timezone=True)),
)


def upgrade() -> None:
    now = datetime.now(timezone.utc)
    op.bulk_insert(
        _plans_table,
        [
            {
                "id": uuid.uuid4(),
                "code": plan["code"],
                "name": plan["name"],
                "description": plan["description"],
                "price": plan["price"],
                "currency": "EGP",
                "billing_period_days": 30,
                "is_active": True,
                "created_at": now,
                "updated_at": now,
            }
            for plan in _PLANS
        ],
    )


def downgrade() -> None:
    codes = tuple(plan["code"] for plan in _PLANS)
    op.execute(
        sa.text("DELETE FROM subscription_plans WHERE code IN :codes").bindparams(
            sa.bindparam("codes", expanding=True)
        ),
        {"codes": codes},
    )
