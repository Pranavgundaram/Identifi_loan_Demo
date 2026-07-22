"""POST /api/auth/signup, POST /api/auth/login, GET /api/auth/me."""

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.config import settings
from app.db.models import User
from app.db.session import async_session_factory
from app.security.auth import create_access_token, get_current_user, hash_password, verify_password
from app.security.rate_limit import limiter

router = APIRouter(prefix="/api/auth")


class SignupRequest(BaseModel):
    email: EmailStr
    password: str


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    email: str


class MeResponse(BaseModel):
    email: str


MIN_PASSWORD_LENGTH = 8


@router.post("/signup", response_model=TokenResponse)
@limiter.limit(f"{settings.auth_rate_limit_per_minute}/minute")
async def signup(request: Request, body: SignupRequest) -> TokenResponse:
    if len(body.password) < MIN_PASSWORD_LENGTH:
        raise HTTPException(
            status_code=400, detail=f"Password must be at least {MIN_PASSWORD_LENGTH} characters."
        )

    async with async_session_factory() as session:
        user = User(email=body.email.lower(), hashed_password=hash_password(body.password))
        session.add(user)
        try:
            await session.commit()
        except IntegrityError:
            raise HTTPException(status_code=409, detail="An account with this email already exists.")
        await session.refresh(user)

    token = create_access_token(user.id, user.email)
    return TokenResponse(access_token=token, email=user.email)


@router.post("/login", response_model=TokenResponse)
@limiter.limit(f"{settings.auth_rate_limit_per_minute}/minute")
async def login(request: Request, body: LoginRequest) -> TokenResponse:
    async with async_session_factory() as session:
        user = (
            await session.execute(select(User).where(User.email == body.email.lower()))
        ).scalars().first()

    # Same generic error whether the email doesn't exist or the password is
    # wrong — don't let this endpoint be used to enumerate registered emails.
    if user is None or not verify_password(body.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="Incorrect email or password.")

    token = create_access_token(user.id, user.email)
    return TokenResponse(access_token=token, email=user.email)


@router.get("/me", response_model=MeResponse)
async def me(user: User = Depends(get_current_user)) -> MeResponse:
    return MeResponse(email=user.email)
