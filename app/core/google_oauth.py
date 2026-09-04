"""Google Sign-In ID token verification (Section: OAuth).

Verifies the JWT the mobile app receives from `google_sign_in` against
Google's published public keys and our own OAuth client ID, entirely
offline after the keys are cached - never trust a claim inside the token
before this check passes.
"""

from __future__ import annotations

from dataclasses import dataclass

from google.auth.transport import requests as google_requests
from google.oauth2 import id_token as google_id_token

from app.core.config import settings
from app.core.exceptions import UnauthorizedException

_request = google_requests.Request()


@dataclass(frozen=True, slots=True)
class GoogleProfile:
    email: str
    email_verified: bool
    first_name: str | None
    last_name: str | None


def verify_google_id_token(token: str) -> GoogleProfile:
    """Raises UnauthorizedException if the token is invalid, expired, or was
    not issued for this app's OAuth client ID."""
    try:
        claims = google_id_token.verify_oauth2_token(
            token, _request, audience=settings.google_oauth_client_id
        )
    except ValueError as exc:  # google-auth raises ValueError for any verification failure
        raise UnauthorizedException(
            "Could not verify Google sign-in", error_code="GOOGLE_TOKEN_INVALID"
        ) from exc

    email = claims.get("email")
    if not email:
        raise UnauthorizedException(
            "Google account has no email", error_code="GOOGLE_TOKEN_INVALID"
        )

    given_name = claims.get("given_name")
    family_name = claims.get("family_name")
    if not given_name:
        # Fall back to splitting the full name so first_name is never blank.
        full_name = (claims.get("name") or "").strip()
        parts = full_name.split(" ", 1) if full_name else []
        given_name = parts[0] if parts else email.split("@")[0]
        family_name = family_name or (parts[1] if len(parts) > 1 else None)

    return GoogleProfile(
        email=str(email).strip().lower(),
        email_verified=bool(claims.get("email_verified", False)),
        first_name=given_name,
        last_name=family_name,
    )
