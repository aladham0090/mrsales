"""ExpenseService — SQL reporting round, report #8.

Plain CRUD over a table that did not exist before this round. Expenses are
the one new report category with genuinely nothing to build on: no
approximation, no existing table to extend, just a store owner typing in
what they actually spent.
"""

from __future__ import annotations

import uuid
from datetime import date

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import AuditAction
from app.core.exceptions import ExpenseNotFoundException, ValidationException
from app.core.security import AuthContext
from app.models.expense import Expense
from app.repositories.audit_repository import AuditRepository
from app.repositories.business_report_repository import ExpenseRepository
from app.schemas.business_report import (
    ExpenseCategoryTotal,
    ExpenseCreateRequest,
    ExpenseResponse,
    ExpensesReportResponse,
    ExpenseUpdateRequest,
)


class ExpenseService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._expenses = ExpenseRepository(session)
        self._audit = AuditRepository(session)

    async def create(
        self,
        auth: AuthContext,
        payload: ExpenseCreateRequest,
        *,
        ip_address: str | None = None,
    ) -> Expense:
        store_id = auth.require_store_id()
        expense = Expense(
            store_id=store_id,
            category=payload.category,
            description=payload.description,
            amount=payload.amount,
            currency=payload.currency,
            expense_date=payload.expense_date,
            is_recurring=payload.is_recurring,
            status=payload.status,
            created_by_user_id=auth.user_id,
        )
        await self._expenses.create(expense)
        await self._audit.record(
            action=AuditAction.EXPENSE_CREATED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="expense",
            entity_id=expense.id,
            metadata={"category": expense.category, "amount": str(expense.amount)},
            ip_address=ip_address,
        )
        await self._session.commit()
        return expense

    async def update(
        self,
        auth: AuthContext,
        expense_id: uuid.UUID,
        payload: ExpenseUpdateRequest,
        *,
        ip_address: str | None = None,
    ) -> Expense:
        store_id = auth.require_store_id()
        expense = await self._expenses.get_for_store(expense_id, store_id)
        if expense is None:
            raise ExpenseNotFoundException()

        values = payload.model_dump(exclude_unset=True)
        if not values:
            raise ValidationException("No fields to update", error_code="EMPTY_UPDATE")
        for field, value in values.items():
            setattr(expense, field, value)

        await self._audit.record(
            action=AuditAction.EXPENSE_UPDATED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="expense",
            entity_id=expense.id,
            metadata={"fields": sorted(values.keys())},
            ip_address=ip_address,
        )
        await self._session.commit()
        return expense

    async def delete(
        self,
        auth: AuthContext,
        expense_id: uuid.UUID,
        *,
        ip_address: str | None = None,
    ) -> None:
        store_id = auth.require_store_id()
        expense = await self._expenses.get_for_store(expense_id, store_id)
        if expense is None:
            raise ExpenseNotFoundException()

        await self._session.delete(expense)
        await self._audit.record(
            action=AuditAction.EXPENSE_DELETED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="expense",
            entity_id=expense_id,
            metadata={"category": expense.category, "amount": str(expense.amount)},
            ip_address=ip_address,
        )
        await self._session.commit()

    async def get(self, auth: AuthContext, expense_id: uuid.UUID) -> Expense:
        store_id = auth.require_store_id()
        expense = await self._expenses.get_for_store(expense_id, store_id)
        if expense is None:
            raise ExpenseNotFoundException()
        return expense

    async def report(
        self,
        auth: AuthContext,
        *,
        start: date | None = None,
        end: date | None = None,
        category: str | None = None,
        limit: int = 25,
        offset: int = 0,
    ) -> ExpensesReportResponse:
        store_id = auth.require_store_id()
        items = await self._expenses.list_for_store(
            store_id, start=start, end=end, category=category, limit=limit, offset=offset
        )
        total = await self._expenses.count_for_store(
            store_id, start=start, end=end, category=category
        )
        totals = await self._expenses.total_approved(store_id, start=start, end=end)
        by_category_rows = await self._expenses.totals_by_category(
            store_id, start=start, end=end
        )
        currency = items[0].currency if items else "EGP"
        return ExpensesReportResponse(
            currency=currency,
            total_amount=totals.total_amount,
            expense_count=int(totals.expense_count or 0),
            by_category=[
                ExpenseCategoryTotal(
                    category=row.category,
                    total_amount=row.total_amount,
                    expense_count=int(row.expense_count or 0),
                )
                for row in by_category_rows
            ],
            items=[ExpenseResponse.model_validate(e) for e in items],
            total=total,
            limit=limit,
            offset=offset,
            truncated=total > offset + len(items),
        )

    _EXPORT_HEADERS = (
        "id",
        "category",
        "description",
        "amount",
        "currency",
        "expense_date",
        "is_recurring",
        "status",
    )

    async def export_rows(
        self,
        auth: AuthContext,
        *,
        start: date | None = None,
        end: date | None = None,
        category: str | None = None,
    ) -> tuple[tuple[str, ...], list[list]]:
        store_id = auth.require_store_id()
        rows = await self._expenses.list_for_store(
            store_id, start=start, end=end, category=category, limit=10_000, offset=0
        )
        return self._EXPORT_HEADERS, [
            [
                str(e.id),
                e.category,
                e.description or "",
                e.amount,
                e.currency,
                e.expense_date.isoformat(),
                e.is_recurring,
                e.status.value,
            ]
            for e in rows
        ]
