from dataclasses import dataclass
from enum import Enum

from app.domain.shared.base_models import ValueObject


class TransactionReason(str, Enum):
    """Why a ledger entry exists (MV-1).

    Only the reasons this milestone actually writes are declared. MW adds
    PURCHASE and ND adds AFFILIATE_GRANT when those milestones land; declaring
    them ahead of use would put values in the ledger's vocabulary that no code
    can produce.
    """
    SIGNUP_GRANT = "SIGNUP_GRANT"
    GENERATION = "GENERATION"
    REFUND = "REFUND"


@dataclass(frozen=True)
class CoinAmount(ValueObject):
    """A non-negative whole number of coins.

    Direction (credit vs debit) is the operation's business, not the amount's,
    so this refuses negatives at construction. A "credit of -3" is then not a
    thing that can exist to be mishandled downstream.
    """
    value: int

    def __post_init__(self):
        if isinstance(self.value, bool) or not isinstance(self.value, int):
            raise ValueError(f"Coin amount must be a whole number, got {self.value!r}")
        if self.value < 0:
            raise ValueError(f"Coin amount cannot be negative, got {self.value}")

    def __int__(self) -> int:
        return self.value


def validate_ref_id(ref_id: str) -> str:
    """Reject a ref_id that cannot be a Firestore document ID.

    The ledger stores each entry at `wallets/{user_id}/transactions/{ref_id}`,
    so the idempotency key *is* the document ID. Firestore rejects "/" and
    caps IDs at 1500 bytes; a key that violates either would otherwise fail
    deep in the adapter, after the caller has already decided a charge is due.
    Fail here instead, where the key is chosen.
    """
    if not ref_id:
        raise ValueError("ref_id must not be empty")
    if "/" in ref_id:
        raise ValueError(f"ref_id must not contain '/', got {ref_id!r}")
    if ref_id in (".", ".."):
        raise ValueError(f"ref_id must not be {ref_id!r}")
    if len(ref_id.encode("utf-8")) > 1500:
        raise ValueError("ref_id must be at most 1500 bytes")
    return ref_id
