"""FR-01: реєстрація, вхід, профіль; FR-12: експорт і видалення власних даних."""
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field, model_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.core.config import settings
from app.core.database import get_db
from app.core.security import (PASSWORD_MAX_LENGTH, SlidingWindowLimiter, create_access_token, hash_password,
                               password_problem, verify_password)
from app.models import (ROLE_ADMIN, HiddenMovie, InteractionEvent, Payment, Rating, RecommendationLog, User,
                        UserPreference, WatchlistItem)
from app.services.billing import entitlements

router = APIRouter(prefix="/auth", tags=["Авторизація"])

login_failures = SlidingWindowLimiter(settings.LOGIN_MAX_FAILURES, settings.RATE_WINDOW_SECONDS)
registrations = SlidingWindowLimiter(settings.REGISTER_MAX_PER_WINDOW, settings.RATE_WINDOW_SECONDS)


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(max_length=PASSWORD_MAX_LENGTH)
    display_name: str = Field(min_length=1, max_length=80)

    @model_validator(mode="after")
    def _strong_password(self) -> "RegisterIn":
        problem = password_problem(self.password, self.email, self.display_name)
        if problem:
            raise ValueError(problem)
        return self


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(max_length=PASSWORD_MAX_LENGTH)


class DeleteIn(BaseModel):
    password: str = Field(max_length=PASSWORD_MAX_LENGTH)


def user_out(db: Session, user: User) -> dict:
    return {"id": user.id, "email": user.email, "display_name": user.display_name, "role": user.role,
            "premium": entitlements(db, user).premium, "onboarding_completed": user.onboarding_completed,
            "created_at": user.created_at.isoformat()}


def token_out(db: Session, user: User) -> dict:
    return {"access_token": create_access_token(user.id), "token_type": "bearer", "user": user_out(db, user)}


def _check_limit(limiter: SlidingWindowLimiter, key: str) -> None:
    wait = limiter.retry_after(key)
    if wait:
        raise HTTPException(429, "Забагато спроб. Спробуйте трохи пізніше.", headers={"Retry-After": str(wait)})


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


@router.post("/register", status_code=201)
def register(body: RegisterIn, request: Request, db: Session = Depends(get_db)):
    ip = _client_ip(request)
    _check_limit(registrations, ip)
    registrations.hit(ip)
    user = User(email=body.email.lower(), display_name=body.display_name.strip() or "Користувач",
                password_hash=hash_password(body.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Користувач з таким email вже існує") from None
    return token_out(db, user)


@router.post("/login")
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    key = f"{_client_ip(request)}|{body.email.lower()}"
    _check_limit(login_failures, key)
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if not verify_password(body.password, user.password_hash if user else None):
        login_failures.hit(key)
        raise HTTPException(401, "Невірний email або пароль")
    if not user.is_active:
        raise HTTPException(403, "Обліковий запис заблоковано")
    login_failures.reset(key)
    return token_out(db, user)


@router.get("/me")
def me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return user_out(db, user)


@router.get("/me/export")
def export_data(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Усі персональні дані користувача в машиночитному форматі."""
    def rows(model, *fields):
        query = select(*(getattr(model, f) for f in fields)).where(model.user_id == user.id)
        return [dict(r._mapping) for r in db.execute(query)]
    return {"profile": user_out(db, user),
            "genre_preferences": rows(UserPreference, "genre_id", "weight"),
            "ratings": rows(Rating, "movie_id", "rating_value", "created_at"),
            "watchlist": rows(WatchlistItem, "movie_id", "created_at"),
            "hidden": rows(HiddenMovie, "movie_id", "created_at"),
            "events": rows(InteractionEvent, "event_type", "movie_id", "value", "context", "created_at"),
            "recommendations": rows(RecommendationLog, "context", "query_text", "items", "created_at"),
            "payments": rows(Payment, "id", "plan_code", "amount", "currency", "status", "created_at")}


@router.post("/me/delete", status_code=204)
def delete_account(body: DeleteIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Видаляє акаунт і всі пов'язані дані (каскадно). Потрібне підтвердження паролем."""
    if not verify_password(body.password, user.password_hash):
        raise HTTPException(403, "Невірний пароль")
    if user.role == ROLE_ADMIN:
        raise HTTPException(409, "Обліковий запис адміністратора видалити не можна")
    db.delete(user)
    db.commit()
