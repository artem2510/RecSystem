"""FR-23: «Разом» — підбір фільму для компанії за кодами смаку друзів (Premium).

Код смаку створює сам користувач і може будь-коли змінити чи вимкнути його. Хто має код,
отримує спільні рекомендації з урахуванням смаку власника, але не бачить його оцінок:
у відповіді лише ім'я та відсоток відповідності кожного фільму.
"""
import re
import secrets

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import current_user, to_plain
from app.core.database import get_db
from app.ml.emotions import CONTEXT_BY_CODE
from app.models import InteractionEvent, User
from app.services.billing import GROUP_MAX_FRIENDS, entitlements
from app.services.engine import engine
from app.services.signals import load_signals

router = APIRouter(tags=["Разом"])

ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # без схожих символів 0/O, 1/I
CODE_LENGTH = 8


def normalize_code(code: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", code.upper())


def _display(code: str) -> str:
    return f"{code[:4]}-{code[4:]}"


def _friend(db: Session, user: User, code: str) -> User:
    norm = normalize_code(code)
    friend = db.scalar(select(User).where(User.taste_code == norm)) if len(norm) == CODE_LENGTH else None
    if friend is None or not friend.is_active or friend.is_community:
        raise HTTPException(404, f"Код смаку «{code}» не знайдено")
    if friend.id == user.id:
        raise HTTPException(422, "Це ваш власний код")
    return friend


@router.get("/me/taste-code")
def get_code(user: User = Depends(current_user)):
    return {"code": _display(user.taste_code) if user.taste_code else None}


@router.post("/me/taste-code")
def new_code(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Створює новий код; попередній перестає діяти."""
    for _ in range(5):
        user.taste_code = "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))
        try:
            db.commit()
            return {"code": _display(user.taste_code)}
        except IntegrityError:  # pragma: no cover — збіг 1 до 10¹², але перевірити варто
            db.rollback()
    raise HTTPException(500, "Не вдалося створити код")  # pragma: no cover


@router.delete("/me/taste-code", status_code=204)
def delete_code(user: User = Depends(current_user), db: Session = Depends(get_db)):
    user.taste_code = None
    db.commit()
    return Response(status_code=204)


@router.get("/together/members/{code}")
def member(code: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Перевірка коду перед додаванням до компанії: показує лише ім'я."""
    friend = _friend(db, user, code)
    return {"code": _display(friend.taste_code), "display_name": friend.display_name}


class TogetherIn(BaseModel):
    codes: list[str] = Field(min_length=1, max_length=GROUP_MAX_FRIENDS)
    context: str | None = None
    limit: int = Field(12, ge=1, le=24)


@router.post("/together/recommendations")
def together(body: TogetherIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    plan = entitlements(db, user)
    if not plan.group_watch:
        raise HTTPException(402, "Підбір для компанії доступний у Premium")
    if body.context and body.context not in CONTEXT_BY_CODE:
        raise HTTPException(422, "Невідомий контекст")
    friends = {f.id: f for f in (_friend(db, user, c) for c in body.codes)}.values()
    members = [("Ви", load_signals(db, user.id))] + [(f.display_name, load_signals(db, f.id)) for f in friends]
    out = engine.recommend_group(members, context=body.context, limit=body.limit)
    db.add(InteractionEvent(user_id=user.id, event_type="group_session", value=float(len(members)),
                            context=out["applied_context"]))
    db.commit()
    return to_plain(out)
