"""Manually-reported campaign performance (SQL reporting round).

`Campaign` (app/models/campaign.py) only ever stored the store's brief and
the AI-generated ad creative — `daily_budget` is a plan, not actual spend,
and there is no ad-platform integration pulling real numbers back in. Rather
than fabricate spend/leads/conversions in the Campaigns report, the owner can
manually log what a campaign actually did after running it elsewhere
(Facebook Ads Manager etc.). One row per manual report; a campaign may be
reported on more than once (e.g. weekly), so the report can show a trend
instead of a single static figure.
"""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, Date, ForeignKey, Index, Integer, Numeric
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.campaign import Campaign


class CampaignPerformance(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "campaign_performance"

    campaign_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("campaigns.id", ondelete="CASCADE"),
        nullable=False,
    )
    reported_on: Mapped[date] = mapped_column(Date, nullable=False)
    amount_spent: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    leads: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    conversions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    attributed_revenue: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    reported_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    campaign: Mapped[Campaign] = relationship("Campaign")

    __table_args__ = (
        CheckConstraint(
            "amount_spent >= 0", name="ck_campaign_performance_spend_non_negative"
        ),
        CheckConstraint("leads >= 0", name="ck_campaign_performance_leads_non_negative"),
        CheckConstraint(
            "conversions >= 0", name="ck_campaign_performance_conversions_non_negative"
        ),
        CheckConstraint(
            "attributed_revenue >= 0",
            name="ck_campaign_performance_revenue_non_negative",
        ),
        Index("ix_campaign_performance_campaign_id", "campaign_id"),
        Index("ix_campaign_performance_reported_on", "reported_on"),
    )
