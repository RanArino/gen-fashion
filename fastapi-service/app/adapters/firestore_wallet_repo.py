from datetime import datetime, timezone

from google.cloud import firestore

from app.config import get_settings
from app.domain.billing import (
    CoinAmount,
    CoinTransaction,
    CoinWallet,
    InsufficientCoinBalance,
    TransactionReason,
    validate_ref_id,
)
from app.ports import WalletRepositoryPort


class FirestoreWalletRepository(WalletRepositoryPort):
    """Firestore adapter for the coin ledger (MV-1, MV-2, MV-7).

    Layout:

        wallets/{user_id}                        cached balance (derived)
        wallets/{user_id}/transactions/{ref_id}  one append-only ledger row

    Two properties carry the design.

    The ledger row's document ID *is* the `ref_id`. Idempotency is therefore a
    property of the storage layer -- a second write under the same key finds
    the document already there -- rather than of a read-then-write check in
    application code, which would race between two concurrent requests for the
    same session.

    The cached balance on the wallet document is derived state, maintained only
    inside the same transaction that appends a row. Nothing outside this class
    may write it. When it disagrees with the ledger, the ledger is correct by
    definition (ADL-041); `recomputed_balance` is how that is settled.
    """

    def __init__(self) -> None:
        settings = get_settings()
        self._client = firestore.AsyncClient(
            project=settings.firestore_project_id,
            database=settings.firestore_database_id,
        )

    def _wallet_document(self, user_id: str):
        return self._client.collection("wallets").document(user_id)

    def _transactions_collection(self, user_id: str):
        return self._wallet_document(user_id).collection("transactions")

    def _transaction_document(self, user_id: str, ref_id: str):
        return self._transactions_collection(user_id).document(ref_id)

    @staticmethod
    def _to_domain(user_id: str, ref_id: str, data: dict) -> CoinTransaction:
        created_at = data.get("createdAt")
        if hasattr(created_at, "datetime"):
            created_at = created_at.datetime
        return CoinTransaction(
            ref_id=ref_id,
            user_id=user_id,
            amount=int(data["amount"]),
            reason=TransactionReason(data["reason"]),
            created_at=created_at or datetime.now(timezone.utc),
        )

    async def _apply(
        self,
        user_id: str,
        ref_id: str,
        signed_amount: int,
        reason: TransactionReason,
    ) -> CoinTransaction:
        """Append one ledger row and move the cached balance, atomically."""
        validate_ref_id(ref_id)
        wallet_ref = self._wallet_document(user_id)
        transaction_ref = self._transaction_document(user_id, ref_id)

        @firestore.async_transactional
        async def _run(transaction) -> CoinTransaction:
            # Firestore requires every read to precede every write in a
            # transaction, so both documents are fetched up front.
            existing = await transaction_ref.get(transaction=transaction)
            if existing.exists:
                # Replay. Return the original result and touch nothing -- this
                # holds even when the balance could no longer afford the
                # charge, because the charge already happened.
                return self._to_domain(user_id, ref_id, existing.to_dict())

            wallet_snapshot = await wallet_ref.get(transaction=transaction)
            current = (
                int(wallet_snapshot.to_dict().get("balance", 0))
                if wallet_snapshot.exists
                else 0
            )
            wallet = CoinWallet(user_id=user_id, balance=current)
            if signed_amount < 0:
                # Raises InsufficientCoinBalance before anything is written.
                row = wallet.debit(ref_id, CoinAmount(-signed_amount), reason)
            else:
                row = wallet.credit(ref_id, CoinAmount(signed_amount), reason)

            transaction.create(
                transaction_ref,
                {
                    "amount": row.amount,
                    "reason": row.reason.value,
                    "createdAt": row.created_at,
                },
            )
            transaction.set(
                wallet_ref,
                {"balance": wallet.balance, "updatedAt": row.created_at},
                merge=True,
            )
            return row

        return await _run(self._client.transaction())

    async def credit(
        self, user_id: str, ref_id: str, amount: int, reason: TransactionReason
    ) -> CoinTransaction:
        return await self._apply(user_id, ref_id, int(CoinAmount(amount)), reason)

    async def debit(
        self, user_id: str, ref_id: str, amount: int, reason: TransactionReason
    ) -> CoinTransaction:
        return await self._apply(user_id, ref_id, -int(CoinAmount(amount)), reason)

    async def balance(self, user_id: str) -> int:
        snapshot = await self._wallet_document(user_id).get()
        if not snapshot.exists:
            return 0
        return int(snapshot.to_dict().get("balance", 0))

    async def ensure_signup_grant(self, user_id: str, amount: int) -> None:
        if amount <= 0:
            return
        await self.credit(
            user_id, f"signup:{user_id}", amount, TransactionReason.SIGNUP_GRANT
        )

    async def transactions(self, user_id: str) -> list[CoinTransaction]:
        rows: list[CoinTransaction] = []
        async for snapshot in self._transactions_collection(user_id).stream():
            rows.append(self._to_domain(user_id, snapshot.id, snapshot.to_dict()))
        return sorted(rows, key=lambda row: row.created_at)

    async def recomputed_balance(self, user_id: str) -> int:
        """Sum the ledger, ignoring the cached balance (MV-7).

        The authoritative answer whenever the two disagree. Not on the port:
        the ledger-versus-cache distinction only exists for adapters that keep
        a cache, and a caller that had to choose between the two would be a
        caller able to choose wrong.
        """
        return CoinWallet.balance_from(await self.transactions(user_id))
