# NE — Account Deletion and Data Retention


This ExecPlan is a living document. The sections `Progress`, `Surprises & Discoveries`, `Decision Log`, and `Outcomes & Retrospective` must be kept up to date as work proceeds.


This plan follows `PLANS.md` at `/Users/ran/my-app/PLANS.md`.


## Purpose / Big Picture


A gen-fashion user today cannot delete their account. There is no button, no
endpoint, and no code path — only per-item deletion (`closet_routes.py:78`) and
per-session deletion (`session_routes.py:229`). Everything a user has ever
uploaded, generated, or told the app about how they want to feel stays where it
is, forever.

After this change, a user can delete their account from inside the app, see a
confirmation that names exactly what is about to be destroyed, and have it
actually destroyed — across Firestore, Cloudflare R2, Elasticsearch, and
Firebase Auth. Afterwards they cannot sign back in, because the authentication
record is gone too. One category survives by explicit rule: coin ledger rows,
kept with the user's identity stripped so the financial audit trail stays
complete while ceasing to be personal data (ADL-050).

**Why this is a milestone and not a checkbox.** Both app stores require an
in-app deletion path for any app that supports account creation, so this is a
store-review blocker with no engineering workaround. It is also the phase's one
cross-cutting write: it has to know about every store and every user-scoped
collection that MR, MV, and everything before them introduced. The privacy
disclosures MY-2 will make are only honest if this works.

**Terms used in this repository, in plain language:**

- **Bounded context** — a top-level directory under
  `fastapi-service/app/domain/` owning one subject area: `closet/`, `styling/`,
  `billing/`, `shared/`.
- **Port / adapter** — a port is an abstract interface in `app/ports/`; an
  adapter in `app/adapters/` implements it against a real technology. Use cases
  depend on ports only.
- **User-scoped store** — any collection, index, or object-key prefix whose
  contents belong to one identifiable user. Enumerating these correctly is the
  whole problem this milestone solves.
- **Surrogate id** — a random identifier standing in for a user id on retained
  ledger rows, with no stored mapping back to the person.

Requirements: `docs/req-phase03.md` §11.1, ADL-050.
Tracker: `docs/feature-matrix-phase03.md` rows **NE-1 … NE-5**.


## Progress


- [ ] Milestone A — Inventory and guard: the coverage test that enumerates
      user-scoped stores and fails when an unhandled one appears, plus the three
      port capabilities the cascade needs and does not have yet. Not started.
- [ ] Milestone B — The cascade itself: idempotent, resumable deletion across
      Firestore, R2, Elasticsearch, and Firebase Auth, with ledger anonymization
      as an explicit exclusion. Not started.
- [ ] Milestone C — The in-app entry point: `DELETE /account`, and a Flutter
      confirmation flow that names what is deleted, in ja and en. Not started.


## Surprises & Discoveries


The inventory below was built by reading the adapters, not by recalling the
schema. Four findings change how the cascade has to be written.

- **`sessions` is a top-level collection keyed by a field, not a subcollection
  of the user.** `firestore_styling_repo.py:28` returns
  `self._client.collection("sessions")`, and ownership is the `userId` field
  filtered at query time (`:155`, `:172`). Only the closet is nested under the
  user (`firestore_closet_repo.py:29`:
  `collection("users").document(user_id).collection("closet")`). **A recursive
  delete of `users/{uid}` therefore removes the closet and misses every session,
  every generated coordinate, and every agent event.** This is exactly the
  failure §11.1 warns about, and it is the default outcome of the obvious
  implementation.
- **Deleting a Firestore document does not delete its subcollections.**
  `sessions/{id}/agentEvents/*` (`firestore_styling_repo.py:188`) survives the
  deletion of `sessions/{id}` and becomes unreachable orphaned data — still
  present, still containing the user's agent transcript, no longer findable
  through any query the app makes. Each session's `agentEvents` must be walked
  and deleted explicitly.
- **The coin ledger's path *is* the identifier, so ADL-050 cannot be satisfied
  in place.** Rows live at `wallets/{user_id}/transactions/{ref_id}`
  (`firestore_wallet_repo.py:44-52`). Replacing a `user_id` *field* with a
  surrogate would leave the user id in the document path. The rows have to be
  copied to a surrogate-keyed location and the original subtree deleted. See the
  Decision Log.
- **Every R2 object for a user shares one prefix.**
  `adk-agent-service/styling_app/adapters/image_storage.py:1-7` documents the
  shared key contract: `{user_id}/closet/{item_id}.jpg` for uploads,
  `{user_id}/coordinates/{uuid}.jpg` for generated results, and
  `__shared__/closet/...` for the seed data that belongs to nobody. One prefix
  sweep over `{user_id}/` therefore covers both user categories and cannot
  touch the shared seed. `ImageStoragePort` has no prefix-delete today; it has
  `delete_image(image_path)` only (`app/ports/image_storage.py`).
- **Nothing in the repository deletes a Firebase Auth user.** `app/auth.py`
  only verifies tokens. §11.1's "must not leave an account in a half-deleted
  state that can still sign in" is therefore not satisfiable with the current
  dependencies alone — the cascade has to call `firebase_admin.auth.delete_user`,
  which the service already has available through the `firebase_admin` import
  it uses for verification.

**The inventory, as of 2026-08-11.** This is the list NE-4's coverage test
encodes.

| Store | Selector | Action |
|---|---|---|
| Firestore | `users/{uid}` | delete |
| Firestore | `users/{uid}/closet/*` | delete |
| Firestore | `sessions/*` where `userId == uid` | delete |
| Firestore | `sessions/{sid}/agentEvents/*` | delete, per session |
| Firestore | `wallets/{uid}` (cached balance) | delete |
| Firestore | `wallets/{uid}/transactions/*` | **anonymize, then delete the path** |
| Cloudflare R2 | key prefix `{uid}/` | delete |
| Elasticsearch | `clothing_items` where `user_id == uid` | delete |
| Firebase Auth | the account | delete |


## Decision Log


- Decision: **Anonymized ledger rows are copied to
  `ledger_anonymized/{surrogate_id}/transactions/{ref_id}` and the original
  `wallets/{uid}` subtree is deleted.** The surrogate is a fresh UUID4 generated
  at deletion time and stored nowhere else, so there is no mapping back to the
  user. Retained fields are exactly `amount`, `reason`, `createdAt`, `ref_id`
  (as the document id) — no `user_id` field is written.
  Alternatives: (a) overwrite the `user_id` field in place, leaving the rows at
  `wallets/{uid}/transactions/*`. (b) Flatten to a single
  `ledger_anonymized/{surrogate}:{ref_id}` document collection.
  Rationale: (a) does not work — the document path contains the user id, so the
  rows would stay personally identifiable no matter what the fields say, which
  is the whole point of ADL-050. (b) works but loses the grouping that makes
  "was this one account double-charged" answerable, which is the reason the
  ledger is append-only at all; keeping rows grouped under one surrogate
  preserves that question while severing the person.
  Trade-off: the ledger's rows are no longer reachable from the live
  `FirestoreWalletRepository`, so any future reconciliation tooling must know
  about two locations. Recorded here and in the repository docstring rather than
  discovered later.
- Decision: **`ref_id` is retained as-is, including the session ids it embeds.**
  ADL-050 names `ref_id` among the retained fields.
  Rationale: after the cascade, the sessions those ids referred to no longer
  exist in any store, so the value is a dangling UUID that resolves to nothing.
  It stays useful for detecting a double debit, which is what it is for.
  Trade-off: if a session id were ever recorded outside this system — in an
  external log or an analytics tool — it would be a correlation vector. Nothing
  in this repository does that today. Flagged for MY-2's disclosure so the
  retention is described accurately rather than as "fully anonymous".
- Decision: **Deletion order is: Firebase Auth last, everything else first.**
  Rationale: the account must not be able to sign in *after* deletion, but it
  also must not be locked out *during* a deletion that then fails halfway —
  that would produce exactly the half-deleted, un-retryable state §11.1
  prohibits, with no authenticated way for the user to try again. Deleting Auth
  last means a failed run leaves the user able to sign in and re-trigger, and
  the operation is idempotent so re-running converges.
  Trade-off: a window exists where the user's data is gone but the account still
  exists. The endpoint is idempotent and the client re-triggers, so the window
  closes on retry rather than requiring support.
- Decision: **The cascade continues past a per-store failure and reports what
  failed, rather than aborting on the first error.**
  Rationale: aborting on the first failure means one unreachable store (say
  Elasticsearch) blocks deletion of everything else, leaving more of the user's
  data alive than a partial cascade would. The existing
  `DeleteClosetItemUseCase` already follows this shape — it logs and continues
  past Elasticsearch and R2 failures before deleting the Firestore document.
  Trade-off: partial success is possible, so the operation must be re-runnable
  and must not report success when a store failed. It returns a per-store result
  and only deletes the Auth account when every other store succeeded.
- Decision: **NE-4's coverage test asserts against a declared inventory
  constant, checked against what the adapters actually reference.**
  Rationale: §11.1 requires that a future milestone cannot silently add an
  uncovered store. A test that only exercises the stores it knows about would
  pass forever. Parsing the adapters for `collection("...")` calls and diffing
  against the declared list makes adding a collection a test failure until it is
  explicitly classified as user-scoped or not. This mirrors
  `tests/use_cases/test_no_free_generation_path.py`, which MV added for the same
  class of problem.


## Outcomes & Retrospective


Not started.


## Context and Orientation


Backend work is in `fastapi-service/`:

- `app/adapters/firestore_closet_repo.py:29` — the only user-nested collection.
- `app/adapters/firestore_styling_repo.py:28,155,188` — sessions as a top-level
  collection filtered by `userId`, and the `agentEvents` subcollection.
- `app/adapters/firestore_wallet_repo.py:44-52` — the wallet and ledger paths.
- `app/adapters/r2_image_storage.py:32,67` — `image_path_for` and
  `delete_image`; the port is `app/ports/image_storage.py`.
- `app/adapters/elasticsearch_embedding_repo.py:44,133` — the `user_id` keyword
  field and single-item delete.
- `app/use_cases/closet/delete_closet_item.py` — the continue-past-failure shape
  this cascade follows, at a smaller scale.
- `app/auth.py` — `firebase_admin` is already imported and initialized here.
- `app/handlers/closet_routes.py:78` and `app/handlers/session_routes.py:229` —
  the two existing deletion routes, for their `204`/`404` conventions.

Frontend work is in `flutter-web-app/`: `lib/api/api_client.dart` for the call,
a settings or account surface for the entry point, and `lib/l10n/app_en.arb` /
`app_ja.arb` for strings. After editing ARB files run `flutter gen-l10n`; the
generated `app_localizations*.dart` files must not be hand-edited.


## Plan of Work


Milestone A writes the guard before the thing it guards. The coverage test and
the inventory constant land first, so the cascade in Milestone B is written
against an explicit list rather than against whatever the author remembered. It
also adds the three port capabilities that do not exist yet: delete-by-prefix on
image storage, delete-by-user on the embedding index, and account deletion on a
new auth port. At the end of A the app's behavior is unchanged.

Milestone B implements `DeleteAccountUseCase`. At its end the cascade works and
is covered by tests, but no route exposes it.

Milestone C exposes it: `DELETE /account`, and the Flutter entry point with a
confirmation that names what will be destroyed.


## Concrete Steps


Backend commands run from `fastapi-service/` using `.venv/bin/python`; Flutter
commands from `flutter-web-app/`.


### Milestone A


NE-4 — Add `tests/use_cases/test_account_deletion_coverage.py` declaring the
inventory from Surprises & Discoveries as a constant, and asserting that the set
of `collection("...")` literals across `app/adapters/*.py` equals the set of
collections classified in it. `shared_closets` is classified as not
user-scoped, with the reason recorded inline.

Verify: the test passes; adding a throwaway `collection("junk")` reference to an
adapter makes it fail. Record both observations in Progress.

Add to `app/ports/image_storage.py` a `delete_by_prefix(prefix: str) -> int`
returning the number of objects deleted, implemented in
`app/adapters/r2_image_storage.py` with the S3 list-then-delete-batch pattern
already used for the bucket elsewhere in that file. Add `delete_by_user` to
`app/ports/embedding_search.py`, implemented in
`elasticsearch_embedding_repo.py` as a `delete_by_query` on the `user_id` term.

Add `app/ports/account_auth.py` with `AccountAuthPort.delete_account(user_id)`,
a `FirebaseAccountAuthAdapter` calling `firebase_admin.auth.delete_user`, and an
in-memory implementation for tests, mirroring how MV shipped
`InMemoryWalletRepository` beside the Firestore one.

Verify: `.venv/bin/python -m pytest tests/ -q` passes with new adapter tests for
each capability; the app's routes are unchanged.


### Milestone B


NE-2, NE-3, NE-5 — Add `app/use_cases/account/delete_account.py` with
`DeleteAccountUseCase`. Order: anonymize the ledger, then delete Firestore
closet + user doc, sessions (query by `userId`, deleting each session's
`agentEvents` before the session document), the wallet subtree, then R2 by
prefix, then Elasticsearch by user, then Firebase Auth **only if every prior
step reported success**. Each step is wrapped so a failure is recorded and the
cascade continues.

Idempotence comes from every step being a delete of "whatever is there": a
second run finds nothing and reports success. The ledger copy is keyed by
`ref_id` under a surrogate, and a re-run after a partial copy generates a new
surrogate — accepted, since the rows carry no identity either way, and noted in
the docstring.

Verify: `.venv/bin/python -m pytest tests/ -q`, with tests proving each §11.1
guarantee — a full cascade leaves nothing user-scoped behind; a second run
succeeds and changes nothing; a run where Elasticsearch raises still deletes
Firestore and R2, reports failure, and does **not** delete the Auth account; the
ledger rows exist under a surrogate with no `user_id` field and the
`wallets/{uid}` subtree is gone; and `agentEvents` under a deleted session are
gone rather than orphaned.


### Milestone C


NE-1 — Add `DELETE /account` in a new `app/handlers/account_routes.py`,
returning `204` on full success and `500` with the per-store failure list
otherwise, registered in `app/main.py`.

In Flutter, add `deleteAccount()` to `lib/api/api_client.dart`; add an entry
point in the account/settings surface; and show a confirmation dialog that
names what is deleted — closet items and their photos, coordinate history and
generated images, intent tags, and the account itself — and states that
anonymized payment records are retained, per ADL-050. Add ARB keys to both
locales and run `flutter gen-l10n`. On success, sign out and return to the login
screen.

Verify: `flutter analyze` clean; `flutter test` green with a test asserting the
confirmation text names the retained ledger in both locales. Then the manual run
below.


## Validation and Acceptance


Backend: `.venv/bin/python -m pytest tests/ -q` from `fastapi-service/`.
Frontend: `flutter analyze` and `flutter test` from `flutter-web-app/`.

Manual, against the local stack only (`make dev` from the repository root, with
the Firestore and Firebase Auth emulators — the paused production GCP
environment is not needed and must not be used):

1. Sign in as a new emulator user, upload a closet item, tag it with intent
   tags, and run a coordinate session through to a generated image.
2. Confirm the data exists: a `users/{uid}/closet/*` document, a `sessions/*`
   document with `userId == uid` and its `agentEvents`, `wallets/{uid}` with a
   debit row, R2 objects under `{uid}/`, and an Elasticsearch document.
3. Delete the account in-app. Confirm the dialog names the closet, the history,
   and the retained anonymized payment records before proceeding.
4. Confirm every store in step 2 is empty for that user, that
   `ledger_anonymized/{surrogate}/transactions/*` holds the rows with no
   `user_id`, and that the `__shared__/` R2 prefix and the shared closet
   documents are untouched.
5. Confirm the user cannot sign in again with the same credentials.
6. Re-run the deletion endpoint with a fresh token for a already-deleted user
   and confirm it does not error.

Acceptance is the feature matrix's exit criteria: no Firestore document, R2
object, or Elasticsearch document referencing the user remains; the coin ledger
still balances but contains no identifier; and the coverage test fails if a new
user-scoped store is added without handling.


## Idempotence and Recovery


**This plan's implementation is destructive by definition, which makes the usual
guidance sharper rather than optional.**

Every step is a delete of whatever is present, so re-running converges and a
partially failed run is recoverable by re-running. Firebase Auth is deleted last
and only on full success, so a failed run always leaves the user able to
authenticate and retry — the state §11.1 prohibits is unreachable by
construction rather than by care.

There is no backup and no undo: deletion is the product requirement. The
protections are that it is user-initiated behind a confirmation that names what
is destroyed (NE-1), that it is scoped to the authenticated caller's own id with
no parameter allowing another user to be named, and that all manual verification
runs against the emulator stack with disposable data.

The one irreversible-and-wrong risk is a selector that is too broad — deleting
the `__shared__` R2 prefix or the `shared_closets` documents would destroy seed
data belonging to no user and shared by all. The R2 sweep is prefixed with the
user id, which cannot match `__shared__`, and `shared_closets` is classified as
not user-scoped in NE-4's inventory with a test asserting it. Both are checked
explicitly in the manual run's step 4.


## Artifacts and Notes


Test counts before this plan: `fastapi-service` 187 passed, 1 skipped;
`flutter-web-app` 82 passed. Record counts after each milestone here.

Plan sequencing: MX's plan
(`docs/plans/20260808-mx-mobile-platform-bootstrap.md`) remains open on
Milestone B, blocked on host toolchain setup and a Firebase console
registration only the developer can perform. NE is the only remaining milestone
above the §0.4 cut line that nothing external blocks, which is why it is picked
up next.


## Interfaces and Dependencies


New port: `AccountAuthPort` (`app/ports/account_auth.py`), with a
`firebase_admin` adapter and an in-memory one.

Extended ports: `ImageStoragePort.delete_by_prefix`,
`EmbeddingSearchPort.delete_by_user`.

New bounded-context-adjacent use case: `app/use_cases/account/delete_account.py`.
No new domain aggregate — deletion removes state rather than modelling any.

New Firestore collection: `ledger_anonymized/{surrogate_id}/transactions/*`.

No new external service, no new deployment unit, no new entry in
`requirements.txt` — `firebase_admin` is already a dependency, used by
`app/auth.py`.

Downstream: **MY-2's privacy disclosure must state the anonymized ledger
retention** (ADL-050), including the `ref_id` caveat in the Decision Log. Any
future milestone that adds a user-scoped collection will be forced by NE-4's
coverage test to classify it here.
