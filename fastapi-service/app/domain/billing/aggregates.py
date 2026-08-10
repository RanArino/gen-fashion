from dataclasses import dataclass, field
from datetime import datetime, timezone

from app.domain.billing.exceptions import InsufficientCoinBalance
from app.domain.billing.value_objects import (
    CoinAmount,
    TransactionReason,
    validate_ref_id,
)


@dataclass(frozen=True)
class CoinTransaction:
    """One append-only ledger row (MV-1).

    `amount` is signed: positive credits, negative debits. It is signed here
    rather than paired with a direction flag so that a balance is the sum of a
    column, and so that "the ledger disagrees with the cached balance" is a
    question with an arithmetic answer (MV-7).
    """
    ref_id: str
    user_id: str
    amount: int
    reason: TransactionReason
    created_at: datetime = field(
        default_factory=lambda: datetime.now(timezone.utc)
    )

    def __post_init__(self):
        validate_ref_id(self.ref_id)
        if not self.user_id:
            raise ValueError("user_id must not be empty")
        if self.amount == 0:
            raise ValueError("A ledger entry of zero coins records nothing")


@dataclass
class CoinWallet:
    """A user's coin balance, derived from the ledger (MV-1, ADL-041).

    The balance is not independently mutable: the only way to move it is to
    append a transaction. This class holds no persistence concern -- the
    repository decides how rows are stored and how concurrent writers are
    serialized.
    """
    user_id: str
    balance: int = 0

    def credit(self, ref_id: str, amount: CoinAmount, reason: TransactionReason) -> CoinTransaction:
        transaction = CoinTransaction(
            ref_id=ref_id,
            user_id=self.user_id,
            amount=int(amount),
            reason=reason,
        )
        self.balance += transaction.amount
        return transaction

    def debit(self, ref_id: str, amount: CoinAmount, reason: TransactionReason) -> CoinTransaction:
        if int(amount) > self.balance:
            raise InsufficientCoinBalance(
                f"Insufficient coin balance: {self.balance} available, "
                f"{int(amount)} required."
            )
        transaction = CoinTransaction(
            ref_id=ref_id,
            user_id=self.user_id,
            amount=-int(amount),
            reason=reason,
        )
        self.balance += transaction.amount
        return transaction

    @staticmethod
    def balance_from(transactions: list[CoinTransaction]) -> int:
        """Recompute the balance from ledger rows.

        This is what MV-7 means by "the ledger wins": when the cached balance
        and this disagree, this is correct by definition.
        """
        return sum(transaction.amount for transaction in transactions)
