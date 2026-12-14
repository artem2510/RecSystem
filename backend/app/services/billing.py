"""Монетизація: тарифи, права доступу, підписки та платежі.

Модель freemium. Тариф визначає ``Entitlements`` — обмеження, які перевіряє сервер.
Платіжний провайдер прихований за інтерфейсом ``PaymentProvider``: у роботі є лише
``SandboxProvider`` (тестова оплата, реальні кошти не списуються). Щоб приймати
справжні платежі, достатньо реалізувати цей інтерфейс для обраного банку чи сервісу.

Життєвий цикл платежу: checkout → pending → підписане сповіщення провайдера →
paid + продовження підписки (в одній транзакції, повторне сповіщення ні на що не впливає).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from typing import Protocol

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import ROLE_ADMIN, Payment, RecommendationLog, Subscription, User, utcnow


@dataclass(frozen=True)
class Plan:
    code: str
    name: str
    price: int  # копійки
    days: int


@dataclass(frozen=True)
class Entitlements:
    premium: bool
    max_items: int
    mood_queries_per_day: int | None  # None — без обмежень
    diversity_control: bool
    group_watch: bool  # «Разом»: підбір для компанії до GROUP_MAX_FRIENDS + 1 людей
    discovery: bool  # «Відкриття»: маловідомі фільми під смак користувача


PLANS = {p.code: p for p in (Plan("premium_month", "Premium на місяць", 9900, 30),
                             Plan("premium_year", "Premium на рік", 89000, 365))}
# Пробний період: один раз на користувача, без оплати й без автопродовження
TRIAL = Plan("trial", "Пробний Premium", 0, 7)
FREE = Entitlements(premium=False, max_items=12, mood_queries_per_day=5, diversity_control=False,
                    group_watch=False, discovery=False)
PREMIUM = Entitlements(premium=True, max_items=50, mood_queries_per_day=None, diversity_control=True,
                       group_watch=True, discovery=True)
GROUP_MAX_FRIENDS = 3


def plan_name(code: str) -> str:
    return TRIAL.name if code == TRIAL.code else PLANS[code].name


class BillingError(Exception):
    """Операцію з платежем або підпискою виконати неможливо."""


# ---------------------------------------------------------------- права доступу

def active_subscription(db: Session, user: User) -> Subscription | None:
    sub = db.get(Subscription, user.id)
    return sub if sub and sub.current_period_end > utcnow() else None


def entitlements(db: Session, user: User) -> Entitlements:
    return PREMIUM if user.role == ROLE_ADMIN or active_subscription(db, user) else FREE


def mood_queries_today(db: Session, user: User) -> set[str]:
    """Різні описи настрою, використані сьогодні (повтор того самого запиту ліміт не зменшує)."""
    midnight = utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    return set(db.scalars(select(RecommendationLog.query_text).distinct().where(
        RecommendationLog.user_id == user.id, RecommendationLog.query_text.is_not(None),
        RecommendationLog.created_at >= midnight)))


# ---------------------------------------------------------------- провайдери

@dataclass(frozen=True)
class PaymentEvent:
    payment_id: str
    amount: int
    success: bool


class PaymentProvider(Protocol):
    name: str

    def checkout_url(self, payment: Payment) -> str: ...

    def parse_webhook(self, body: bytes, signature: str) -> PaymentEvent: ...


class SandboxProvider:
    """Тестовий провайдер: сам формує підписані сповіщення, як це робив би справжній сервіс."""
    name = "sandbox"

    def checkout_url(self, payment: Payment) -> str:
        return f"/checkout/{payment.id}"

    @staticmethod
    def _sign(body: bytes) -> str:
        return hmac.new(b"sandbox:" + settings.SECRET_KEY.encode(), body, hashlib.sha256).hexdigest()

    def issue_webhook(self, payment: Payment, success: bool = True) -> tuple[bytes, str]:
        body = json.dumps(asdict(PaymentEvent(payment.id, payment.amount, success))).encode()
        return body, self._sign(body)

    def parse_webhook(self, body: bytes, signature: str) -> PaymentEvent:
        if not hmac.compare_digest(self._sign(body).encode(), signature.encode()):
            raise BillingError("Недійсний підпис сповіщення")
        try:
            return PaymentEvent(**json.loads(body))
        except (TypeError, ValueError) as e:
            raise BillingError("Некоректне сповіщення") from e


def get_provider() -> SandboxProvider:
    if settings.PAYMENT_PROVIDER == "none":
        raise BillingError("Оформлення підписок тимчасово вимкнено")
    return SandboxProvider()


# ---------------------------------------------------------------- платежі та підписки

def create_payment(db: Session, user: User, plan_code: str) -> tuple[Payment, str]:
    plan = PLANS.get(plan_code)
    if plan is None:
        raise BillingError("Невідомий тариф")
    provider = get_provider()
    payment = Payment(id=str(uuid.uuid4()), user_id=user.id, plan_code=plan.code, amount=plan.price,
                      provider=provider.name)
    db.add(payment)
    db.commit()
    return payment, provider.checkout_url(payment)


def apply_webhook(db: Session, provider: PaymentProvider, body: bytes, signature: str) -> Payment:
    """Обробляє сповіщення провайдера ідемпотентно: підписка продовжується рівно один раз."""
    event = provider.parse_webhook(body, signature)
    payment = db.scalar(select(Payment).where(Payment.id == event.payment_id).with_for_update())
    if payment is None:
        raise BillingError("Платіж не знайдено")
    if payment.amount != event.amount:
        raise BillingError("Сума сповіщення не збігається із сумою платежу")
    if payment.status != "pending":
        return payment
    payment.status = "paid" if event.success else "failed"
    if event.success:
        payment.paid_at = utcnow()
        extend_subscription(db, payment.user_id, PLANS[payment.plan_code])
    db.commit()
    return payment


def extend_subscription(db: Session, user_id: int, plan: Plan, now: datetime | None = None) -> Subscription:
    """Додає період тарифу до кінця чинної підписки або до поточного моменту."""
    now = now or utcnow()
    sub = db.get(Subscription, user_id)
    if sub is None:
        sub = Subscription(user_id=user_id, plan_code=plan.code, started_at=now, current_period_end=now)
        db.add(sub)
    elif sub.current_period_end <= now:
        sub.started_at = sub.current_period_end = now
    sub.plan_code, sub.auto_renew = plan.code, True
    sub.current_period_end += timedelta(days=plan.days)
    return sub


def trial_available(db: Session, user: User) -> bool:
    """Пробний період доступний тому, хто ще не мав жодної підписки й не платив."""
    if user.role == ROLE_ADMIN or db.get(Subscription, user.id) is not None:
        return False
    return db.scalar(select(func.count()).select_from(Payment).where(
        Payment.user_id == user.id, Payment.status == "paid")) == 0


def start_trial(db: Session, user: User) -> Subscription:
    if not trial_available(db, user):
        raise BillingError("Пробний період можна активувати лише один раз")
    now = utcnow()
    sub = Subscription(user_id=user.id, plan_code=TRIAL.code, started_at=now,
                       current_period_end=now + timedelta(days=TRIAL.days), auto_renew=False)
    db.add(sub)
    db.commit()
    return sub


def cancel_subscription(db: Session, user: User) -> Subscription:
    """Вимикає автопродовження; доступ зберігається до кінця оплаченого періоду."""
    sub = active_subscription(db, user)
    if sub is None:
        raise BillingError("Активної підписки немає")
    sub.auto_renew = False
    db.commit()
    return sub


def revenue_metrics(db: Session, now: datetime | None = None) -> dict:
    """MRR, конверсія та виручка — показники для адміністратора."""
    now = now or utcnow()
    active = db.scalars(select(Subscription).where(Subscription.current_period_end > now)).all()
    subs = [s for s in active if s.plan_code in PLANS]
    users = db.scalar(select(func.count()).select_from(User).where(User.is_community.is_(False))) or 0
    mrr = sum(PLANS[s.plan_code].price / PLANS[s.plan_code].days * 30 for s in subs if s.auto_renew)
    paid = select(func.coalesce(func.sum(Payment.amount), 0)).where(Payment.status == "paid")
    return {"active_subscriptions": len(subs), "active_trials": len(active) - len(subs),
            "conversion": len(subs) / users if users else 0.0,
            "mrr": round(mrr / 100, 2), "revenue_total": db.scalar(paid) / 100,
            "revenue_30d": db.scalar(paid.where(Payment.paid_at >= now - timedelta(days=30))) / 100,
            "sandbox": settings.PAYMENT_PROVIDER == "sandbox"}
