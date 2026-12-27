"""Cookie-backed account authentication and private activity."""
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from uuid import uuid4
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field, SecretStr, StringConstraints
from sqlalchemy import delete, insert, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.core.config import settings
from app.core.db import get_db
from app.core.rate_limit import _increment
from app.models.accounts import accounts, sessions

router = APIRouter(prefix="/api/account", tags=["account"])
COOKIE = "msp_session"
TTL = 7 * 86400
SECURE = settings.environment.lower() == "production"
Short = Annotated[str, StringConstraints(max_length=500)]


class Credentials(BaseModel):
    email: EmailStr
    password: SecretStr


class Booking(BaseModel):
    id: Short
    clinic_id: Short
    clinic_name: Short
    clinic_city: Short
    service_id: Short | None = None
    service_name: Short
    category: Short
    price_kzt: float = Field(ge=0, le=1000000000)
    datetime: Short
    created_at: Short
    status: Literal["upcoming", "completed", "cancelled"]


class RecentSearch(BaseModel):
    q: Short
    service_id: Short | None = None
    city: Short | None = None
    at: Short


class Activity(BaseModel):
    favoriteClinicIds: list[Short] = Field(default_factory=list, max_length=200)
    bookings: list[Booking] = Field(default_factory=list, max_length=100)
    recentSearches: list[RecentSearch] = Field(default_factory=list, max_length=10)


class ActivityUpdate(BaseModel):
    account_id: str
    activity: Activity


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def password_hash(password: str, salt: str) -> str:
    return salt + "$" + hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 600000).hex()


def origin_check(request: Request):
    if request.headers.get("origin") not in settings.cors_origins_list:
        raise HTTPException(403, "Untrusted origin")


def private(response: Response):
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Vary"] = "Cookie"


async def throttle(email: str):
    try:
        total = await _increment("account:global", 60)
        per_account = await _increment("account:email:" + digest(email), 60)
    except Exception:
        raise HTTPException(503, "Authentication temporarily unavailable")
    if total > 60 or per_account > 5:
        raise HTTPException(429, "Too many attempts; try again in one minute")


async def issue_session(db, response, row, old_token):
    token = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    await db.execute(delete(sessions).where(sessions.c.expires_at <= now))
    if old_token:
        await db.execute(delete(sessions).where(sessions.c.token_hash == digest(old_token)))
    await db.execute(insert(sessions).values(token_hash=digest(token), account_id=row["id"], expires_at=now + timedelta(seconds=TTL)))
    await db.commit()
    response.set_cookie(COOKIE, token, max_age=TTL, httponly=True, secure=SECURE, samesite="lax", path="/api/account")
    private(response)
    return account_data(row)


def activity_data(activity: Activity) -> dict:
    # Keep explicit null service IDs for unmatched bookings while retaining
    # the existing omission of optional recent-search fields.
    data = activity.model_dump(exclude_none=True)
    data["bookings"] = [booking.model_dump() for booking in activity.bookings]
    return data


def account_data(row):
    return {"id": row["id"], "email": row["email"], "activity": activity_data(Activity.model_validate(row["activity"]))}


async def current_account(request: Request, db: AsyncSession):
    token = request.cookies.get(COOKIE)
    if not token or len(token) > 128:
        raise HTTPException(401, "Sign in required")
    row = (await db.execute(select(accounts).join(sessions, accounts.c.id == sessions.c.account_id).where(sessions.c.token_hash == digest(token), sessions.c.expires_at > datetime.now(timezone.utc)))).mappings().first()
    if row is None:
        raise HTTPException(401, "Sign in required")
    return row


@router.post("/register")
async def register(body: Credentials, request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    origin_check(request)
    email = str(body.email).lower()
    password = body.password.get_secret_value()
    if not 10 <= len(password) <= 128 or len(email) > 254:
        raise HTTPException(400, "Password must contain 10–128 characters")
    await throttle(email)
    hashed = await run_in_threadpool(password_hash, password, secrets.token_hex(16))
    row = {"id": str(uuid4()), "email": email, "password_hash": hashed, "activity": {}}
    try:
        await db.execute(insert(accounts).values(**row))
        return await issue_session(db, response, row, request.cookies.get(COOKIE))
    except IntegrityError:
        await db.rollback()
        raise HTTPException(409, "Account already exists")


@router.post("/login")
async def login(body: Credentials, request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    origin_check(request)
    email = str(body.email).lower()
    password = body.password.get_secret_value()
    if not 10 <= len(password) <= 128 or len(email) > 254:
        raise HTTPException(401, "Invalid email or password")
    await throttle(email)
    row = (await db.execute(select(accounts).where(accounts.c.email == email))).mappings().first()
    salt = row["password_hash"].split("$")[0] if row else "0" * 32
    candidate = await run_in_threadpool(password_hash, password, salt)
    if row is None or not hmac.compare_digest(candidate, row["password_hash"]):
        raise HTTPException(401, "Invalid email or password")
    return await issue_session(db, response, row, request.cookies.get(COOKIE))


@router.get("/me")
async def me(request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    private(response)
    return account_data(await current_account(request, db))


@router.post("/logout")
async def logout(request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    origin_check(request)
    token = request.cookies.get(COOKIE)
    if token:
        await db.execute(delete(sessions).where(sessions.c.token_hash == digest(token)))
        await db.commit()
    response.delete_cookie(COOKIE, path="/api/account", secure=SECURE, httponly=True, samesite="lax")
    private(response)
    return {"ok": True}


@router.post("/activity")
async def save_activity(body: ActivityUpdate, request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    origin_check(request)
    row = await current_account(request, db)
    if row["id"] != body.account_id:
        raise HTTPException(403, "Account mismatch")
    await db.execute(update(accounts).where(accounts.c.id == row["id"]).values(activity=activity_data(body.activity)))
    await db.commit()
    private(response)
    return {"ok": True}
