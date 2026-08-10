import pytest
from fastapi.testclient import TestClient

from app.adapters.in_memory_wallet_repo import InMemoryWalletRepository
from app.auth import verify_firebase_token
from app.config import Settings
from app.dependencies import get_wallet_balance_use_case
from app.domain.billing import TransactionReason
from app.main import app
from app.use_cases.billing.get_wallet_balance import GetWalletBalanceUseCase


def reset_overrides():
    app.dependency_overrides = {}


def override(wallet, signup_grant_coins=4):
    app.dependency_overrides[verify_firebase_token] = lambda: "user-123"
    app.dependency_overrides[get_wallet_balance_use_case] = lambda: (
        GetWalletBalanceUseCase(
            wallet, Settings(signup_grant_coins=signup_grant_coins)
        )
    )


def test_a_brand_new_user_sees_the_signup_grant_not_zero():
    # If the balance read did not issue the grant, a new user would be shown 0
    # and only find out they had four by attempting a generation.
    reset_overrides()
    override(InMemoryWalletRepository())

    response = TestClient(app).get("/wallet")

    assert response.status_code == 200
    assert response.json() == {"balance": 4}
    reset_overrides()


def test_reading_the_balance_twice_does_not_grant_twice():
    reset_overrides()
    wallet = InMemoryWalletRepository()
    override(wallet)
    client = TestClient(app)

    assert client.get("/wallet").json() == {"balance": 4}
    assert client.get("/wallet").json() == {"balance": 4}
    reset_overrides()


@pytest.mark.asyncio
async def test_the_balance_reflects_spending():
    wallet = InMemoryWalletRepository()
    await wallet.ensure_signup_grant("user-123", 4)
    await wallet.debit("user-123", "session-a", 1, TransactionReason.GENERATION)

    reset_overrides()
    override(wallet)
    assert TestClient(app).get("/wallet").json() == {"balance": 3}
    reset_overrides()


def test_the_wallet_requires_authentication():
    reset_overrides()
    response = TestClient(app).get("/wallet")
    assert response.status_code == 401
    reset_overrides()
