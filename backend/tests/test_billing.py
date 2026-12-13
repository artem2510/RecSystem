"""Монетизація: модульні тести з mock-сесією БД та інтеграційні сценарії оплати."""
from datetime import datetime, timedelta
from unittest.mock import MagicMock

import pytest

from app.models import Payment, Subscription, User
from app.services import billing
from app.services.billing import PLANS, BillingError, PaymentEvent
from tests.conftest import API, needs_data

NOW = datetime(2026, 12, 1, 12)
MONTH = PLANS["premium_month"]


class StubProvider:
    """Stub провайдера: повертає наперед задану подію без перевірки підпису."""
    name = "stub"

    def __init__(self, event: PaymentEvent):
        self.event = event

    def checkout_url(self, payment):
        return "https://pay.example/" + payment.id

    def parse_webhook(self, body, signature):
        return self.event


def pending_payment() -> Payment:
    return Payment(id="p1", user_id=5, plan_code=MONTH.code, amount=MONTH.price, provider="stub", status="pending")


# ---------------------------------------------------------------- модульні тести (mock)

def test_extend_starts_new_subscription():
    db = MagicMock()
    db.get.return_value = None
    sub = billing.extend_subscription(db, 5, MONTH, now=NOW)
    db.add.assert_called_once_with(sub)
    assert sub.current_period_end == NOW + timedelta(days=30)


def test_extend_adds_to_active_period():
    end = NOW + timedelta(days=10)
    db = MagicMock()
    db.get.return_value = Subscription(user_id=5, plan_code=MONTH.code, started_at=NOW, current_period_end=end)
    assert billing.extend_subscription(db, 5, MONTH, now=NOW).current_period_end == end + timedelta(days=30)


def test_extend_restarts_expired_period():
    db = MagicMock()
    db.get.return_value = Subscription(user_id=5, plan_code=MONTH.code, started_at=NOW - timedelta(days=90),
                                       current_period_end=NOW - timedelta(days=60))
    sub = billing.extend_subscription(db, 5, MONTH, now=NOW)
    assert sub.started_at == NOW and sub.current_period_end == NOW + timedelta(days=30)


def test_webhook_is_idempotent():
    payment, db = pending_payment(), MagicMock()
    db.scalar.return_value, db.get.return_value = payment, None
    provider = StubProvider(PaymentEvent("p1", MONTH.price, True))
    assert billing.apply_webhook(db, provider, b"", "").status == "paid"
    assert billing.apply_webhook(db, provider, b"", "").status == "paid"
    db.add.assert_called_once()     # підписку створено лише один раз
    db.commit.assert_called_once()


def test_failed_payment_gives_no_subscription():
    payment, db = pending_payment(), MagicMock()
    db.scalar.return_value = payment
    billing.apply_webhook(db, StubProvider(PaymentEvent("p1", MONTH.price, False)), b"", "")
    assert payment.status == "failed"
    db.add.assert_not_called()


@pytest.mark.parametrize("found, amount", [(False, MONTH.price), (True, 1)])
def test_webhook_rejects_unknown_payment_and_wrong_amount(found, amount):
    db = MagicMock()
    db.scalar.return_value = pending_payment() if found else None
    with pytest.raises(BillingError):
        billing.apply_webhook(db, StubProvider(PaymentEvent("p1", amount, True)), b"", "")
    db.commit.assert_not_called()


def test_sandbox_signature_is_verified():
    provider = billing.SandboxProvider()
    body, signature = provider.issue_webhook(pending_payment())
    assert provider.parse_webhook(body, signature).payment_id == "p1"
    with pytest.raises(BillingError):
        provider.parse_webhook(body.replace(b"true", b"false"), signature)
    broken = b"not json"
    with pytest.raises(BillingError):
        provider.parse_webhook(broken, provider._sign(broken))


def test_entitlements_by_role_and_subscription():
    db = MagicMock()
    db.get.return_value = None
    assert billing.entitlements(db, User(id=1, role="user")) is billing.FREE
    assert billing.entitlements(db, User(id=1, role="admin")) is billing.PREMIUM
    db.get.return_value = Subscription(user_id=1, plan_code=MONTH.code, current_period_end=datetime(2000, 1, 1))
    assert billing.entitlements(db, User(id=1, role="user")) is billing.FREE


def test_disabled_provider(monkeypatch):
    monkeypatch.setattr(billing.settings, "PAYMENT_PROVIDER", "none")
    with pytest.raises(BillingError):
        billing.create_payment(MagicMock(), User(id=1), MONTH.code)


# ---------------------------------------------------------------- інтеграційні тести

@needs_data
def test_purchase_and_cancel_flow(client, new_user):
    _, headers = new_user
    assert client.get(f"{API}/recommendations", params={"limit": 30}, headers=headers).status_code == 402
    assert client.get(f"{API}/recommendations", params={"diversity": 0.4}, headers=headers).status_code == 402
    assert client.post(f"{API}/me/subscription/cancel", headers=headers).status_code == 400

    r = client.post(f"{API}/me/subscription/checkout", json={"plan_code": "premium_month"}, headers=headers)
    assert r.status_code == 201 and r.json()["payment"]["status"] == "pending"
    pid = r.json()["payment"]["id"]
    assert client.get(f"{API}/auth/me", headers=headers).json()["premium"] is False  # ще не оплачено
    paid = client.post(f"{API}/me/payments/{pid}/sandbox-confirm", headers=headers).json()
    assert paid["status"] == "paid" and paid["sandbox"] is True

    ok = client.get(f"{API}/recommendations", params={"limit": 30, "diversity": 0.4}, headers=headers)
    assert ok.status_code == 200 and len(ok.json()["items"]) == 30
    assert client.post(f"{API}/me/subscription/cancel", headers=headers).status_code == 200
    state = client.get(f"{API}/me/subscription", headers=headers).json()
    assert state["entitlements"]["premium"] and state["subscription"]["auto_renew"] is False


@needs_data
def test_payments_are_private_and_webhook_needs_signature(client, new_user, demo_headers):
    _, headers = new_user
    pid = client.post(f"{API}/me/subscription/checkout", json={"plan_code": "premium_year"},
                      headers=headers).json()["payment"]["id"]
    assert client.get(f"{API}/me/payments/{pid}", headers=demo_headers).status_code == 404
    assert client.post(f"{API}/me/payments/{pid}/sandbox-confirm", headers=demo_headers).status_code == 404
    forged = client.post(f"{API}/billing/webhook", content=b'{"payment_id": "x", "amount": 1, "success": true}',
                         headers={"X-Signature": "00"})
    assert forged.status_code == 400
    assert client.get(f"{API}/me/payments/{pid}", headers=headers).json()["status"] == "pending"
    bad = client.post(f"{API}/me/subscription/checkout", json={"plan_code": "nope"}, headers=headers)
    assert bad.status_code == 400


@needs_data
def test_daily_mood_query_limit(client, new_user):
    _, headers = new_user

    def ask(text):
        params = {"query": text, "limit": 4, "log": False}  # вимкнений журнал не обходить ліміт
        return client.get(f"{API}/recommendations", params=params, headers=headers).status_code

    phrases = [f"хочу щось веселе {i}" for i in range(billing.FREE.mood_queries_per_day)]
    assert [ask(p) for p in phrases] == [200] * len(phrases)
    assert ask("ще один настрій") == 402
    assert ask(phrases[0]) == 200  # повтор уже використаного запиту не блокується
    assert client.get(f"{API}/recommendations", params={"context": "relax"}, headers=headers).status_code == 200
