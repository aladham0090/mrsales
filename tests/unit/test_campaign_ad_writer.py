"""CampaignAdWriter — parsing and fallback, no network.

The writer must always return a usable `AdCreative`: a clean JSON reply is
parsed, a fenced/chatty reply still yields the embedded object, and an
unusable reply (or a provider that raises) falls back to the deterministic
template rather than failing the campaign create.
"""

from __future__ import annotations

import pytest

from app.ai.campaign_ad_writer import CampaignAdWriter, CampaignBrief
from app.ai.providers.base import LLMResponse
from app.ai.providers.mock import MockLLMProvider

pytestmark = pytest.mark.asyncio


def _brief() -> CampaignBrief:
    return CampaignBrief(
        store_name="Urban Threads",
        product_lines=["Hoodie - 750 EGP", "Cap - 200 EGP"],
        daily_budget="250",
        currency="EGP",
        target_audience="Men 20-35 in Cairo into streetwear",
        duration_days=7,
        channels=["Instagram", "WhatsApp"],
    )


class _RaisingProvider(MockLLMProvider):
    async def generate(self, *a, **kw):  # type: ignore[override]
        raise RuntimeError("provider down")


async def test_parses_a_clean_json_reply():
    reply = (
        '{"headline": "Fresh streetwear drop", "primary_text": "New hoodies and '
        'caps at Urban Threads.", "description": "Hoodies and caps in stock.", '
        '"call_to_action": "Shop now", "targeting_summary": "Men 20-35 in Cairo.", '
        '"hashtags": ["#UrbanThreads", "streetwear", "cairo"]}'
    )
    writer = CampaignAdWriter(MockLLMProvider(script=[LLMResponse(content=reply)]))

    result = await writer.write(_brief())

    assert result.creative.headline == "Fresh streetwear drop"
    assert result.creative.call_to_action == "Shop now"
    # leading '#' is stripped
    assert result.creative.hashtags[0] == "UrbanThreads"
    assert result.model != "template-fallback"


async def test_extracts_json_from_a_fenced_chatty_reply():
    reply = (
        "Sure! Here's the ad:\n```json\n"
        '{"headline": "H", "primary_text": "P", "description": "D", '
        '"call_to_action": "C", "targeting_summary": "T", "hashtags": []}\n'
        "```\nHope that helps!"
    )
    writer = CampaignAdWriter(MockLLMProvider(script=[LLMResponse(content=reply)]))

    result = await writer.write(_brief())

    assert result.creative.headline == "H"
    assert result.creative.primary_text == "P"


async def test_falls_back_when_reply_is_not_json():
    writer = CampaignAdWriter(
        MockLLMProvider(script=[LLMResponse(content="I can't do that.")])
    )

    result = await writer.write(_brief())

    assert result.model == "template-fallback"
    assert "Urban Threads" in result.creative.headline
    assert result.creative.call_to_action == "Order on WhatsApp"  # WhatsApp channel
    assert result.creative.hashtags  # never empty


async def test_falls_back_when_provider_raises():
    writer = CampaignAdWriter(_RaisingProvider())

    result = await writer.write(_brief())

    assert result.model == "template-fallback"
    assert result.creative.headline


async def test_fields_are_clamped_to_max_length():
    reply = (
        '{"headline": "' + "x" * 200 + '", "primary_text": "' + "y" * 900 + '", '
        '"description": "d", "call_to_action": "c", "targeting_summary": "t", '
        '"hashtags": []}'
    )
    writer = CampaignAdWriter(MockLLMProvider(script=[LLMResponse(content=reply)]))

    result = await writer.write(_brief())

    assert len(result.creative.headline) <= 60
    assert len(result.creative.primary_text) <= 500
