# MV — Coin Wallet, Ledger, and Debit Gate


This ExecPlan is a living document. The sections `Progress`, `Surprises & Discoveries`, `Decision Log`, and `Outcomes & Retrospective` must be kept up to date as work proceeds.


This plan follows `PLANS.md` at `/Users/ran/my-app/PLANS.md`.


## Purpose / Big Picture


Today every coordinate generation in gen-fashion is free. The only thing
standing between a user and unbounded spend on image generation is
`max_daily_generations_per_user = 5`, a per-day counter with no notion of who
paid for anything.

After this change the app has a coin wallet. A new user is granted coins worth
four generations the first time the server sees them. Generating a coordinate
spends coins. When the balance runs out, the generation is refused with a
message that says the user is out of coins — clearly distinct from the message
they get when they have hit the daily safety cap, because those two refusals
call for completely different responses from the user. Every coin that enters
or leaves an account is a row in an append-only ledger, so "was this user
charged twice" is a question with an answer.

This milestone deliberately stops short of letting anyone **buy** coins. Real
purchases require the RevenueCat integration (MW), which in turn requires store
accounts (MY-0) and a mobile build (MX) — both currently blocked on work only
the developer can do. Everything in this plan is server-side plus a small
Flutter surface, and none of it is blocked.

**Terms used in this repository, in plain language:**

- **Bounded context** — a top-level directory under
  `fastapi-service/app/domain/` owning one subject area. Today there are three:
  `closet/`, `styling/`, `shared/`. This plan adds `billing/`.
- **Port / adapter** — a port is an abstract interface in `app/ports/`; an
  adapter in `app/adapters/` implements it against a real technology. Use cases
  depend on ports only, which is what lets tests substitute fakes.
- **Use case** — a class in `app/use_cases/` with an `execute` method holding
  one application operation. Routes in `app/handlers/` call use cases and turn
  domain exceptions into HTTP status codes.
- **`ref_id`** — the idempotency key on a ledger entry. Replaying the same
  `ref_id` must not move the balance a second time.

Requirements: `docs/req-phase03.md` §5.1, ADL-041 (revised 2026-08-07),
ADL-048.
Tracker: `docs/feature-matrix-phase03.md` rows **MV-1 … MV-9**.


## Progress


- [x] Milestone A — The `billing/` bounded context. 2026-08-11. `app/domain/
      billing/`, `WalletRepositoryPort`, a Firestore adapter and an in-memory
      one, and the cost tiers on `Settings`. Nothing called it yet, so app
      behavior was unchanged at this point. 40 new tests; suite 164 passed,
      1 skipped (from 124 passed, 1 skipped).
- [x] Milestone B — Debit gate wired. 2026-08-11. Charge in
      `SelectCandidatesUseCase.execute` keyed `session_id`, compensating credit
      in the existing `except` arm keyed `{session_id}:refund`, lazy signup
      grant, 402 at all three routes that already map 429, and the MV-8 audit
      test. Suite 183 passed, 1 skipped.
- [x] Milestone C — `GET /wallet` plus the Flutter surface. 2026-08-11. Balance
      in the app bar, `InsufficientCoinsException` from a 402, and distinct ja/en
      refusal text. Backend 187 passed, 1 skipped; Flutter analyze clean and 82
      passed (from 75). **No purchase button, by design** -- there is nothing to
      buy until MW.


## Surprises & Discoveries


- Observation: **MV-6 is already done.** The feature matrix says
  `max_daily_generations_per_user = 5` is "already changed in the working tree,
  uncommitted", but commit `0c3ce6e` ("fix(config): update
  max_daily_generations_per_user to 5") landed it, and `app/config.py:9` reads
  `max_daily_generations_per_user: int = 5` on the current branch. What remains
  for MV-6 is not a code change at all — it is the re-framing the requirement
  asks for, namely that this cap is a runaway/abuse bound rather than a
  free-tier cap, recorded where a reader of the code will see it. That is a
  docstring and a matrix row, not an implementation task.
- Observation: **there is no server-side signup event to hang the grant on.**
  Authentication is Firebase Auth verified per-request in `app/auth.py`
  (`verify_firebase_token` decodes the bearer token and returns a `uid`); the
  backend never learns that an account was *created*, and there is no `users`
  collection, no user-registration route, and no Cloud Function on user create
  anywhere in the repository. ADL-048 says a new account "receives" the grant
  but does not say by what mechanism. See the Decision Log for the lazy-grant
  design this forces, which has the useful side effect of also covering
  accounts that already exist.
- Observation: the daily-cap refusal is already mapped to HTTP 429 in three
  separate places in `app/handlers/session_routes.py` (lines 292, 325, 357),
  each an `except DailyGenerationLimitExceeded` arm on a different route. The
  insufficient-balance refusal needs the same treatment at the same three
  sites, and §5.1's "the two refusals must be distinguishable" is only
  satisfied if the status codes actually differ there.


## Decision Log


- Decision: **The signup grant is issued lazily, on the first wallet operation
  the server performs for a user**, keyed `ref_id = "signup:{user_id}"` exactly
  as ADL-048 specifies. Any call that needs a wallet — a balance read or a
  debit — first ensures the grant exists, then proceeds.
  Rationale: there is no signup hook to use (see Surprises), and the two ways
  to create one are both worse. A Firebase blocking function or a Cloud
  Function on user-create adds a deployment unit and a second place where coins
  are minted, splitting an audit trail this milestone exists to keep in one
  place. Having the client call a "claim my grant" endpoint makes the grant
  contingent on a client the server does not control. Lazy issuance needs no
  new infrastructure, and because the grant is an ordinary ledger credit under
  a deterministic `ref_id`, "issue it again" is already a no-op — the
  idempotency that MV-2 requires for its own sake is exactly what makes lazy
  issuance safe.
  Trade-off: the grant's timestamp records first *use*, not account creation,
  so it cannot answer "how long between signup and first generation". Firebase
  Auth holds the creation timestamp if that is ever needed. In exchange, every
  account that existed before this milestone shipped also gets its grant on
  first touch, which the alternatives would have required a backfill script to
  achieve.
- Decision: **Insufficient balance maps to HTTP 402 Payment Required.**
  Rationale: §5.1 requires a status the client can turn into a purchase prompt
  and requires it to be distinguishable from the daily cap's 429. 402 is the
  status reserved for exactly this, it is unused elsewhere in this service, and
  the distinction survives at the transport layer without the client having to
  parse message text. 403 and 409 are both already in use on these routes for
  unrelated reasons.
- Decision: **The ledger entry document ID *is* the `ref_id`**, stored at
  `wallets/{user_id}/transactions/{ref_id}` in Firestore, written with
  `create()` rather than `set()`.
  Rationale: Firestore's `create()` fails if the document exists. That makes
  replay-is-a-no-op a property of the storage layer rather than of a
  read-then-write check in application code, which would race. The concurrent
  debit test MV-2 asks for then has something real to prove.
  Trade-off: `ref_id` must be a legal Firestore document ID — no `/`, at most
  1500 bytes. The three key shapes this milestone uses (`{session_id}`,
  `{session_id}:refund`, `signup:{user_id}`) all satisfy that, and the wallet
  rejects an illegal key rather than silently mangling it.
- Decision: **Balance is computed inside a Firestore transaction that reads the
  cached balance on `wallets/{user_id}`, not by summing the ledger on every
  call.** The cached value is derived state; MV-7's required test proves the
  ledger wins on disagreement by recomputing from the transaction rows.
  Rationale: summing an append-only collection on every debit turns a bounded
  operation into one that grows without limit for the app's best users. The
  transaction gives the atomic read-modify-write that a balance check needs.
  Trade-off: two things now record the balance, and they can drift if a write
  path forgets the transaction. This is why MV-7's test is a requirement rather
  than a nicety, and why nothing outside the repository adapter may write the
  cached field.
- Decision: **Cost tiers live in `app/config.py` on the existing `Settings`
  class**, as named fields (`coin_cost_generation`, `coin_cost_analysis`,
  `coin_cost_metadata`), not in a new configuration file.
  Rationale: `Settings` is already the single configuration surface, already
  env-overridable, and already how `max_daily_generations_per_user` is
  expressed. §5.1 asks for one table rather than scattered literals; it does
  not ask for a new mechanism, and adding one would be the second place a
  reader has to look.


## Outcomes & Retrospective


All three milestones landed on 2026-08-11. A new account is granted four
generations on first contact, a coordinate costs one coin, a dispatch failure
nets to zero, an empty wallet is refused with 402 while the daily cap keeps its
429, and the balance shows in the app bar.

**What the plan got wrong, and what it cost.** Two things. The route was
specified as `/api/wallet`, which contradicts every route already in the
service (`/closet`, `/sessions`, `/shared-closets`, no prefix) -- caught while
writing it, mounted at `/wallet`. And the plan asserted a 125-test baseline for
`fastapi-service` when the real baseline with Elasticsearch unreachable is 124
passed plus 1 skipped; the counts above use the observed numbers. Neither cost
anything beyond a correction, but both were avoidable by reading rather than
recalling.

**What the requirements did not settle, and had to be decided here.** ADL-048
says a new account "receives" a grant without naming a mechanism, and no
server-side signup event exists to hang it on. Lazy issuance on first wallet
touch was chosen and is recorded in the Decision Log. This is the decision most
worth revisiting if the product later needs to know when an account was
created, because the grant's timestamp records first use rather than signup.

**The MV-8 audit found the codebase already in good shape.** Exactly one of the
three agent-dispatch sites can generate an image, so there was no free bypass
to close -- only one to pin, which
`tests/use_cases/test_no_free_generation_path.py` now does by parsing the
source, so a fourth dispatch site fails the suite rather than passing quietly.

**Not verified.** The manual end-to-end run against `make dev` in "Validation
and Acceptance" has not been performed -- the local Docker stack was not
started for this work, and the user is deliberately keeping servers down while
mobile UI verification is pending. Everything above rests on unit and route
tests, including a fake-transaction test of the Firestore adapter's transaction
body rather than a real Firestore transaction. The first real exercise of
`FirestoreWalletRepository` against an actual Firestore will be that manual
run, and it is the one step most likely to surface something -- transaction
retry behavior under contention is exactly what a fake cannot reproduce.


## Context and Orientation


Everything in Milestones A and B is inside `fastapi-service/`. The files that
matter:

- `app/domain/` — three bounded contexts today (`closet/`, `styling/`,
  `shared/`). Each has `aggregates.py`, `exceptions.py`, `value_objects.py`.
  `app/domain/styling/exceptions.py` shows the pattern this plan copies: a base
  `StylingException` and specific subclasses.
- `app/use_cases/styling/select_candidates.py` — the file the debit gate goes
  into. Its `execute` currently validates state, validates the selection, calls
  `enforce_daily_generation_limit`, persists, then calls
  `agent_run.start_session_run` inside a `try`, with an `except` that calls
  `session.mark_error()` and raises `AgentRunStartFailed`. That `except` is
  where the compensating credit goes.
- `app/use_cases/styling/daily_generation_limit.py` — the closest existing
  analogue to the new gate: a small module with one function that raises a
  domain exception. Worth reading before writing the wallet equivalent.
- `app/handlers/session_routes.py` — routes and error mapping. Three
  `except DailyGenerationLimitExceeded → 429` arms at lines 292, 325, 357.
- `app/dependencies.py` — `get_*` provider functions wired with FastAPI
  `Depends`. The new repository and use case are registered here.
- `app/adapters/firestore_styling_repo.py` — the adapter pattern to copy:
  constructor builds `firestore.AsyncClient` from settings, private
  `_collection()` / `_document()` helpers, static converters between domain
  objects and Firestore documents.
- `tests/` — `domain/`, `use_cases/`, `adapters/` subdirectories plus route
  tests. `tests/conftest.py` holds shared fixtures.

Milestone C is in `flutter-web-app/`. Relevant: `lib/api/api_client.dart` for
the HTTP surface, `lib/coordination/coordination_screen.dart` for where the
refusal is surfaced, and `lib/l10n/app_en.arb` / `app_ja.arb` for strings —
after editing those, `flutter gen-l10n` regenerates
`lib/l10n/app_localizations*.dart`, which are generated artifacts and must not
be hand-edited.


## Plan of Work


Milestone A builds the billing context in isolation, with no caller. At its end
the wallet is fully tested but nothing in the running app spends a coin, so the
app's behavior is unchanged and the repository is coherent.

Milestone B connects it. At its end a generation costs coins, a new user has a
grant, a dispatch failure refunds, and the two refusals are distinguishable
over HTTP.

Milestone C makes it visible: the balance appears in the UI and the
out-of-coins refusal reads differently from the daily-cap refusal, in both
languages. It does **not** add a purchase button — there is nothing to buy
until MW.


## Concrete Steps


All backend commands run from `fastapi-service/`, all Flutter commands from
`flutter-web-app/`.


### Milestone A


MV-1 — Create `app/domain/billing/` with `__init__.py`, `aggregates.py`,
`exceptions.py`, `value_objects.py`, mirroring the shape of
`app/domain/styling/`.

`value_objects.py` defines `TransactionReason` as a `str` enum with the members
this milestone actually creates — `SIGNUP_GRANT`, `GENERATION`, `REFUND` — and
a frozen `CoinAmount` that rejects negative and non-integer values at
construction, so a negative "credit" cannot exist.

`aggregates.py` defines `CoinTransaction` (fields: `ref_id`, `user_id`,
`amount` as a signed int, `reason`, `created_at`) and `CoinWallet` holding
`user_id` and the derived `balance`. The aggregate carries the rule that a
debit may not take the balance below zero; it does not know about Firestore.

`exceptions.py` defines `BillingException` as the base and
`InsufficientCoinBalance` as a subclass, matching how
`app/domain/styling/exceptions.py` is organized.

Verify: `python -m pytest tests/domain/ -q` passes, including new cases that a
negative `CoinAmount` raises and that a debit exceeding the balance raises
`InsufficientCoinBalance`.

MV-5 — Add to `Settings` in `app/config.py`, next to
`max_daily_generations_per_user`:

    coin_cost_generation: int = 1
    coin_cost_analysis: int = 0
    coin_cost_metadata: int = 0

with a comment stating these are marginal-cost classes per §5.1 and that only
generation is priced above zero in this milestone. Also add
`signup_grant_coins: int = 4`, and extend the existing
`max_daily_generations_per_user` docstring/comment to state it is a runaway and
abuse bound that applies to paid runs too, not a free-tier cap — this is
MV-6's remaining work.

Verify: `python -m pytest tests/ -q` still passes; no test asserts on the old
comment text.

MV-2, MV-3, MV-7 — Add `app/ports/wallet_repository.py` defining
`WalletRepositoryPort` with `credit(user_id, ref_id, amount, reason)`,
`debit(user_id, ref_id, amount, reason)`, `balance(user_id)`, and
`ensure_signup_grant(user_id, amount)`. Export it from `app/ports/__init__.py`
alongside the existing ports.

Add `app/adapters/firestore_wallet_repo.py` implementing it. Layout:
`wallets/{user_id}` holds the cached `balance` and `updated_at`;
`wallets/{user_id}/transactions/{ref_id}` holds one ledger row. Both credit and
debit run in one `firestore.AsyncTransaction`: read the wallet document, attempt
`create()` on the transaction document and treat an already-exists failure as a
successful replay returning the stored result without touching the balance,
check the debit against the balance and raise `InsufficientCoinBalance` if it
would go negative, then write both documents.

Add `app/adapters/in_memory_wallet_repo.py` implementing the same port with a
dict, for use by tests and by local runs without Firestore. This mirrors how
`app/adapters/local_task_queue.py` and `app/adapters/image_generation_stub.py`
already provide non-cloud implementations.

Verify: `python -m pytest tests/adapters/ -q` passes, with tests covering
replay of a `ref_id` returning the original result and moving the balance once;
a debit below zero raising `InsufficientCoinBalance`; concurrent debits via
`asyncio.gather` where only the affordable ones succeed and the balance never
goes negative; and MV-7's disagreement test, which corrupts the cached balance
directly and asserts that a recomputation from the ledger rows is what the
system treats as true.


### Milestone B


MV-4, MV-9 — Add `app/use_cases/billing/charge_for_generation.py` in the shape
of `daily_generation_limit.py`: a module-level async function that takes the
wallet repository, settings, user id, and `ref_id`, ensures the signup grant,
and debits `settings.coin_cost_generation`.

In `select_candidates.py`, inject `wallet_repo: WalletRepositoryPort` through
the constructor, then call the charge immediately after
`enforce_daily_generation_limit` and before `session.select_candidates(...)`,
keyed `ref_id = session_id`. In the existing `except` arm that calls
`session.mark_error()`, add the compensating credit keyed
`f"{session_id}:refund"` with reason `REFUND`, written **before**
`AgentRunStartFailed` is raised, and wrapped so that a failure to refund is
logged and does not mask the original dispatch error.

Register `get_wallet_repository` and thread it into
`get_select_candidates_use_case` in `app/dependencies.py`.

Map the error in `app/handlers/session_routes.py`: add
`except InsufficientCoinBalance as exc: raise HTTPException(status_code=402, ...)`
to each of the three routes that already have an
`except DailyGenerationLimitExceeded` arm, ordered so the 402 arm cannot be
shadowed.

Verify: `python -m pytest tests/use_cases/ tests/test_session_routes.py -q`
passes, with tests proving each of the four behaviors §5.1 and the matrix
demand — a session failing validation is never charged; a dispatch failure
leaves a debit, a compensating credit, and a net-zero balance; a replayed
request leaves exactly one debit; and a user with no coins gets 402 while a
user over the daily cap still gets 429.

MV-8 — Audit every route in `app/handlers/` that reaches image generation or
analysis and confirm each either routes through the debit gate or is
free-by-design per §5.1. Record the result as a test in
`tests/use_cases/test_no_free_generation_path.py` that enumerates the
generation entry points and fails when one is added without a charge, in the
spirit of NE-4's coverage test. Write down in this plan's Surprises section
what the audit actually found, including any path deliberately left free.

Verify: the new test fails when the charge call is commented out of
`select_candidates.py`, and passes with it restored. Record both observations.


### Milestone C


Add `GET /api/wallet` to a new `app/handlers/wallet_routes.py` returning
`{"balance": <int>}` for the authenticated user, ensuring the signup grant on
read so a brand-new user sees 4 rather than 0. Register the router in
`app/main.py` next to the existing routers.

In Flutter: add a `getWalletBalance()` call to `lib/api/api_client.dart`
following the existing authenticated-GET pattern; surface the balance in the
coordination screen; and handle 402 distinctly from 429 where the generation
refusal is presented today. Add ARB keys to both `app_en.arb` and `app_ja.arb`
for the out-of-coins message and the balance label, then run `flutter gen-l10n`.

Verify: `flutter analyze` clean, `flutter test` green with a new test asserting
that a 402 response produces the out-of-coins message and a 429 produces the
daily-cap message. Then verify by hand against the local stack per the section
below.


## Validation and Acceptance


Backend, from `fastapi-service/`:

    python -m pytest tests/ -q

Frontend, from `flutter-web-app/`:

    flutter analyze
    flutter test

Manual end-to-end against the local stack (`make dev` from the repository
root, which runs FastAPI with the Firestore and Firebase Auth emulators — the
paused production GCP environment is not needed and must not be used):

1. Sign in as a brand-new emulator user. `GET /api/wallet` returns
   `{"balance": 4}`. A second call still returns 4, not 8.
2. Run a coordinate session through candidate selection. The balance drops to
   3 and `wallets/{uid}/transactions/{session_id}` exists in the emulator with
   `amount: -1`.
3. Replay the same selection request. The balance stays at 3 and no second
   transaction document appears.
4. Spend down to 0, then attempt another generation. The response is HTTP 402
   and the UI shows the out-of-coins message, not the daily-cap message.
5. Force a dispatch failure (point `adk_agent_service_url` at a closed port).
   The balance is unchanged on net and both `{session_id}` and
   `{session_id}:refund` rows exist.

Acceptance is the exit criteria already written in the feature matrix: a new
account starts with a four-generation grant; the wallet is debited exactly once
per approved generation; a dispatch failure nets to zero; a debit below zero is
rejected with an error distinct from the daily cap; and the reported balance
matches the ledger.


## Idempotence and Recovery


Every step here is re-runnable. The ledger's whole design is that repeating an
operation with the same `ref_id` changes nothing, so replaying a request, a
test, or a manual verification step is safe by construction — this is the
property being built, not a precaution around it.

No migration, deletion, or destructive operation is required. The billing
collections are new and empty; nothing reads or rewrites existing `sessions` or
`closet` data. Milestone A adds no caller, so it can be merged and left in
place indefinitely without changing app behavior. If Milestone B needs to be
backed out, removing the charge call from `select_candidates.py` restores the
current free behavior and leaves the ledger rows harmlessly in place.

The one path needing care is the compensating credit: if the refund write
itself fails, the user stays charged for a run that never started. That write
is therefore wrapped so its failure is logged loudly and does not mask the
dispatch error, and the ledger makes the resulting imbalance findable — a
`{session_id}` debit with no matching `{session_id}:refund` next to a session
in `ERROR` state.


## Artifacts and Notes


Test counts before this plan: `fastapi-service` 125 passed; `flutter-web-app`
75 passed. Record the counts after each milestone here.

Note on plan sequencing: the MX ExecPlan
(`docs/plans/20260808-mx-mobile-platform-bootstrap.md`) is still open, which
normally would mean not starting another. Its remaining work is Milestone B,
blocked on host toolchain setup and a Firebase console registration that only
the developer can perform, plus MX-2's console half. This plan was authorized
explicitly so that implementation continues while that external work proceeds.


## Interfaces and Dependencies


New port: `WalletRepositoryPort` in `app/ports/wallet_repository.py`, with a
Firestore adapter and an in-memory adapter.

New bounded context: `app/domain/billing/`.

No new external service, no new deployment unit, no new dependency in
`requirements.txt`. Firestore is already a dependency; the new collections live
in the database the service already uses.

Downstream: MW (RevenueCat) writes purchased grants through the same
`credit(ref_id, …)` interface, which is the reason it is a port rather than a
concrete class. NE-5 (ledger anonymization on account deletion) reads these
same `wallets/{user_id}/transactions/*` rows and must be updated when this
layout lands — noted here so that milestone does not have to rediscover it.
