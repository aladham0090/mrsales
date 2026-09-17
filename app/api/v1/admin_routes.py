"""Admin dashboard round: the platform-wide super-admin surface.

Every route here is gated by `require_admin` (Section 6: a separate
identity context, not a `store_users` role) except the login route itself,
which is public but rate-limited exactly like customer/store login.

Scope for this round (owner-confirmed): Dashboard overview, Stores
directory, Users directory, Billing & Subscriptions, Security & Audit.
System Health and Support are explicitly deferred - no monitoring or
ticketing infrastructure exists yet for either.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response

from app.api.v1.report_routes import _export_response
from app.core.enums import ReportExportFormat
from app.dependencies import AdminAuth, ClientIp, DbSession
from app.schemas.admin import (
    AdminAuditResponse,
    AdminBillingResponse,
    AdminLoginRequest,
    AdminOverviewResponse,
    AdminStoreDetailResponse,
    AdminStoresResponse,
    AdminSubscriptionsResponse,
    AdminTokenResponse,
    AdminUsersResponse,
)
from app.schemas.common import ERROR_RESPONSES, SuccessResponse, ok
from app.services.admin_auth_service import AdminAuthService
from app.services.admin_report_service import AdminReportService

router = APIRouter(prefix="/admin", tags=["admin"], responses=ERROR_RESPONSES)

Limit100 = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]


def get_admin_auth_service(session: DbSession) -> AdminAuthService:
    return AdminAuthService(session)


def get_admin_report_service(session: DbSession) -> AdminReportService:
    return AdminReportService(session)


@router.post(
    "/auth/login",
    response_model=SuccessResponse[AdminTokenResponse],
    summary="Log in as the platform admin",
    description=(
        "The single hardcoded admin identity (settings.admin_email / "
        "admin_password_hash) - not a store_users role, no signup exists. "
        "Rate limited the same way as customer/store login. Returns 401 "
        "with a generic message for any credential failure."
    ),
)
async def admin_login(
    payload: AdminLoginRequest,
    service: Annotated[AdminAuthService, Depends(get_admin_auth_service)],
    ip: ClientIp,
) -> dict:
    result = await service.login(payload.email, payload.password, ip_address=ip)
    return ok(result)


@router.get(
    "/reports/overview",
    response_model=SuccessResponse[AdminOverviewResponse],
    summary="Platform-wide KPIs: stores, users, orders, revenue, subscription mix",
)
async def admin_overview(
    service: Annotated[AdminReportService, Depends(get_admin_report_service)],
    auth: AdminAuth,
) -> dict:
    return ok(await service.overview())


@router.get(
    "/reports/stores",
    response_model=SuccessResponse[AdminStoresResponse],
    summary="Every store on the platform, searchable",
)
async def admin_stores(
    service: Annotated[AdminReportService, Depends(get_admin_report_service)],
    auth: AdminAuth,
    search: str | None = None,
    limit: Limit100 = 25,
    offset: Offset = 0,
) -> dict:
    return ok(await service.list_stores(search=search, limit=limit, offset=offset))


@router.get(
    "/reports/stores/{store_id}",
    response_model=SuccessResponse[AdminStoreDetailResponse],
    summary="One store's detail: profile, recent activity, subscription history",
)
async def admin_store_detail(
    store_id: UUID,
    service: Annotated[AdminReportService, Depends(get_admin_report_service)],
    auth: AdminAuth,
) -> dict:
    return ok(await service.store_detail(store_id))


@router.get(
    "/reports/users",
    response_model=SuccessResponse[AdminUsersResponse],
    summary="Every user on the platform - customers and store users, searchable",
)
async def admin_users(
    service: Annotated[AdminReportService, Depends(get_admin_report_service)],
    auth: AdminAuth,
    search: str | None = None,
    limit: Limit100 = 25,
    offset: Offset = 0,
) -> dict:
    return ok(await service.list_users(search=search, limit=limit, offset=offset))


@router.get(
    "/reports/billing",
    response_model=SuccessResponse[AdminBillingResponse],
    summary="Subscription-value rollup, plan mix, expiring/past-due counts",
    description=(
        "'active_subscription_value' is a subscription-value rollup of "
        "currently ACTIVE/TRIALING rows, not a reconciled payment-gateway "
        "figure - no payment integration exists in this codebase."
    ),
)
async def admin_billing(
    service: Annotated[AdminReportService, Depends(get_admin_report_service)],
    auth: AdminAuth,
) -> dict:
    return ok(await service.billing())


@router.get(
    "/reports/subscriptions",
    response_model=SuccessResponse[AdminSubscriptionsResponse],
    summary="Every store's subscription row",
)
async def admin_subscriptions(
    service: Annotated[AdminReportService, Depends(get_admin_report_service)],
    auth: AdminAuth,
    limit: Limit100 = 25,
    offset: Offset = 0,
) -> dict:
    return ok(await service.list_subscriptions(limit=limit, offset=offset))


@router.get(
    "/reports/audit",
    response_model=SuccessResponse[AdminAuditResponse],
    summary="Platform-wide audit log, no store scoping, filterable",
)
async def admin_audit(
    service: Annotated[AdminReportService, Depends(get_admin_report_service)],
    auth: AdminAuth,
    actor_email: str | None = None,
    action: str | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
    limit: Limit100 = 25,
    offset: Offset = 0,
) -> dict:
    return ok(
        await service.list_audit(
            actor_email=actor_email,
            action=action,
            start=start,
            end=end,
            limit=limit,
            offset=offset,
        )
    )


# --- downloads beyond the inline row limit -----------------------------------


@router.get("/reports/export/stores", summary="Export the stores directory")
async def export_admin_stores(
    service: Annotated[AdminReportService, Depends(get_admin_report_service)],
    auth: AdminAuth,
    format: ReportExportFormat = ReportExportFormat.CSV,
    search: str | None = None,
) -> Response:
    result = await service.list_stores(search=search, limit=_export_limit(), offset=0)
    headers = (
        "Store",
        "Owner",
        "Owner email",
        "Status",
        "Active",
        "Plan",
        "Users",
        "Orders (30d)",
        "Created",
    )
    rows = [
        [
            s.name,
            s.owner_name,
            s.owner_email,
            s.status.value,
            s.is_active,
            s.plan_name or "Free",
            s.store_user_count,
            s.orders_30d,
            s.created_at.isoformat(),
        ]
        for s in result.stores
    ]
    return _export_response("admin-stores", format, "Stores", headers, rows)


@router.get("/reports/export/users", summary="Export the users directory")
async def export_admin_users(
    service: Annotated[AdminReportService, Depends(get_admin_report_service)],
    auth: AdminAuth,
    format: ReportExportFormat = ReportExportFormat.CSV,
    search: str | None = None,
) -> Response:
    result = await service.list_users(search=search, limit=_export_limit(), offset=0)
    headers = ("Email", "Kind", "Role", "Store", "Active", "Created", "Last login")
    rows = [
        [
            u.email,
            u.kind,
            u.role or "",
            u.store_name or "",
            u.is_active,
            u.created_at.isoformat(),
            u.last_login_at.isoformat() if u.last_login_at else "",
        ]
        for u in result.users
    ]
    return _export_response("admin-users", format, "Users", headers, rows)


@router.get("/reports/export/audit", summary="Export the platform audit log")
async def export_admin_audit(
    service: Annotated[AdminReportService, Depends(get_admin_report_service)],
    auth: AdminAuth,
    format: ReportExportFormat = ReportExportFormat.CSV,
    actor_email: str | None = None,
    action: str | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
) -> Response:
    result = await service.list_audit(
        actor_email=actor_email,
        action=action,
        start=start,
        end=end,
        limit=_export_limit(),
        offset=0,
    )
    headers = (
        "Time",
        "Actor",
        "Store",
        "Action",
        "Entity type",
        "Entity id",
        "IP",
    )
    rows = [
        [
            e.created_at.isoformat(),
            e.actor_email or "",
            e.store_name or "",
            e.action,
            e.entity_type or "",
            str(e.entity_id) if e.entity_id else "",
            e.ip_address or "",
        ]
        for e in result.entries
    ]
    return _export_response("admin-audit", format, "Audit Log", headers, rows)


def _export_limit() -> int:
    """Same convention as the SQL-reporting round's export routes
    (`business_report_service.export_top_customers_rows` etc.): downloads
    are not paged like the inline view, so fetch a large-but-bounded page
    rather than a genuinely unbounded query."""
    return 10_000
