"""PaymentVerificationService (payment-photo-verification round).

The workflow: a customer with a WALLET_INSTAPAY/WALLET_VODAFONE order
uploads a photo of their transfer confirmation. This service saves it,
optionally runs Google Vision OCR as an accuracy aid (off by default — see
`vision_ocr_client`), hands the image directly to a vision-capable LLM call
alongside the order's real amount/date, and parses the model's verdict.

A PASSED verdict stamps `Order.payment_verified_at` — the one field the rest
of the app checks to treat this order as confirmed. A FAILED verdict (or any
unparseable/errored LLM response) leaves the order unconfirmed and returns
the model's reasoning so the customer can retry with a better photo. This is
the opposite failure polarity from `CampaignAdWriter`: a campaign that can't
be scored still gets a deterministic fallback ad; a payment that can't be
verified is never auto-passed.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.json_extraction import extract_json_object
from app.ai.prompts.payment_verification import (
    PAYMENT_VERIFICATION_SYSTEM_PROMPT,
    build_verification_prompt,
)
from app.ai.providers.base import ImagePart, LLMMessage, LLMProvider, LLMRole, ModelRole
from app.ai.providers.mock import MockLLMProvider
from app.ai.providers.openai_compatible import OpenAICompatibleProvider
from app.core import payment_photo_storage
from app.core.config import settings
from app.core.enums import AuditAction, PaymentMethod, PaymentVerificationStatus
from app.core.exceptions import ValidationException
from app.core.security import AuthContext
from app.models.order import Order
from app.models.order_payment_verification import OrderPaymentVerification
from app.repositories.audit_repository import AuditRepository
from app.repositories.order_payment_verification_repository import (
    OrderPaymentVerificationRepository,
)
from app.services import vision_ocr_client
from app.services.order_service import OrderService

_WALLET_METHODS = frozenset(
    {PaymentMethod.WALLET_INSTAPAY, PaymentMethod.WALLET_VODAFONE}
)
_MEDIA_TYPE_BY_CONTENT_TYPE = {
    "image/jpeg": "image/jpeg",
    "image/png": "image/png",
    "image/webp": "image/webp",
}
_AMOUNT_TOLERANCE = Decimal("0.05")


@dataclass(frozen=True, slots=True)
class VerificationOutcome:
    verification: OrderPaymentVerification
    order: Order


def _default_provider() -> LLMProvider:
    if settings.llm_provider == "mock":
        return MockLLMProvider()
    return OpenAICompatibleProvider()


class PaymentVerificationService:
    def __init__(
        self, session: AsyncSession, *, provider: LLMProvider | None = None
    ) -> None:
        self._session = session
        self._orders = OrderService(session)
        self._verifications = OrderPaymentVerificationRepository(session)
        self._audit = AuditRepository(session)
        self._provider = provider or _default_provider()

    async def submit_photo(
        self,
        auth: AuthContext,
        order_id: uuid.UUID,
        *,
        content_type: str | None,
        data: bytes,
        ip_address: str | None = None,
    ) -> VerificationOutcome:
        order = await self._orders.get_for_customer(auth, order_id)
        if order.payment_method not in _WALLET_METHODS:
            raise ValidationException(
                "This order does not require payment photo verification",
                error_code="PAYMENT_VERIFICATION_NOT_APPLICABLE",
            )
        if order.payment_verified_at is not None:
            raise ValidationException(
                "This order's payment is already verified",
                error_code="PAYMENT_ALREADY_VERIFIED",
            )

        storage_url, filename = payment_photo_storage.save_upload(
            order_id=order.id, content_type=content_type, data=data
        )

        verification = OrderPaymentVerification(
            order_id=order.id,
            photo_storage_url=storage_url,
            status=PaymentVerificationStatus.PENDING,
        )
        self._verifications.add(verification)
        await self._session.flush()

        await self._audit.record(
            action=AuditAction.ORDER_PAYMENT_PHOTO_SUBMITTED,
            actor_user_id=auth.user_id,
            store_id=order.store_id,
            entity_type="order_payment_verification",
            entity_id=verification.id,
            metadata={"order_id": str(order.id)},
            ip_address=ip_address,
        )
        await self._session.commit()

        return await self._run_verification(
            verification, order, data=data, content_type=content_type
        )

    # --- the verification call itself ---------------------------------------

    async def _run_verification(
        self,
        verification: OrderPaymentVerification,
        order: Order,
        *,
        data: bytes,
        content_type: str | None,
    ) -> VerificationOutcome:
        ocr_text = await vision_ocr_client.extract_text(data)

        media_type = _MEDIA_TYPE_BY_CONTENT_TYPE.get(content_type or "", "image/jpeg")
        messages = [
            LLMMessage(role=LLMRole.SYSTEM, content=PAYMENT_VERIFICATION_SYSTEM_PROMPT),
            LLMMessage(
                role=LLMRole.USER,
                content=build_verification_prompt(
                    order_total=str(order.total),
                    currency=order.currency,
                    order_placed_date=order.created_at.date().isoformat(),
                    ocr_text=ocr_text,
                ),
                images=(ImagePart(data=data, media_type=media_type),),
            ),
        ]

        try:
            response = await self._provider.generate(
                messages, model_role=ModelRole.REASONING
            )
            parsed = _parse_verdict(response.content or "")
        except Exception:  # noqa: BLE001 - a broken verification must fail closed
            parsed = None

        if parsed is None:
            return await self._resolve(
                verification,
                order,
                status=PaymentVerificationStatus.FAILED,
                ocr_text=ocr_text,
                extracted_payment_id=None,
                extracted_amount=None,
                extracted_date=None,
                ai_edited_suspected=None,
                reasoning=(
                    "We couldn't read this photo clearly. Please try again "
                    "with a clearer screenshot of your payment confirmation."
                ),
            )

        verdict_passed = (
            parsed.verdict == "passed"
            and not parsed.ai_edited_suspected
            and parsed.extracted_amount is not None
            and abs(parsed.extracted_amount - order.total) <= _AMOUNT_TOLERANCE
            and parsed.extracted_date is not None
            and parsed.extracted_date >= order.created_at.date()
        )

        return await self._resolve(
            verification,
            order,
            status=(
                PaymentVerificationStatus.PASSED
                if verdict_passed
                else PaymentVerificationStatus.FAILED
            ),
            ocr_text=ocr_text,
            extracted_payment_id=parsed.extracted_payment_id,
            extracted_amount=parsed.extracted_amount,
            extracted_date=parsed.extracted_date,
            ai_edited_suspected=parsed.ai_edited_suspected,
            reasoning=parsed.reasoning,
        )

    async def _resolve(
        self,
        verification: OrderPaymentVerification,
        order: Order,
        *,
        status: PaymentVerificationStatus,
        ocr_text: str | None,
        extracted_payment_id: str | None,
        extracted_amount: Decimal | None,
        extracted_date: date | None,
        ai_edited_suspected: bool | None,
        reasoning: str | None,
    ) -> VerificationOutcome:
        now = datetime.now(timezone.utc)
        await self._verifications.resolve_fields(
            verification,
            {
                "status": status,
                "ocr_text": ocr_text,
                "extracted_payment_id": extracted_payment_id,
                "extracted_amount": extracted_amount,
                "extracted_date": extracted_date,
                "ai_edited_suspected": ai_edited_suspected,
                "reasoning": reasoning,
                "resolved_at": now,
            },
        )

        if status is PaymentVerificationStatus.PASSED:
            order.payment_verified_at = now
            self._session.add(order)
            await self._audit.record(
                action=AuditAction.ORDER_PAYMENT_VERIFIED,
                store_id=order.store_id,
                entity_type="order",
                entity_id=order.id,
                metadata={"verification_id": str(verification.id)},
            )
        else:
            await self._audit.record(
                action=AuditAction.ORDER_PAYMENT_VERIFICATION_FAILED,
                store_id=order.store_id,
                entity_type="order",
                entity_id=order.id,
                metadata={
                    "verification_id": str(verification.id),
                    "reason": (reasoning or "")[:500],
                },
            )
        await self._session.commit()
        await self._session.refresh(order)
        return VerificationOutcome(verification=verification, order=order)

    # --- reads ----------------------------------------------------------------

    async def get_latest(
        self, auth: AuthContext, order_id: uuid.UUID
    ) -> OrderPaymentVerification | None:
        await self._orders.get_for_customer(auth, order_id)  # 404s if not theirs
        return await self._verifications.latest_for_order(order_id)


@dataclass(frozen=True, slots=True)
class _ParsedVerdict:
    verdict: str
    extracted_payment_id: str | None
    extracted_amount: Decimal | None
    extracted_date: date | None
    ai_edited_suspected: bool
    reasoning: str


def _parse_verdict(raw: str) -> _ParsedVerdict | None:
    blob = extract_json_object(raw)
    if blob is None:
        return None
    try:
        data = json.loads(blob)
    except (ValueError, TypeError):
        return None
    if not isinstance(data, dict):
        return None

    verdict = str(data.get("verdict", "")).strip().lower()
    if verdict not in {"passed", "failed"}:
        return None

    amount = None
    raw_amount = data.get("extracted_amount")
    if raw_amount is not None:
        try:
            amount = Decimal(str(raw_amount))
        except InvalidOperation:
            amount = None

    parsed_date = None
    raw_date = data.get("extracted_date")
    if raw_date:
        try:
            parsed_date = date.fromisoformat(str(raw_date)[:10])
        except ValueError:
            parsed_date = None

    reasoning = str(data.get("reasoning", "")).strip()
    if not reasoning:
        return None

    payment_id = data.get("extracted_payment_id")
    return _ParsedVerdict(
        verdict=verdict,
        extracted_payment_id=str(payment_id).strip() if payment_id else None,
        extracted_amount=amount,
        extracted_date=parsed_date,
        ai_edited_suspected=bool(data.get("ai_edited_suspected", False)),
        reasoning=reasoning,
    )
