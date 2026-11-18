"""Sign-in with a Mirza account (USSO). Cookies and tokens are never logged."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from fastapi import BackgroundTasks, HTTPException, Request
from pymongo.database import Database
from usso import APIHeaderConfig, AuthConfig
from usso.integrations.fastapi import USSOAuthentication

from metafeed.config import Settings
from metafeed.library import LibrarySync, credentials
from metafeed.projects import upsert_user


@dataclass(frozen=True)
class CurrentUser:
    id: str
    name: str


def build_usso(settings: Settings) -> USSOAuthentication:
    """Same setup as Mirza's ai-toolkit: JWT via JWKS, API key via the verify endpoint."""
    base = settings.usso_base_url
    return USSOAuthentication(
        jwt_config=AuthConfig(
            jwks_url=f"{base}/.well-known/jwks.json",
            api_key_header=APIHeaderConfig(
                header_name="x-api-key",
                verify_endpoint=f"{base}/api/sso/v1/apikeys/verify",
            ),
        ),
        from_usso_base_url=base,
        raise_exception=False,
    )


def unauthenticated() -> HTTPException:
    return HTTPException(status_code=401, detail="unauthenticated")


def make_current_user(
    settings: Settings,
    db: Database,
    usso: Callable[[Request], object] | None = None,
    library: LibrarySync | None = None,
) -> Callable[..., CurrentUser]:
    """Build the `current_user` dependency. `usso` can be replaced in tests."""
    usso_dep = usso if usso is not None else build_usso(settings)

    def current_user(request: Request, background: BackgroundTasks) -> CurrentUser:
        usso_user = None if settings.auth_fake_user else usso_dep(request)
        if settings.auth_fake_user:
            user = CurrentUser(settings.auth_fake_user, settings.auth_fake_user)
        else:
            user_id = getattr(usso_user, "user_id", "") if usso_user is not None else ""
            if not user_id:
                raise unauthenticated()
            user = CurrentUser(user_id, getattr(usso_user, "user_name", "") or user_id)
        request.state.user_id = user.id
        if db.users.count_documents({"_id": user.id}, limit=1) == 0:
            upsert_user(db, user.id, user.name, datetime.now(UTC))
        if library is not None and library.has_pending(user.id):
            # the earlier change did not reach the library; this is the user's next sign-in
            background.add_task(
                library.flush, user.id, credentials(request), request.state.trace_id
            )
        return user

    return current_user
