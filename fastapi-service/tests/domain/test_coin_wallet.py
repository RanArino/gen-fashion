import pytest

from app.domain.billing import (
    CoinAmount,
    CoinTransaction,
    CoinWallet,
    InsufficientCoinBalance,
    TransactionReason,
    validate_ref_id,
)


def test_coin_amount_rejects_negative():
    with pytest.raises(ValueError, match="cannot be negative"):
        CoinAmount(-1)


def test_coin_amount_rejects_non_integer():
    with pytest.raises(ValueError, match="whole number"):
        CoinAmount(1.5)


def test_coin_amount_rejects_bool():
    # bool is a subclass of int in Python, so True would otherwise sail
    # through as "1 coin" and hide a caller passing a flag by mistake.
    with pytest.raises(ValueError, match="whole number"):
        CoinAmount(True)


def test_coin_amount_allows_zero():
    # A zero-coin *price* is legitimate -- analysis and metadata operations are
    # priced at zero in this milestone. What is rejected is a zero-coin ledger
    # entry, which is asserted separately below.
    assert int(CoinAmount(0)) == 0


def test_credit_increases_balance_and_records_positive_amount():
    wallet = CoinWallet(user_id="user-1")
    transaction = wallet.credit(
        "signup:user-1", CoinAmount(4), TransactionReason.SIGNUP_GRANT
    )
    assert wallet.balance == 4
    assert transaction.amount == 4
    assert transaction.reason is TransactionReason.SIGNUP_GRANT


def test_debit_decreases_balance_and_records_negative_amount():
    wallet = CoinWallet(user_id="user-1", balance=4)
    transaction = wallet.debit(
        "session-abc", CoinAmount(1), TransactionReason.GENERATION
    )
    assert wallet.balance == 3
    assert transaction.amount == -1


def test_debit_below_zero_raises_and_leaves_balance_untouched():
    wallet = CoinWallet(user_id="user-1", balance=0)
    with pytest.raises(InsufficientCoinBalance):
        wallet.debit("session-abc", CoinAmount(1), TransactionReason.GENERATION)
    assert wallet.balance == 0


def test_debit_of_exactly_the_balance_is_allowed():
    # The boundary matters: refusing a debit that lands on zero would strand
    # the last coin, and a user who cannot spend their last coin will read that
    # as a bug rather than as a limit.
    wallet = CoinWallet(user_id="user-1", balance=1)
    wallet.debit("session-abc", CoinAmount(1), TransactionReason.GENERATION)
    assert wallet.balance == 0


def test_zero_amount_ledger_entry_is_rejected():
    with pytest.raises(ValueError, match="records nothing"):
        CoinTransaction(
            ref_id="noop",
            user_id="user-1",
            amount=0,
            reason=TransactionReason.GENERATION,
        )


def test_balance_from_ledger_sums_signed_amounts():
    rows = [
        CoinTransaction("signup:user-1", "user-1", 4, TransactionReason.SIGNUP_GRANT),
        CoinTransaction("session-a", "user-1", -1, TransactionReason.GENERATION),
        CoinTransaction("session-a:refund", "user-1", 1, TransactionReason.REFUND),
        CoinTransaction("session-b", "user-1", -1, TransactionReason.GENERATION),
    ]
    assert CoinWallet.balance_from(rows) == 3


def test_a_debit_and_its_compensating_credit_net_to_zero():
    # MV-4's dispatch-failure guarantee, stated at the domain level.
    wallet = CoinWallet(user_id="user-1", balance=4)
    wallet.debit("session-a", CoinAmount(1), TransactionReason.GENERATION)
    wallet.credit("session-a:refund", CoinAmount(1), TransactionReason.REFUND)
    assert wallet.balance == 4


@pytest.mark.parametrize("ref_id", ["session-abc", "session-abc:refund", "signup:user-1"])
def test_the_ref_id_shapes_this_milestone_uses_are_legal(ref_id):
    assert validate_ref_id(ref_id) == ref_id


@pytest.mark.parametrize("ref_id", ["", "a/b", ".", ".."])
def test_ref_ids_illegal_as_firestore_document_ids_are_rejected(ref_id):
    with pytest.raises(ValueError):
        validate_ref_id(ref_id)


def test_ref_id_over_the_firestore_size_cap_is_rejected():
    with pytest.raises(ValueError, match="1500 bytes"):
        validate_ref_id("x" * 1501)
