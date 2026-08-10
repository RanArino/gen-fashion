import asyncio

import pytest

from app.adapters.in_memory_wallet_repo import InMemoryWalletRepository
from app.domain.billing import (
    CoinWallet,
    InsufficientCoinBalance,
    TransactionReason,
)


@pytest.fixture
def repo():
    return InMemoryWalletRepository()


@pytest.mark.asyncio
async def test_unknown_user_has_zero_balance(repo):
    assert await repo.balance("nobody") == 0


@pytest.mark.asyncio
async def test_credit_then_debit_moves_the_balance(repo):
    await repo.credit("u", "signup:u", 4, TransactionReason.SIGNUP_GRANT)
    await repo.debit("u", "session-a", 1, TransactionReason.GENERATION)
    assert await repo.balance("u") == 3


@pytest.mark.asyncio
async def test_replaying_a_debit_returns_the_original_and_charges_once(repo):
    await repo.credit("u", "signup:u", 4, TransactionReason.SIGNUP_GRANT)
    first = await repo.debit("u", "session-a", 1, TransactionReason.GENERATION)
    second = await repo.debit("u", "session-a", 1, TransactionReason.GENERATION)

    assert second == first
    assert await repo.balance("u") == 3
    assert len(await repo.transactions("u")) == 2  # grant + one debit


@pytest.mark.asyncio
async def test_replaying_a_debit_succeeds_even_when_the_balance_could_not_afford_it(repo):
    # The charge already happened; refusing the replay would turn a retry into
    # a 402 for a generation the user has, in fact, already paid for.
    await repo.credit("u", "signup:u", 1, TransactionReason.SIGNUP_GRANT)
    await repo.debit("u", "session-a", 1, TransactionReason.GENERATION)
    assert await repo.balance("u") == 0

    replay = await repo.debit("u", "session-a", 1, TransactionReason.GENERATION)
    assert replay.amount == -1
    assert await repo.balance("u") == 0


@pytest.mark.asyncio
async def test_debit_below_zero_raises_and_writes_nothing(repo):
    await repo.credit("u", "signup:u", 1, TransactionReason.SIGNUP_GRANT)
    with pytest.raises(InsufficientCoinBalance):
        await repo.debit("u", "session-a", 2, TransactionReason.GENERATION)

    assert await repo.balance("u") == 1
    assert [row.ref_id for row in await repo.transactions("u")] == ["signup:u"]


@pytest.mark.asyncio
async def test_concurrent_debits_never_drive_the_balance_negative(repo):
    await repo.credit("u", "signup:u", 4, TransactionReason.SIGNUP_GRANT)

    async def spend(index: int):
        try:
            await repo.debit("u", f"session-{index}", 1, TransactionReason.GENERATION)
            return True
        except InsufficientCoinBalance:
            return False

    # Ten concurrent debits of one coin each against a balance of four.
    outcomes = await asyncio.gather(*(spend(i) for i in range(10)))

    assert sum(outcomes) == 4
    assert await repo.balance("u") == 0


@pytest.mark.asyncio
async def test_concurrent_replays_of_one_ref_id_charge_exactly_once(repo):
    # The real shape of the MV-4 risk: two in-flight requests for one session.
    await repo.credit("u", "signup:u", 4, TransactionReason.SIGNUP_GRANT)

    await asyncio.gather(
        *(
            repo.debit("u", "session-a", 1, TransactionReason.GENERATION)
            for _ in range(5)
        )
    )

    assert await repo.balance("u") == 3
    debits = [row for row in await repo.transactions("u") if row.amount < 0]
    assert len(debits) == 1


@pytest.mark.asyncio
async def test_signup_grant_is_issued_once_however_often_it_is_ensured(repo):
    await repo.ensure_signup_grant("u", 4)
    await repo.ensure_signup_grant("u", 4)
    await repo.ensure_signup_grant("u", 4)

    assert await repo.balance("u") == 4
    assert [row.ref_id for row in await repo.transactions("u")] == ["signup:u"]


@pytest.mark.asyncio
async def test_a_zero_sized_signup_grant_writes_no_ledger_row(repo):
    # Guards the config path: signup_grant_coins = 0 must mean "no grant",
    # not a zero-amount ledger row, which the domain rejects outright.
    await repo.ensure_signup_grant("u", 0)
    assert await repo.transactions("u") == []


@pytest.mark.asyncio
async def test_the_ledger_is_the_authority_on_the_balance(repo):
    # MV-7. Recomputing from the rows must agree with the reported balance;
    # this is the assertion that fails first if a write path ever moves one
    # without the other.
    await repo.credit("u", "signup:u", 4, TransactionReason.SIGNUP_GRANT)
    await repo.debit("u", "session-a", 1, TransactionReason.GENERATION)
    await repo.credit("u", "session-a:refund", 1, TransactionReason.REFUND)
    await repo.debit("u", "session-b", 1, TransactionReason.GENERATION)

    assert CoinWallet.balance_from(await repo.transactions("u")) == await repo.balance("u")
    assert await repo.balance("u") == 3


@pytest.mark.asyncio
async def test_wallets_are_isolated_per_user(repo):
    await repo.credit("alice", "signup:alice", 4, TransactionReason.SIGNUP_GRANT)
    assert await repo.balance("bob") == 0
