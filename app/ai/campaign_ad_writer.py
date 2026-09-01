"""CampaignAdWriter — the campaign workflow's generation step (V1.0.0.4).

Takes a campaign brief (store name, advertised products, budget, audience,
run length, channels), asks the configured LLM provider for ad creative as a
JSON object, and returns a validated `AdCreative`. If the provider is
unavailable or returns something unusable, a deterministic template is used
instead so the campaign is always created — the store is told (via
`creative_model`) which path produced the text.

This class does not touch the database or the provider selection. The service
constructs it with whatever provider `AIGateway` would use.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

from app.ai.prompts.campaign_ad import (
    CAMPAIGN_AD_SYSTEM_PROMPT,
    build_campaign_brief,
)
from app.ai.providers.base import LLMMessage, LLMProvider, LLMRole, ModelRole
from app.core.config import settings
from app.schemas.campaign import AdCreative

_FALLBACK_MODEL_TAG = "template-fallback"

_MAXLEN = {
    "headline": 60,
    "primary_text": 500,
    "description": 200,
    "call_to_action": 40,
    "targeting_summary": 300,
}


@dataclass(frozen=True, slots=True)
class CampaignBrief:
    store_name: str
    product_lines: list[str]
    daily_budget: str
    currency: str
    target_audience: str
    duration_days: int
    channels: list[str]


@dataclass(frozen=True, slots=True)
class GeneratedCreative:
    creative: AdCreative
    model: str


class CampaignAdWriter:
    def __init__(self, provider: LLMProvider) -> None:
        self._provider = provider

    async def write(self, brief: CampaignBrief) -> GeneratedCreative:
        messages = [
            LLMMessage(role=LLMRole.SYSTEM, content=CAMPAIGN_AD_SYSTEM_PROMPT),
            LLMMessage(
                role=LLMRole.USER,
                content=build_campaign_brief(
                    store_name=brief.store_name,
                    product_lines=brief.product_lines,
                    daily_budget=brief.daily_budget,
                    currency=brief.currency,
                    target_audience=brief.target_audience,
                    duration_days=brief.duration_days,
                    channels=brief.channels,
                ),
            ),
        ]

        try:
            response = await self._provider.generate(
                messages, model_role=ModelRole.REASONING
            )
        except Exception:  # provider down / misconfigured — never fail the create
            return GeneratedCreative(self._fallback(brief), _FALLBACK_MODEL_TAG)

        parsed = _parse_creative(response.content or "")
        if parsed is None:
            return GeneratedCreative(self._fallback(brief), _FALLBACK_MODEL_TAG)
        return GeneratedCreative(parsed, settings.llm_model_reasoning)

    # --- deterministic fallback -----------------------------------------------

    @staticmethod
    def _fallback(brief: CampaignBrief) -> AdCreative:
        headline_subject = (
            brief.product_lines[0].split(" - ")[0]
            if brief.product_lines
            else brief.store_name
        )
        product_names = ", ".join(
            line.split(" - ")[0] for line in brief.product_lines[:3]
        )
        cta = (
            "Order on WhatsApp"
            if "WhatsApp" in brief.channels
            else "Shop the collection"
        )
        return _clamp(
            AdCreative(
                headline=f"{headline_subject} at {brief.store_name}"[: _MAXLEN["headline"]],
                primary_text=(
                    f"Now featured at {brief.store_name}: {product_names or 'our latest picks'}. "
                    f"{brief.target_audience.strip().rstrip('.')}. "
                    f"Running for {brief.duration_days} day(s) — don't miss it."
                ),
                description=(
                    f"{product_names or 'Handpicked products'} from {brief.store_name}."
                ),
                call_to_action=cta,
                targeting_summary=(
                    f"Show to: {brief.target_audience.strip()} "
                    f"(daily budget {brief.daily_budget} {brief.currency})."
                ),
                hashtags=_default_hashtags(brief),
            )
        )


def _default_hashtags(brief: CampaignBrief) -> list[str]:
    tags = [re.sub(r"[^A-Za-z0-9]", "", brief.store_name) or "Shop"]
    for line in brief.product_lines[:3]:
        token = re.sub(r"[^A-Za-z0-9]", "", line.split(" - ")[0])
        if token:
            tags.append(token)
    tags.append("ShopLocal")
    # de-dupe, cap at 6
    seen: list[str] = []
    for t in tags:
        if t and t not in seen:
            seen.append(t)
    return seen[:6]


def _parse_creative(raw: str) -> AdCreative | None:
    blob = _extract_json_object(raw)
    if blob is None:
        return None
    try:
        data = json.loads(blob)
    except (ValueError, TypeError):
        return None
    if not isinstance(data, dict):
        return None

    hashtags = data.get("hashtags") or []
    if not isinstance(hashtags, list):
        hashtags = []
    hashtags = [str(h).lstrip("#").strip() for h in hashtags if str(h).strip()][:6]

    try:
        creative = AdCreative(
            headline=str(data["headline"]).strip(),
            primary_text=str(data["primary_text"]).strip(),
            description=str(data["description"]).strip(),
            call_to_action=str(data["call_to_action"]).strip(),
            targeting_summary=str(data["targeting_summary"]).strip(),
            hashtags=hashtags,
        )
    except (KeyError, TypeError):
        return None
    if not creative.headline or not creative.primary_text:
        return None
    return _clamp(creative)


def _extract_json_object(raw: str) -> str | None:
    """Pull the first balanced `{...}` out of a possibly-fenced response."""
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\n?", "", text)
        text = re.sub(r"\n?```$", "", text).strip()
    start = text.find("{")
    if start == -1:
        return None
    depth = 0
    for i in range(start, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return text[start : i + 1]
    return None


def _clamp(creative: AdCreative) -> AdCreative:
    return AdCreative(
        headline=creative.headline[: _MAXLEN["headline"]],
        primary_text=creative.primary_text[: _MAXLEN["primary_text"]],
        description=creative.description[: _MAXLEN["description"]],
        call_to_action=creative.call_to_action[: _MAXLEN["call_to_action"]],
        targeting_summary=creative.targeting_summary[: _MAXLEN["targeting_summary"]],
        hashtags=creative.hashtags[:6],
    )
