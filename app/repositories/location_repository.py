"""Store location data access — Section 11."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from decimal import Decimal

from sqlalchemy import Row, func, select

from app.core.enums import StoreStatus
from app.models.location import StoreLocation
from app.models.store import Store
from app.repositories.base import TenantRepository


class LocationRepository(TenantRepository[StoreLocation]):
    model = StoreLocation

    async def list_for_store(
        self,
        store_id: uuid.UUID,
        *,
        limit: int = 50,
        offset: int = 0,
        include_inactive: bool = True,
    ) -> Sequence[StoreLocation]:
        stmt = select(StoreLocation).where(StoreLocation.store_id == store_id)
        if not include_inactive:
            stmt = stmt.where(StoreLocation.is_active.is_(True))
        stmt = stmt.order_by(StoreLocation.created_at).limit(limit).offset(offset)
        return await self._all(stmt)

    async def find_nearby(
        self,
        *,
        latitude: Decimal,
        longitude: Decimal,
        radius_km: Decimal,
        limit: int = 20,
    ) -> Sequence[Row]:
        """Nearest active locations of ACTIVE stores, with distance in km.

        Uses the spherical-law-of-cosines great-circle formula in SQL. Plain
        numeric columns keep this portable; a PostGIS/geography index is the
        obvious upgrade once query volume justifies it (Section 11).
        """
        earth_radius_km = 6371.0
        lat_radians = func.radians(func.cast(latitude, StoreLocation.latitude.type))
        distance = earth_radius_km * func.acos(
            func.least(
                1.0,
                func.cos(lat_radians)
                * func.cos(func.radians(StoreLocation.latitude))
                * func.cos(func.radians(StoreLocation.longitude) - func.radians(longitude))
                + func.sin(lat_radians) * func.sin(func.radians(StoreLocation.latitude)),
            )
        )
        stmt = (
            select(
                StoreLocation.id.label("location_id"),
                StoreLocation.store_id,
                Store.name.label("store_name"),
                StoreLocation.address,
                StoreLocation.city,
                StoreLocation.latitude,
                StoreLocation.longitude,
                distance.label("distance_km"),
            )
            .join(Store, Store.id == StoreLocation.store_id)
            .where(
                StoreLocation.is_active.is_(True),
                StoreLocation.latitude.is_not(None),
                StoreLocation.longitude.is_not(None),
                Store.is_active.is_(True),
                Store.status == StoreStatus.ACTIVE,
                distance <= float(radius_km),
            )
            .order_by(distance)
            .limit(limit)
        )
        result = await self._session.execute(stmt)
        return result.all()

    async def list_public_for_store(self, store_id: uuid.UUID) -> Sequence[StoreLocation]:
        """Active locations of an active store, for the customer/AI read path."""
        stmt = (
            select(StoreLocation)
            .join(Store, Store.id == StoreLocation.store_id)
            .where(
                StoreLocation.store_id == store_id,
                StoreLocation.is_active.is_(True),
                Store.is_active.is_(True),
                Store.status == StoreStatus.ACTIVE,
            )
            .order_by(StoreLocation.created_at)
        )
        return await self._all(stmt)
