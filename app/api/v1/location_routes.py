"""Store location endpoints (Section 11). Thin controllers only."""

from __future__ import annotations

from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.core.permissions import Permission
from app.dependencies import DbSession, StoreAuth, require_permission
from app.schemas.common import ERROR_RESPONSES, PagedResult, SuccessResponse, ok
from app.schemas.location import (
    LocationCreateRequest,
    LocationResponse,
    LocationUpdateRequest,
    NearbyStoreResponse,
)
from app.services.location_service import LocationService

router = APIRouter(prefix="/locations", tags=["locations"], responses=ERROR_RESPONSES)


def get_location_service(session: DbSession) -> LocationService:
    return LocationService(session)


LocationServiceDep = Annotated[LocationService, Depends(get_location_service)]


# --- public / customer / AI read path ----------------------------------


@router.get(
    "/nearby",
    response_model=SuccessResponse[list[NearbyStoreResponse]],
    summary="Find active stores near a coordinate",
)
async def find_nearby_stores(
    service: LocationServiceDep,
    latitude: Decimal,
    longitude: Decimal,
    radius_km: Decimal = Decimal("10"),
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> dict:
    results = await service.find_nearby_stores(
        latitude=latitude, longitude=longitude, radius_km=radius_km, limit=limit
    )
    return ok(results)


@router.get(
    "/store/{store_id}",
    response_model=SuccessResponse[list[LocationResponse]],
    summary="List a store's public locations",
)
async def list_public_locations(store_id: UUID, service: LocationServiceDep) -> dict:
    locations = await service.list_public_for_store(store_id)
    return ok([LocationResponse.model_validate(location) for location in locations])


# --- store-side CRUD ----------------------------------------------------


@router.post(
    "",
    response_model=SuccessResponse[LocationResponse],
    summary="Create a location for the caller's store",
)
async def create_location(
    payload: LocationCreateRequest,
    service: LocationServiceDep,
    auth: Annotated[
        StoreAuth, Depends(require_permission(Permission.LOCATION_WRITE))
    ],
) -> dict:
    location = await service.create(auth, payload)
    return ok(LocationResponse.model_validate(location), message="Location created")


@router.get(
    "",
    response_model=SuccessResponse[PagedResult[LocationResponse]],
    summary="List the caller's store locations",
)
async def list_locations(
    service: LocationServiceDep,
    auth: StoreAuth,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict:
    rows, total = await service.list_for_store(auth, limit=limit, offset=offset)
    return ok(
        PagedResult(
            items=[LocationResponse.model_validate(location) for location in rows],
            total=total,
            limit=limit,
            offset=offset,
        )
    )


@router.get(
    "/{location_id}",
    response_model=SuccessResponse[LocationResponse],
    summary="Get a location owned by the caller's store",
)
async def get_location(
    location_id: UUID, service: LocationServiceDep, auth: StoreAuth
) -> dict:
    location = await service.get(auth, location_id)
    return ok(LocationResponse.model_validate(location))


@router.patch(
    "/{location_id}",
    response_model=SuccessResponse[LocationResponse],
    summary="Update a location owned by the caller's store",
)
async def update_location(
    location_id: UUID,
    payload: LocationUpdateRequest,
    service: LocationServiceDep,
    auth: Annotated[
        StoreAuth, Depends(require_permission(Permission.LOCATION_WRITE))
    ],
) -> dict:
    location = await service.update(auth, location_id, payload)
    return ok(LocationResponse.model_validate(location), message="Location updated")


@router.post(
    "/{location_id}/deactivate",
    response_model=SuccessResponse[LocationResponse],
    summary="Deactivate a location",
)
async def deactivate_location(
    location_id: UUID,
    service: LocationServiceDep,
    auth: Annotated[
        StoreAuth, Depends(require_permission(Permission.LOCATION_WRITE))
    ],
) -> dict:
    location = await service.deactivate(auth, location_id)
    return ok(
        LocationResponse.model_validate(location), message="Location deactivated"
    )
