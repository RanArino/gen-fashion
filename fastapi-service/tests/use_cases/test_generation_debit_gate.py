from uuid import uuid4

import pytest

from app.adapters.in_memory_wallet_repo import InMemoryWalletRepository
from app.config import Settings
from app.domain.billing import InsufficientCoinBalance, TransactionReason
from app.domain.styling import (
    ClothingSource,
    StyleSession,
    StyleSessionId,
    StyleSessionState,
    UserPreference,
)
from app.domain.styling.exceptions import DailyGenerationLimitExceeded
from app.use_cases.styling import SelectCandidatesUseCase
from app.use_cases.styling.select_source import AgentRunStartFailed
from tests.use_cases.test_styling_use_cases import (
    FailingAgentRun,
    FakeAgentRun,
    FakeStylingRepo,
)

SETTINGS = Settings(
    max_daily_generations_per_user=5,
    coin_cost_generation=1,
    signup_grant_coins=4,
)


async def proposing_session(repo, user_id="user-123"):
    session_id = uuid4()
    await repo.create(
        StyleSession(
            id=StyleSessionId(session_id),
            user_id=user_id,
            state=StyleSessionState.PROPOSING,
            clothing_source=ClothingSource.SHARED_CLOSET,
            shared_closet_id="adult-01",
            user_preference=UserPreference(gender="female"),
            proposed_candidates=[{"item_id": "item-1", "image_url": "http://item"}],
        )
    )
    return str(session_id)


def use_case(repo, wallet, agent_run=None, settings=SETTINGS):
    return SelectCandidatesUseCase(
        repo, agent_run or FakeAgentRun(), wallet, settings
    )


@pytest.mark.asyncio
async def test_a_new_user_is_granted_four_generations_on_first_charge():
    # ADL-048, issued lazily: there is no server-side signup event, so first
    # use is when the coins appear.
    repo, wallet = FakeStylingRepo(), InMemoryWalletRepository()
    session_id = await proposing_session(repo)

    await use_case(repo, wallet).execute("user-123", session_id, ["item-1"])

    assert await wallet.balance("user-123") == 3
    reasons = [row.reason for row in await wallet.transactions("user-123")]
    assert reasons == [TransactionReason.SIGNUP_GRANT, TransactionReason.GENERATION]


@pytest.mark.asyncio
async def test_an_approved_generation_is_debited_exactly_once():
    repo, wallet = FakeStylingRepo(), InMemoryWalletRepository()
    session_id = await proposing_session(repo)

    await use_case(repo, wallet).execute("user-123", session_id, ["item-1"])

    debits = [row for row in await wallet.transactions("user-123") if row.amount < 0]
    assert len(debits) == 1
    assert debits[0].ref_id == session_id


@pytest.mark.asyncio
async def test_a_session_that_fails_validation_is_never_charged():
    repo, wallet = FakeStylingRepo(), InMemoryWalletRepository()
    session_id = await proposing_session(repo)

    with pytest.raises(ValueError, match="Unknown candidate"):
        await use_case(repo, wallet).execute("user-123", session_id, ["item-nope"])

    # Not merely "balance unchanged": no wallet exists at all, so the grant was
    # not issued either. A refusal must leave no trace.
    assert await wallet.transactions("user-123") == []


@pytest.mark.asyncio
async def test_the_daily_cap_refuses_before_any_coin_is_spent():
    # The two gates are ordered: the cap applies to paid runs too (MV-6), so
    # hitting it must not cost a coin.
    repo, wallet = FakeStylingRepo(), InMemoryWalletRepository()
    repo.completed_today_count = 5
    session_id = await proposing_session(repo)

    with pytest.raises(DailyGenerationLimitExceeded):
        await use_case(repo, wallet).execute("user-123", session_id, ["item-1"])

    assert await wallet.transactions("user-123") == []


@pytest.mark.asyncio
async def test_a_dispatch_failure_leaves_a_debit_a_refund_and_a_net_zero_balance():
    repo, wallet = FakeStylingRepo(), InMemoryWalletRepository()
    session_id = await proposing_session(repo)

    with pytest.raises(AgentRunStartFailed):
        await use_case(repo, wallet, FailingAgentRun()).execute(
            "user-123", session_id, ["item-1"]
        )

    rows = {row.ref_id: row for row in await wallet.transactions("user-123")}
    assert rows[session_id].amount == -1
    assert rows[f"{session_id}:refund"].amount == 1
    assert await wallet.balance("user-123") == 4

    session = await repo.get_by_id("user-123", StyleSessionId(session_id))
    assert session.state == StyleSessionState.ERROR


@pytest.mark.asyncio
async def test_a_refund_failure_does_not_mask_the_dispatch_error():
    # The user needs to be told their session failed. Reporting a billing
    # error instead would name the wrong problem.
    class BrokenWallet(InMemoryWalletRepository):
        async def credit(self, user_id, ref_id, amount, reason):
            if reason is TransactionReason.REFUND:
                raise RuntimeError("ledger unavailable")
            return await super().credit(user_id, ref_id, amount, reason)

    repo, wallet = FakeStylingRepo(), BrokenWallet()
    session_id = await proposing_session(repo)

    with pytest.raises(AgentRunStartFailed):
        await use_case(repo, wallet, FailingAgentRun()).execute(
            "user-123", session_id, ["item-1"]
        )

    # Charged, unrefunded, and findable: a debit with no refund beside it.
    assert await wallet.balance("user-123") == 3


@pytest.mark.asyncio
async def test_a_replayed_request_leaves_exactly_one_debit():
    repo, wallet = FakeStylingRepo(), InMemoryWalletRepository()
    session_id = await proposing_session(repo)

    await use_case(repo, wallet).execute("user-123", session_id, ["item-1"])
    # The session leaves PROPOSING, so the state machine refuses a true replay
    # before the gate is reached. Charging the same ref_id directly is what
    # proves the *ledger* is what makes the charge single -- if the state
    # machine were the only thing preventing a double charge, a retry that
    # raced the state write would charge twice.
    await wallet.debit("user-123", session_id, 1, TransactionReason.GENERATION)

    debits = [row for row in await wallet.transactions("user-123") if row.amount < 0]
    assert len(debits) == 1
    assert await wallet.balance("user-123") == 3


@pytest.mark.asyncio
async def test_a_user_with_no_coins_is_refused_with_insufficient_balance():
    repo, wallet = FakeStylingRepo(), InMemoryWalletRepository()
    settings = Settings(
        max_daily_generations_per_user=5,
        coin_cost_generation=1,
        signup_grant_coins=0,
    )
    session_id = await proposing_session(repo)

    with pytest.raises(InsufficientCoinBalance):
        await use_case(repo, wallet, settings=settings).execute(
            "user-123", session_id, ["item-1"]
        )

    session = await repo.get_by_id("user-123", StyleSessionId(session_id))
    assert session.state == StyleSessionState.PROPOSING


@pytest.mark.asyncio
async def test_the_generation_is_not_dispatched_when_the_charge_is_refused():
    # The point of the gate: no coins, no expensive work.
    repo, wallet = FakeStylingRepo(), InMemoryWalletRepository()
    settings = Settings(
        max_daily_generations_per_user=5,
        coin_cost_generation=1,
        signup_grant_coins=0,
    )
    agent_run = FakeAgentRun()
    session_id = await proposing_session(repo)

    with pytest.raises(InsufficientCoinBalance):
        await use_case(repo, wallet, agent_run, settings).execute(
            "user-123", session_id, ["item-1"]
        )

    assert agent_run.requests == []


@pytest.mark.asyncio
async def test_a_zero_priced_generation_writes_no_debit():
    # Guards the config path. coin_cost_generation = 0 must mean free, not a
    # zero-amount ledger row, which the domain rejects outright.
    repo, wallet = FakeStylingRepo(), InMemoryWalletRepository()
    settings = Settings(
        max_daily_generations_per_user=5,
        coin_cost_generation=0,
        signup_grant_coins=4,
    )
    session_id = await proposing_session(repo)

    await use_case(repo, wallet, settings=settings).execute(
        "user-123", session_id, ["item-1"]
    )

    assert [row.amount for row in await wallet.transactions("user-123")] == [4]


@pytest.mark.asyncio
async def test_the_grant_is_issued_once_across_separate_sessions():
    repo, wallet = FakeStylingRepo(), InMemoryWalletRepository()

    for _ in range(3):
        session_id = await proposing_session(repo)
        await use_case(repo, wallet).execute("user-123", session_id, ["item-1"])

    grants = [
        row
        for row in await wallet.transactions("user-123")
        if row.reason is TransactionReason.SIGNUP_GRANT
    ]
    assert len(grants) == 1
    assert await wallet.balance("user-123") == 1


@pytest.mark.asyncio
async def test_wallets_do_not_leak_between_users():
    repo, wallet = FakeStylingRepo(), InMemoryWalletRepository()
    alice = await proposing_session(repo, "alice")
    bob = await proposing_session(repo, "bob")

    await use_case(repo, wallet).execute("alice", alice, ["item-1"])
    await use_case(repo, wallet).execute("bob", bob, ["item-1"])

    assert await wallet.balance("alice") == 3
    assert await wallet.balance("bob") == 3
