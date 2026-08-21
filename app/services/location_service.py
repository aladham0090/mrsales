"""LocationService — Section 11."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundException, ValidationException
from app.core.security import AuthContext
from app.models.location import StoreLocation
from app.repositories.location_repository import LocationRepository
from app.schemas.location import (
    LocationCreateRequest,
    LocationUpdateRequest,
    NearbyStoreResponse,
)

_MAX_RADIUS_KM = Decimal("200")


class LocationNotFoundException(NotFoundException):
    error_code = "LOCATION_NOT_FOUND"
    default_message = "Store location was not found"


class LocationService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._locations = LocationRepository(session)

    async def create(
        self, auth: AuthContext, payload: LocationCreateRequest
    ) -> StoreLocation:
        store_id = auth.require_store_id()
        self._validate_coordinates(payload.latitude, payload.longitude)
        location = StoreLocation(
            store_id=store_id,
            label=payload.label,
            address=payload.address,
            city=payload.city,
            country=payload.country,
            latitude=payload.latitude,
            longitude=payload.longitude,
            is_active=payload.is_active,
        )
        await self._locations.add_and_flush(location)
        await self._session.commit()
        return location

    async def update(
        self,
        auth: AuthContext,
        location_id: uuid.UUID,
        payload: LocationUpdateRequest,
    ) -> StoreLocation:
        store_id = auth.require_store_id()
        location = await self._get_owned(location_id, store_id)
        values = payload.model_dump(exclude_unset=True)
        if not values:
            raise ValidationException("No fields to update", error_code="EMPTY_UPDATE")
        self._validate_coordinates(
            values.get("latitude", location.latitude),
            values.get("longitude", location.longitude),
        )
        await self._locations.update_fields(location, values)
        await self._session.commit()
        return location

    async def deactivate(
        self, auth: AuthContext, location_id: uuid.UUID
    ) -> StoreLocation:
        store_id = auth.require_store_id()
        location = await self._get_owned(location_id, store_id)
        await self._locations.update_fields(location, {"is_active": False})
        await self._session.commit()
        return location

    async def get(self, auth: AuthContext, location_id: uuid.UUID) -> StoreLocation:
        return await self._get_owned(location_id, auth.require_store_id())

    async def list_for_store(
        self, auth: AuthContext, *, limit: int = 50, offset: int = 0
    ) -> tuple[Sequence[StoreLocation], int]:
        store_id = auth.require_store_id()
        rows = await self._locations.list_for_store(store_id, limit=limit, offset=offset)
        total = await self._locations.count_for_store(store_id)
        return rows, total

    # --- customer / AI read path -------------------------------------------

    async def list_public_for_store(
        self, store_id: uuid.UUID
    ) -> Sequence[StoreLocation]:
        return await self._locations.list_public_for_store(store_id)

    async def find_nearby_stores(
        self,
        *,
        latitude: Decimal,
        longitude: Decimal,
        radius_km: Decimal = Decimal("10"),
        limit: int = 20,
    ) -> list[NearbyStoreResponse]:
        """Nearby ACTIVE stores. Backs the AI `get_nearby_stores` tool."""
        self._validate_coordinates(latitude, longitude, required=True)
        if radius_km <= 0 or radius_km > _MAX_RADIUS_KM:
            raise ValidationException(
                f"radius_km must be between 0 and {_MAX_RADIUS_KM}",
                error_code="INVALID_RADIUS",
            )
        rows = await self._locations.find_nearby(
            latitude=latitude, longitude=longitude, radius_km=radius_km, limit=limit
        )
        return [
            NearbyStoreResponse(
                store_id=row.store_id,
                store_name=row.store_name,
                location_id=row.location_id,
                address=row.address,
                city=row.city,
                distance_km=Decimal(str(round(float(row.distance_km), 2))),
            )
            for row in rows
        ]

    # --- internals ----------------------------------------------------------

    async def _get_owned(
        self, location_id: uuid.UUID, store_id: uuid.UUID
    ) -> StoreLocation:
        location = await self._locations.get_for_store(location_id, store_id)
        if location is None:
            raise LocationNotFoundException()
        return location

    @staticmethod
    def _validate_coordinates(
        latitude: Decimal | None, longitude: Decimal | None, *, required: bool = False
    ) -> None:
        if latitude is None and longitude is None:
            if required:
                raise ValidationException(
                    "Latitude and longitude are required",
                    error_code="COORDINATES_REQUIRED",
                )
            return
        if (latitude is None) != (longitude is None):
            raise ValidationException(
                "Latitude and longitude must be provided together",
                error_code="INCOMPLETE_COORDINATES",
            )
