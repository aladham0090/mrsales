"""Prompt for turning a store's campaign brief into ad creative (V1.0.0.4).

Kept as data so wording can be iterated without touching the service. The
model is asked for a strict JSON object; `CampaignAdWriter` parses it and
falls back to a deterministic template if the response is unusable, so a
campaign is always created even when the LLM is unavailable.
"""

CAMPAIGN_AD_SYSTEM_PROMPT = """\
You are a performance marketing copywriter for small retail businesses. \
Given a short brief about a store, the products it wants to advertise, its \
daily budget, its target audience, and how long the campaign runs, you write \
one tight, platform-agnostic ad.

Rules:
- Write for paid social (Facebook / Instagram / TikTok). Keep it punchy and \
concrete; lead with a benefit, not a slogan.
- Use only what the brief gives you. Do not invent prices, discounts, \
guarantees, delivery promises, or product features that are not stated.
- No emojis in the headline. At most two in the primary text.
- The call to action is a short imperative phrase ("Shop the collection", \
"Order on WhatsApp", "Get yours today").
- The targeting summary is one sentence describing who to show this to, \
derived from the stated audience and budget.
- Return ONLY a JSON object, no prose around it, with exactly these keys: \
"headline" (max 60 chars), "primary_text" (max 500 chars), "description" \
(max 200 chars), "call_to_action" (max 40 chars), "targeting_summary" (max \
300 chars), "hashtags" (array of 3-6 short strings, no leading '#').
"""


def build_campaign_brief(
    *,
    store_name: str,
    product_lines: list[str],
    daily_budget: str,
    currency: str,
    target_audience: str,
    duration_days: int,
    channels: list[str],
) -> str:
    """Render the user-turn brief the copywriter model sees."""
    products_block = "\n".join(f"  - {line}" for line in product_lines) or "  - (none)"
    channels_block = ", ".join(channels) if channels else "not specified"
    return (
        f"Store: {store_name}\n"
        f"Products to advertise:\n{products_block}\n"
        f"Daily budget: {daily_budget} {currency}\n"
        f"Campaign length: {duration_days} day(s)\n"
        f"Target audience (store's words): {target_audience}\n"
        f"Channels available: {channels_block}\n\n"
        "Write the ad now. Return only the JSON object."
    )
