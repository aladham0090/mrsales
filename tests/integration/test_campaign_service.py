"""CampaignService against the real database.

Focus: the create workflow (brief -> validated products -> generated creative
-> persisted campaign), tenant scoping, the product-ownership guard, the
secret never being echoed, and the status lifecycle.
"""

from __future__ import annotations

import uuid
from decimal import Decimal

import pytest

from app.ai.campaign_ad_writer import CampaignAdWriter
from app.ai.providers.base import LLMResponse
from app.ai.providers.mock import MockLLMProvider
from app.core.enums import CampaignStatus
from app.core.exceptions import BusinessRuleException, ValidationException
from app.repositories.campaign_repository import CampaignRepository
from app.schemas.campaign import CampaignCreateRequest, CampaignUpdateRequest
from app.services.campaign_service import CampaignNotFoundException, CampaignService
from tests.conftest import make_store_auth

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]

_SCRIPTED_AD = LLMResponse(
    content=(
        '{"headline": "Scripted headline", "primary_text": "Scripted body.", '
        '"description": "Scripted desc.", "call_to_action": "Shop now", '
        '"targeting_summary": "Everyone.", "hashtags": ["a", "b"]}'
    )
)


def _service(db_session) -> CampaignService:
    """Service wired to a scripted mock so no real LLM call is made."""
    return CampaignService(
        db_session,
        ad_writer=CampaignAdWriter(MockLLMProvider(script=[_SCRIPTED_AD] * 5)),
    )


async def test_create_generates_creative_and_scopes_to_the_token_store(
    db_session, store_factory, product_factory
):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    p1 = await product_factory(store.id, name="Hoodie", price=Decimal("750.00"))
    p2 = await product_factory(store.id, name="Cap", price=Decimal("200.00"))

    campaign = await _service(db_session).create(
        auth,
        CampaignCreateRequest(
            product_ids=[p1.id, p2.id],
            daily_budget=Decimal("250.00"),
            target_audience="Men 20-35 in Cairo",
            duration_days=7,
            instagram_page="urbanthreads.eg",
            whatsapp_business_number="01018606778",
            meta_api_key="SECRET-123",
        ),
    )

    assert campaign.store_id == store.id
    assert campaign.status is CampaignStatus.DRAFT
    assert campaign.ad_creative["headline"] == "Scripted headline"
    assert campaign.creative_generated_at is not None
    assert {cp.product_id for cp in campaign.products} == {p1.id, p2.id}
    # secret is stored...
    assert campaign.meta_api_key == "SECRET-123"
    # ...but the response schema never carries it
    from app.schemas.campaign import CampaignResponse

    body = CampaignResponse.from_model(campaign).model_dump()
    assert "meta_api_key" not in body
    assert body["has_meta_key"] is True


async def test_create_rejects_a_product_from_another_store(
    db_session, store_factory, product_factory
):
    user_a, store_a, mem_a = await store_factory()
    _, store_b, _ = await store_factory()
    other_product = await product_factory(store_b.id, name="Not yours")

    with pytest.raises(ValidationException):
        await _service(db_session).create(
            make_store_auth(user_a, store_a, mem_a),
            CampaignCreateRequest(
                product_ids=[other_product.id],
                daily_budget=Decimal("100.00"),
                target_audience="anyone",
                duration_days=3,
            ),
        )

    # nothing was persisted
    assert await CampaignRepository(db_session).count_for_store(store_a.id) == 0


async def test_create_rejects_an_inactive_product(
    db_session, store_factory, product_factory
):
    user, store, membership = await store_factory()
    dead = await product_factory(store.id, name="Retired", is_active=False)

    with pytest.raises(ValidationException):
        await _service(db_session).create(
            make_store_auth(user, store, membership),
            CampaignCreateRequest(
                product_ids=[dead.id],
                daily_budget=Decimal("100.00"),
                target_audience="anyone",
                duration_days=3,
            ),
        )


async def test_campaign_of_another_store_is_not_found(
    db_session, store_factory, product_factory
):
    user_a, store_a, mem_a = await store_factory()
    user_b, store_b, mem_b = await store_factory()
    product = await product_factory(store_a.id)
    campaign = await _service(db_session).create(
        make_store_auth(user_a, store_a, mem_a),
        CampaignCreateRequest(
            product_ids=[product.id],
            daily_budget=Decimal("100.00"),
            target_audience="anyone",
            duration_days=3,
        ),
    )

    with pytest.raises(CampaignNotFoundException):
        await _service(db_session).get(
            make_store_auth(user_b, store_b, mem_b), campaign.id
        )


async def test_update_replaces_products_and_can_clear_the_secret(
    db_session, store_factory, product_factory
):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    p1 = await product_factory(store.id, name="A")
    p2 = await product_factory(store.id, name="B")
    p3 = await product_factory(store.id, name="C")
    svc = _service(db_session)
    campaign = await svc.create(
        auth,
        CampaignCreateRequest(
            product_ids=[p1.id],
            daily_budget=Decimal("100.00"),
            target_audience="anyone",
            duration_days=3,
            meta_api_key="SECRET",
        ),
    )

    updated = await svc.update(
        auth,
        campaign.id,
        CampaignUpdateRequest(
            product_ids=[p2.id, p3.id],
            daily_budget=Decimal("500.00"),
            meta_api_key="",  # explicit clear
        ),
    )

    assert {cp.product_id for cp in updated.products} == {p2.id, p3.id}
    assert updated.daily_budget == Decimal("500.00")
    assert updated.meta_api_key is None
    assert updated.has_meta_key is False


async def test_status_lifecycle_and_invalid_transition(
    db_session, store_factory, product_factory
):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    product = await product_factory(store.id)
    svc = _service(db_session)
    campaign = await svc.create(
        auth,
        CampaignCreateRequest(
            product_ids=[product.id],
            daily_budget=Decimal("100.00"),
            target_audience="anyone",
            duration_days=5,
        ),
    )

    running = await svc.set_status(auth, campaign.id, CampaignStatus.RUNNING)
    assert running.status is CampaignStatus.RUNNING
    assert running.starts_at is not None and running.ends_at is not None

    # cannot go RUNNING -> DRAFT
    with pytest.raises(BusinessRuleException):
        await svc.set_status(auth, campaign.id, CampaignStatus.DRAFT)

    ended = await svc.set_status(auth, campaign.id, CampaignStatus.ENDED)
    assert ended.status is CampaignStatus.ENDED

    # a RUNNING campaign can no longer be edited
    with pytest.raises(BusinessRuleException):
        await svc.update(
            auth,
            campaign.id,
            CampaignUpdateRequest(daily_budget=Decimal("999.00")),
        )


async def test_regenerate_creative_updates_only_the_ad(
    db_session, store_factory, product_factory
):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    product = await product_factory(store.id)
    svc = CampaignService(
        db_session,
        ad_writer=CampaignAdWriter(
            MockLLMProvider(
                script=[
                    _SCRIPTED_AD,
                    LLMResponse(
                        content=(
                            '{"headline": "Regenerated", "primary_text": "New body.", '
                            '"description": "d", "call_to_action": "c", '
                            '"targeting_summary": "t", "hashtags": []}'
                        )
                    ),
                ]
            )
        ),
    )
    campaign = await svc.create(
        auth,
        CampaignCreateRequest(
            product_ids=[product.id],
            daily_budget=Decimal("100.00"),
            target_audience="anyone",
            duration_days=3,
        ),
    )
    first_generated_at = campaign.creative_generated_at

    regenerated = await svc.regenerate_creative(auth, campaign.id)

    assert regenerated.ad_creative["headline"] == "Regenerated"
    assert regenerated.creative_generated_at >= first_generated_at
    assert regenerated.status is CampaignStatus.DRAFT
