"""ConnectorChatService — bridges a WhatsApp/Telegram sender into the same
chat/sales-agent pipeline a logged-in customer uses (WhatsApp/Telegram
connector round).

The whole chat stack (`ChatSession`, `AIGateway`, `SalesAgent`) is built
around an authenticated `Customer` (a real `users` + `customers` row via
`AuthContext.require_customer_id()`). A WhatsApp/Telegram sender has no
platform account at all — no email, no password, no login. This service is
the one place that gap is bridged: the first time a given phone
number/Telegram chat id messages a store, a "shadow" Customer is
auto-provisioned (a real row, a synthetic unusable-login email, a random
unusable password) and reused on every later message from the same sender,
keyed by `Customer.connector_identity` (never `Customer.phone`, so a real
registered customer's own phone number can never collide with a shadow one).

Nothing here talks to WhatsApp or Telegram directly — that is
`whatsapp_webhook_routes.py` / `telegram_webhook_routes.py`'s job. This
service only turns "a message arrived from this sender for this store" into
a real `AuthContext` + `ChatSession` and calls `AIGateway`, exactly the way
an authenticated HTTP request would.
"""

from __future__ import annotations

import secrets
import string
import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.gateway import AIGateway, ChatReply
from app.core.enums import AuditAction, AuthContextType, ChatSessionStatus, Role
from app.core.exceptions import SessionExpiredException, SessionNotFoundException
from app.core.security import AuthContext, hash_password
from app.models.customer import Customer
from app.models.user import User
from app.repositories.audit_repository import AuditRepository
from app.repositories.chat_repository import ChatSessionRepository
from app.repositories.customer_repository import CustomerRepository
from app.services.chat_service import ChatService

_SYNTHETIC_EMAIL_DOMAIN = "connector.mrsales.internal"


@dataclass(frozen=True, slots=True)
class ConnectorChatResult:
    reply: ChatReply
    customer_id: uuid.UUID
    chat_session_id: uuid.UUID


class ConnectorChatService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._customers = CustomerRepository(session)
        self._sessions = ChatSessionRepository(session)
        self._chat = ChatService(session)
        self._audit = AuditRepository(session)

    async def handle_message(
        self,
        *,
        connector_identity: str,
        display_name: str | None,
        message_text: str,
    ) -> ConnectorChatResult:
        """Resolves (or creates) the shadow customer and an active chat
        session for `connector_identity`, then runs the same agent pipeline
        `AIGateway.handle_customer_message` runs for a logged-in customer."""
        customer = await self._get_or_create_shadow_customer(
            connector_identity, display_name
        )
        auth = self._auth_context_for(customer)
        chat_session_id = await self._get_or_create_active_session(auth)

        gateway = AIGateway(self._session)
        reply = await gateway.handle_customer_message(
            auth, chat_session_id, content=message_text
        )
        return ConnectorChatResult(
            reply=reply, customer_id=customer.id, chat_session_id=chat_session_id
        )

    # --- shadow identity -----------------------------------------------------

    async def _get_or_create_shadow_customer(
        self, connector_identity: str, display_name: str | None
    ) -> Customer:
        existing = await self._customers.get_by_connector_identity(connector_identity)
        if existing is not None:
            return existing

        synthetic_email = (
            f"{connector_identity.replace(':', '-').replace('+', '')}"
            f"@{_SYNTHETIC_EMAIL_DOMAIN}"
        ).lower()
        user = User(
            email=synthetic_email,
            password_hash=hash_password(_generate_unusable_password()),
            is_active=True,
            is_verified=False,
        )
        self._session.add(user)
        await self._session.flush()

        customer = Customer(
            user_id=user.id,
            first_name=(display_name or "Customer").strip()[:100] or "Customer",
            connector_identity=connector_identity,
            is_active=True,
        )
        self._session.add(customer)
        await self._session.flush()

        await self._audit.record(
            action=AuditAction.CONNECTOR_SHADOW_CUSTOMER_CREATED,
            actor_user_id=user.id,
            entity_type="customer",
            entity_id=customer.id,
            metadata={"connector_identity": connector_identity},
        )
        await self._session.commit()
        return customer

    def _auth_context_for(self, customer: Customer) -> AuthContext:
        return AuthContext(
            user_id=customer.user_id,
            context_type=AuthContextType.CUSTOMER,
            role=Role.CUSTOMER,
            token_id="connector",
            customer_id=customer.id,
            is_verified=False,
            permissions=frozenset(),
        )

    # --- session reuse --------------------------------------------------------

    async def _get_or_create_active_session(self, auth: AuthContext) -> uuid.UUID:
        """Reuses the sender's most recent session if it is still live;
        starts a fresh one otherwise. A WhatsApp/Telegram conversation has no
        explicit "start chat" action the way the app does, so this is the
        connector's equivalent of that button."""
        customer_id = auth.require_customer_id()
        recent = await self._sessions.list_for_customer(
            customer_id, limit=1, status=ChatSessionStatus.ACTIVE
        )
        if recent:
            try:
                session = await self._chat.get_own_session(auth, recent[0].id)
                return session.id
            except (SessionNotFoundException, SessionExpiredException):
                pass
        session = await self._chat.start_session(auth)
        return session.id


def _generate_unusable_password() -> str:
    """A random password satisfying `validate_password_strength` that no one
    will ever type — this account has no login route at all."""
    upper = secrets.choice(string.ascii_uppercase)
    lower = secrets.choice(string.ascii_lowercase)
    digit = secrets.choice(string.digits)
    rest = "".join(
        secrets.choice(string.ascii_letters + string.digits) for _ in range(29)
    )
    return upper + lower + digit + rest
