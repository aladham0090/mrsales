"""v1 router aggregation (Section 19). One place that knows every route module."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1 import auth_routes

api_router = APIRouter()
api_router.include_router(auth_routes.router)
