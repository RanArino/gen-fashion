import asyncio

from app.domain.billing import (
    CoinAmount,
    CoinTransaction,
    CoinWallet,
    TransactionReason,
    validate_ref_id,
)
from app.ports import WalletRepositoryPort


class InMemoryWalletRepository(WalletRepositoryPort):
    """Non-cloud wallet, for tests and for running without Firestore.

    Mirrors `local_task_queue.py` and `image_generation_stub.py`, which already
    give this service a runnable implementation of a port without the cloud
    dependency.

    The lock is not decoration. `credit` and `debit` are read-modify-write over
    shared state, and the concurrency guarantee this port promises has to hold
    here too, or every test that uses this adapter proves something weaker than
    what production does.
    """

    def __init__(self) -> None:
        self._ledger: dict[str, dict[str, CoinTransaction]] = {}
        self._lock = asyncio.Lock()

    def _rows(self, user_id: str) -> dict[str, CoinTransaction]:
        return self._ledger.setdefault(user_id, {})

    def _wallet(self, user_id: str) -> CoinWallet:
        rows = list(self._rows(user_id).values())
        return CoinWallet(user_id=user_id, balance=CoinWallet.balance_from(rows))

    async def credit(
        self, user_id: str, ref_id: str, amount: int, reason: TransactionReason
    ) -> CoinTransaction:
        validate_ref_id(ref_id)
        async with self._lock:
            rows = self._rows(user_id)
            if ref_id in rows:
                return rows[ref_id]
            transaction = self._wallet(user_id).credit(
                ref_id, CoinAmount(amount), reason
            )
            rows[ref_id] = transaction
            return transaction

    async def debit(
        self, user_id: str, ref_id: str, amount: int, reason: TransactionReason
    ) -> CoinTransaction:
        validate_ref_id(ref_id)
        async with self._lock:
            rows = self._rows(user_id)
            if ref_id in rows:
                return rows[ref_id]
            transaction = self._wallet(user_id).debit(
                ref_id, CoinAmount(amount), reason
            )
            rows[ref_id] = transaction
            return transaction

    async def balance(self, user_id: str) -> int:
        async with self._lock:
            return self._wallet(user_id).balance

    async def ensure_signup_grant(self, user_id: str, amount: int) -> None:
        if amount <= 0:
            return
        await self.credit(
            user_id, f"signup:{user_id}", amount, TransactionReason.SIGNUP_GRANT
        )

    async def transactions(self, user_id: str) -> list[CoinTransaction]:
        async with self._lock:
            return sorted(
                self._rows(user_id).values(), key=lambda row: row.created_at
            )
