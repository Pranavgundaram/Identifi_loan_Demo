"""Real (if minimally-scoped) user auth: bcrypt password hashing + JWT
bearer tokens. Gates the whole demo — every /api/demo/* route requires a
valid token, via the get_current_user dependency below.

Tokens are read from either the `Authorization: Bearer <token>` header
(normal fetch calls) or a `?token=` query param (the SSE stream endpoint —
the browser's native EventSource can't set custom headers, so the token
rides in the URL for that one route only). Stored client-side in
localStorage, not a cookie: this app's frontend/backend are deployed as
two separate services on different domains (see infra/README.md), where
cross-origin cookies would need extra SameSite/domain plumbing for no
real benefit here — this is a demo gate over mock data, not a system
protecting real financial records.
"""

from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import HTTPException, Request
from sqlalchemy import select

from app.config import settings
from app.db.models import User
from app.db.session import async_session_factory

JWT_ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, hashed_password: str) -> bool:
    return bcrypt.checkpw(password.encode("utf-8"), hashed_password.encode("utf-8"))


def create_access_token(user_id: int, email: str) -> str:
    expires_at = datetime.now(timezone.utc) + timedelta(hours=settings.jwt_expire_hours)
    payload = {"sub": str(user_id), "email": email, "exp": expires_at}
    return jwt.encode(payload, settings.jwt_secret, algorithm=JWT_ALGORITHM)


def _extract_token(request: Request) -> str | None:
    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.lower().startswith("bearer "):
        return auth_header[7:]
    return request.query_params.get("token")


async def get_current_user(request: Request) -> User:
    token = _extract_token(request)
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated.")

    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[JWT_ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Session expired — please log in again.")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid session token.")

    user_id = int(payload["sub"])
    async with async_session_factory() as session:
        user = (await session.execute(select(User).where(User.id == user_id))).scalars().first()
    if user is None:
        raise HTTPException(status_code=401, detail="Account no longer exists.")
    return user
