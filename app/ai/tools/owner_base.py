"""Owner-side tool contract.

The store-owner counterpart of `ToolContext`. It carries the owner's
`store_id` directly from their token rather than resolving a
`selected_store_id()`: an owner's store is fixed by who they are, not chosen
mid-conversation the way a shopping customer picks a store.

The same two invariants as the customer tools hold, by construction:
the LLM's arguments are validated against a strict schema before a handler
runs, and no tool's argument schema has a `store_id` field — there is nowhere
for the model to put one even if it tried.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import AuthContext


@dataclass(frozen=True, slots=True)
class OwnerToolContext:
    """Server-resolved store identity, injected around every call."""

    session: AsyncSession
    auth: AuthContext
    chat_session_id: UUID

    @property
    def store_id(self) -> UUID:
        """The acting store, straight from the authenticated token."""
        return self.auth.require_store_id()
