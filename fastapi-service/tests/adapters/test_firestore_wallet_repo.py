from datetime import datetime, timezone

import pytest
from google.cloud import firestore

from app.adapters import firestore_wallet_repo as module
from app.adapters.firestore_wallet_repo import FirestoreWalletRepository
from app.domain.billing import InsufficientCoinBalance, TransactionReason


class FakeSnapshot:
    def __init__(self, data=None):
        self._data = data
        self.exists = data is not None

    def to_dict(self):
        return self._data


class FakeStreamSnapshot:
    def __init__(self, doc_id, data):
        self.id = doc_id
        self._data = data

    def to_dict(self):
        return self._data


class FakeDocumentRef:
    """A document that may or may not exist, plus its subcollections."""

    def __init__(self, store, path):
        self._store = store
        self._path = path

    async def get(self, transaction=None):
        return FakeSnapshot(self._store.documents.get(self._path))

    def collection(self, name):
        return FakeCollectionRef(self._store, f"{self._path}/{name}")


class FakeCollectionRef:
    def __init__(self, store, path):
        self._store = store
        self._path = path

    def document(self, doc_id):
        return FakeDocumentRef(self._store, f"{self._path}/{doc_id}")

    async def stream(self):
        prefix = f"{self._path}/"
        for path, data in self._store.documents.items():
            if path.startswith(prefix) and "/" not in path[len(prefix):]:
                yield FakeStreamSnapshot(path[len(prefix):], data)


class FakeTransaction:
    """Records writes so a test can assert that none happened."""

    def __init__(self, store):
        self._store = store
        self.creates = []
        self.sets = []

    def create(self, ref, data):
        if ref._path in self._store.documents:
            raise RuntimeError(f"Document already exists: {ref._path}")
        self.creates.append((ref._path, data))
        self._store.documents[ref._path] = data

    def set(self, ref, data, merge=False):
        self.sets.append((ref._path, data))
        existing = self._store.documents.get(ref._path, {}) if merge else {}
        self._store.documents[ref._path] = {**existing, **data}


class FakeStore:
    def __init__(self, documents=None):
        self.documents = dict(documents or {})
        self.transactions = []

    def collection(self, name):
        return FakeCollectionRef(self, name)

    def transaction(self):
        created = FakeTransaction(self)
        self.transactions.append(created)
        return created


@pytest.fixture
def store():
    return FakeStore()


@pytest.fixture
def repo(store, monkeypatch):
    # The transactional decorator is a real library function that wants a real
    # transaction object to begin and commit. The behavior under test is what
    # the function body decides -- read order, replay detection, the balance
    # check -- so the decorator is replaced with a passthrough and the writes
    # are recorded by FakeTransaction.
    monkeypatch.setattr(module.firestore, "async_transactional", lambda fn: fn)
    instance = FirestoreWalletRepository.__new__(FirestoreWalletRepository)
    instance._client = store
    return instance


@pytest.mark.asyncio
async def test_credit_writes_the_ledger_row_and_the_cached_balance(repo, store):
    row = await repo.credit("u", "signup:u", 4, TransactionReason.SIGNUP_GRANT)

    assert row.amount == 4
    ledger = store.documents["wallets/u/transactions/signup:u"]
    assert ledger["amount"] == 4
    assert ledger["reason"] == "SIGNUP_GRANT"
    assert store.documents["wallets/u"]["balance"] == 4


@pytest.mark.asyncio
async def test_debit_records_a_negative_amount(repo, store):
    await repo.credit("u", "signup:u", 4, TransactionReason.SIGNUP_GRANT)
    await repo.debit("u", "session-a", 1, TransactionReason.GENERATION)

    assert store.documents["wallets/u/transactions/session-a"]["amount"] == -1
    assert store.documents["wallets/u"]["balance"] == 3


@pytest.mark.asyncio
async def test_replaying_a_ref_id_writes_nothing_and_returns_the_original(repo, store):
    await repo.credit("u", "signup:u", 4, TransactionReason.SIGNUP_GRANT)
    first = await repo.debit("u", "session-a", 1, TransactionReason.GENERATION)

    replay = await repo.debit("u", "session-a", 1, TransactionReason.GENERATION)

    assert replay.amount == first.amount
    assert replay.ref_id == first.ref_id
    assert store.documents["wallets/u"]["balance"] == 3
    # The transaction opened for the replay must have issued no write at all.
    assert store.transactions[-1].creates == []
    assert store.transactions[-1].sets == []


@pytest.mark.asyncio
async def test_a_debit_below_zero_raises_before_writing_anything(repo, store):
    await repo.credit("u", "signup:u", 1, TransactionReason.SIGNUP_GRANT)

    with pytest.raises(InsufficientCoinBalance):
        await repo.debit("u", "session-a", 2, TransactionReason.GENERATION)

    assert "wallets/u/transactions/session-a" not in store.documents
    assert store.documents["wallets/u"]["balance"] == 1
    assert store.transactions[-1].creates == []
    assert store.transactions[-1].sets == []


@pytest.mark.asyncio
async def test_an_illegal_ref_id_is_rejected_before_a_transaction_is_opened(repo, store):
    with pytest.raises(ValueError, match="must not contain"):
        await repo.debit("u", "a/b", 1, TransactionReason.GENERATION)

    assert store.transactions == []


@pytest.mark.asyncio
async def test_balance_is_zero_for_a_wallet_that_does_not_exist(repo):
    assert await repo.balance("nobody") == 0


@pytest.mark.asyncio
async def test_transactions_are_read_back_oldest_first(repo, store):
    store.documents.update(
        {
            "wallets/u/transactions/session-b": {
                "amount": -1,
                "reason": "GENERATION",
                "createdAt": datetime(2026, 8, 3, tzinfo=timezone.utc),
            },
            "wallets/u/transactions/signup:u": {
                "amount": 4,
                "reason": "SIGNUP_GRANT",
                "createdAt": datetime(2026, 8, 1, tzinfo=timezone.utc),
            },
        }
    )

    rows = await repo.transactions("u")

    assert [row.ref_id for row in rows] == ["signup:u", "session-b"]


@pytest.mark.asyncio
async def test_the_ledger_overrules_a_corrupted_cached_balance(repo, store):
    # MV-7's required test. The cached balance is derived state; when it
    # disagrees with the rows, the rows are correct by definition (ADL-041).
    await repo.credit("u", "signup:u", 4, TransactionReason.SIGNUP_GRANT)
    await repo.debit("u", "session-a", 1, TransactionReason.GENERATION)

    store.documents["wallets/u"]["balance"] = 999

    assert await repo.balance("u") == 999
    assert await repo.recomputed_balance("u") == 3


@pytest.mark.asyncio
async def test_the_signup_grant_is_keyed_so_a_second_call_is_a_no_op(repo, store):
    await repo.ensure_signup_grant("u", 4)
    await repo.ensure_signup_grant("u", 4)

    assert store.documents["wallets/u"]["balance"] == 4
    assert list(store.documents).count("wallets/u/transactions/signup:u") == 1


@pytest.mark.asyncio
async def test_a_zero_sized_signup_grant_opens_no_transaction(repo, store):
    await repo.ensure_signup_grant("u", 0)
    assert store.transactions == []
