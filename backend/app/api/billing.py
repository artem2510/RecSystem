"""Тарифи, підписка та платежі (FR-10, FR-15, FR-16)."""
from dataclasses import asdict

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.core.config import settings
from app.core.database import get_db
from app.models import Payment, User
from app.services import billing

router = APIRouter(tags=["Підписка"])


class CheckoutIn(BaseModel):
    plan_code: str


def _payment_out(p: Payment) -> dict:
    plan = billing.PLANS[p.plan_code]
    return {"id": p.id, "plan_code": p.plan_code, "plan_name": plan.name, "amount": p.amount / 100,
            "currency": p.currency, "status": p.status, "sandbox": p.provider == "sandbox",
            "created_at": p.created_at.isoformat(), "paid_at": p.paid_at.isoformat() if p.paid_at else None}


def _own_payment(db: Session, user: User, payment_id: str) -> Payment:
    payment = db.get(Payment, payment_id)
    if payment is None or payment.user_id != user.id:
        raise HTTPException(404, "Платіж не знайдено")
    return payment


@router.get("/plans")
def plans():
    return {"free": asdict(billing.FREE), "premium": asdict(billing.PREMIUM),
            "plans": [{"code": p.code, "name": p.name, "price": p.price / 100, "currency": "UAH", "days": p.days}
                      for p in billing.PLANS.values()],
            "trial_days": billing.TRIAL.days, "group_max_members": billing.GROUP_MAX_FRIENDS + 1,
            "available": settings.PAYMENT_PROVIDER != "none", "sandbox": settings.PAYMENT_PROVIDER == "sandbox"}


@router.get("/me/subscription")
def my_subscription(user: User = Depends(current_user), db: Session = Depends(get_db)):
    ent, sub = billing.entitlements(db, user), billing.active_subscription(db, user)
    payments = db.scalars(select(Payment).where(Payment.user_id == user.id).order_by(Payment.created_at.desc())).all()
    return {"entitlements": asdict(ent), "mood_queries_used": len(billing.mood_queries_today(db, user)),
            "subscription": {"plan_code": sub.plan_code, "plan_name": billing.plan_name(sub.plan_code),
                             "trial": sub.plan_code == billing.TRIAL.code,
                             "current_period_end": sub.current_period_end.isoformat(),
                             "auto_renew": sub.auto_renew} if sub else None,
            "trial_available": billing.trial_available(db, user),
            "payments": [_payment_out(p) for p in payments]}


@router.post("/me/subscription/checkout", status_code=201)
def checkout(body: CheckoutIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    payment, url = billing.create_payment(db, user, body.plan_code)
    return {"payment": _payment_out(payment), "checkout_url": url}


@router.post("/me/subscription/trial", status_code=201)
def trial(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Пробний Premium на сім днів: один раз, без оплати й автопродовження."""
    sub = billing.start_trial(db, user)
    return {"plan_code": sub.plan_code, "current_period_end": sub.current_period_end.isoformat()}


@router.post("/me/subscription/cancel")
def cancel(user: User = Depends(current_user), db: Session = Depends(get_db)):
    billing.cancel_subscription(db, user)
    return {"status": "success"}


@router.get("/me/payments/{payment_id}")
def payment_status(payment_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _payment_out(_own_payment(db, user, payment_id))


@router.post("/me/payments/{payment_id}/sandbox-confirm")
def sandbox_confirm(payment_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Імітація успішної оплати: тестовий провайдер надсилає сповіщення тим самим шляхом, що й справжній."""
    payment = _own_payment(db, user, payment_id)
    provider = billing.get_provider()
    return _payment_out(billing.apply_webhook(db, provider, *provider.issue_webhook(payment)))


@router.post("/billing/webhook")
async def webhook(request: Request, x_signature: str = Header(""), db: Session = Depends(get_db)):
    """Сповіщення платіжного провайдера; автентичність засвідчує HMAC-підпис."""
    payment = billing.apply_webhook(db, billing.get_provider(), await request.body(), x_signature)
    return {"status": payment.status}
