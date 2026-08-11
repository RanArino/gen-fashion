# Architecture Overview — gen-fashion (Phase 1 / Phase 2 / Phase 3 planning)

> **Phase 3 scope revision (2026-08-07):** 締切を **2026-09-30**（Shipaton 提出、
> 実質 7.5 週・1人）と確定し、req §0.4 / ADL-051 に**提出戦略と切り捨て順**を
> 固定した。**初回提出に MX + MV + MW + NE + MY を同梱**する（消費型 IAP は初回
> バイナリと同時審査が必要なため、後追いにすると審査が2回直列になる）。MS / NA は
> 審査待ち時間に実装して2本目のビルドで載せる。**マイルストーンは 14 本**
> （**NE = アカウント削除**を新設）。本改訂で構成に効く決定:
> - **ADL-041 改訂 — debit 確定点が変わった。** `PROPOSING → GENERATING` は
>   **原子的遷移ではなく、`fastapi-service` で起きてもいない**（`GENERATING` は
>   `adk-agent-service/styling_app/server.py:151` が Firestore に直接 `set(merge=True)`、
>   ガードは `firestore_session.py:44` のインスタンス内単調カウンタのみ。
>   `fastapi-service` 側は `aggregates.py:123` で `PROPOSING` のまま）。debit は
>   **`fastapi-service` の `SelectCandidatesUseCase.execute`**（`ref_id = session_id`、
>   ADK 起動失敗時は同じ `except` で補償クレジット）で確定する。
> - **ADL-046 の適用範囲拡大** — 既存 try-on 生成
>   （`adk-agent-service/styling_app/adapters/image_generation.py`）も機微データ
>   変換層を経由する。phase 3 では**経路の集約のみでペイロードは不変**。
> - **NE（アカウント削除）** — Firestore / R2 / Elasticsearch を跨ぐカスケード削除。
>   `CoinTransaction` 台帳のみ匿名化して保持（ADL-050）。
> - **ADL-048** — サインアップ時に生成4回分のコインを台帳経由で1回だけ付与。
>
> **Phase 3 planning sync (2026-08-06):** [req-phase03.md](req-phase03.md) /
> [feature-matrix-phase03.md](feature-matrix-phase03.md) を新設し、差別化
> （意図タグ層）・課金（コイン + RevenueCat）・モバイル（Android/iOS）・
> 第2 EC（eBay）・マンスリー誌画像のマイルストーン（**MR…ND**）を追加した。
> 現時点で **ExecPlan があるのは MR のみ**（"one ExecPlan at a time"）。
> **MR は構成図を変えない**（既存 `ClothingItem` へのフィールド追加と
> `hybrid_search` への引数追加のみで、コンポーネント／ポート／アダプタ／
> データストア／外部サービスの増減が無い）ため、本ドキュメントの更新は
> マイルストーンサマリとロードマップに限る。**将来のマイルストーンで
> 構成図に入る予定の新規要素**（各 ExecPlan 起票時に図へ反映すること）:
> `domain/billing/`（CoinWallet + CoinTransaction 台帳、MV）、RevenueCat
> webhook 入力アダプタ（MW）、`adapters/ebay.py` + `tools/search_ebay.py`（MZ）、
> `ImageGenPort` + 機微データ変換層 + Nano Banana アダプタ（NB、**既存 try-on も経由**）、
> 誌面合成エンジン（NA、生成モデル呼び出しゼロ）、Android/iOS クライアント（MX）、
> アカウント削除カスケード（NE）。

> **ME completion sync (2026-06-24):** ME-1…ME-7 are implemented and locally
> verified. The diagrams below include the two-phase candidate-selection gate,
> gender/child context, shared-gallery reads, owner metadata editing, and the
> owner-scoped completed-run History gallery. MD is unblocked to resume.
>
> **Agent-flow recovery (2026-06-21):** Production `/internal/run-session` again
> runs real ADK agents. Propose uses the orchestrator/ClosetAgent tree with
> generation physically withheld; after selection, generate runs StylingAgent
> with `style_synthesizer`. Adult/child primary-agent smokes and rendered browser
> E2E passed; the former fixed Python production driver is fallback-only.
>
> **Local shared-data durability (2026-06-24):** Firestore emulator state is
> snapshotted to the named `gen-fashion_firestore-data` volume and imported on
> startup. The shared seed now contains 3×70 items; container recreation restored
> all 3 metadata docs and 210 item docs without reseeding.
>
> **MK implemented (2026-07-03):** Assisted Coordinate mode
> (`docs/plans/20260703-mk-assisted-coordinate-mode.md`) is implemented and
> locally verified: `POST /sessions/{id}/assist` (1-3 own READY anchors),
> ADK assisted propose with the new `search_rakuten` tool plus deterministic
> Rakuten fallback, `POST /closet/import-suggestion` (save as `INTERESTING`),
> closet `ownershipStatus` (`OWNED`/`INTERESTING`) across Firestore/ES/UI, and
> Flutter mode toggle + anchor picker + mixed candidate cards. fastapi 106 /
> adk 57 / flutter 25 tests + rules 7 pass; M5 and MK smokes reach `COMPLETED`,
> including `--require-rakuten` with live Rakuten candidates. The earlier 403
> was the migrated endpoint requiring `Origin`/`Referer` headers
> (`RAKUTEN_APPLICATION_URL`), not invalid keys; the flow still degrades to
> anchor/closet-only proposals when Rakuten is unavailable.

> **生成日:** 2026-06-08
> **最終同期:** 2026-07-03 — **MK（Assisted Coordinate Mode, Phase 2 Web）実装完了・ローカル検証済み（冒頭の MK note 参照）。** Prior: 2026-06-30 — **Security hardening follow-up（`docs/plans/20260630-security-hardening-followup.md`）で既存構成の防御設定を更新。** Cloud Run → Compute Engine ES は引き続き Direct VPC egress だが、ES VM は network tag `gen-fashion-es` を持ち、`allow-es-from-cloudrun`（priority 800, source `10.146.0.0/20`, tcp:9200）と `deny-es-other-internal`（priority 900, source `10.128.0.0/9`, tcp:9200 deny）で default VPC の broad internal allow を上書きする。ES HTTPS は `verify_certs=False` ではなく、`:9200` で提示される leaf certificate の SHA-256 fingerprint を `ELASTICSEARCH_SSL_ASSERT_FINGERPRINT` で pin する。FastAPI CORS は `CORS_ALLOW_ORIGINS` で Firebase Hosting domains に制限する。GitHub Actions WIF は `RanArino/gen-fashion` の `refs/heads/main` のみに制限し、Firebase Web API key は Hosting domains + localhost dev referrer に制限済み。Prior: 2026-06-27 — **MD Milestone B のプライベート接続を Serverless VPC Access connector → Direct VPC egress に変更（ハッカソン低コスト化、ADL-023 改訂）。** Cloud Run → Compute Engine ES の閉域経路は connector ではなく Direct VPC egress（`--network`/`--subnet` + `--vpc-egress=private-ranges-only`）で実現する。connector のアイドル固定費（最小 e2-micro×2）を排除しつつ「ES VM は外部 IP なし・`tcp:9200` は Cloud Run egress サブネットレンジのみ」という閉域姿勢は維持。ES VM は `pd-standard` 30GB + **静的内部 IP**、停止運用 + 任意の `Asia/Tokyo` 深夜停止スケジュールでコスト最小化。**構成図上は `Serverless VPC Access connector` ノードを削除し、Cloud Run → ES を Direct VPC egress 経路として読み替えること。** Prior: 2026-06-27 — Milestone 0（デプロイ前パッチ）+ Milestone A（GCP 基盤: API 有効化・SA×3 + IAM・Firestore + rules・Firebase + Web app・R2 + Secret Manager）完了（MD-1 ✅ / MD-9 ✅、MD-2 🟡）。Prior: 2026-06-21 — **デプロイ前ローカル実機検証で実バグ3件を発見・修正**（`docs/plans/20260621-md-phase1a-local-verification-checklist.md`）。(1) 内部 worker base-URL 混在が `make dev` でも実害（アップロード→READY が常時 404）→ MD-8 の base-URL 分離ローカル分を先行着手（`FASTAPI_INTERNAL_BASE_URL`）。(2) Firestore がバックエンドの Vertex プロジェクト（`your-project-id`）にバインドされフロント/Auth（`gen-fashion-local`）と名前空間分離 → `firestore_project_id`（Firebase プロジェクト）へ修正。(3) `closetId` が動的 `text` 化で SHARED_CLOSET 検索 0 件 → M2-9 マッピングに keyword 宣言を追加し再シード。修正後、fastapi pytest 59 / adk pytest 28 / flutter clean、M5 コーデ smoke + ブラウザ E2E が `COMPLETED` + **実 Nano Banana 画像**（§8 #2–#4 参照）。同日是正: 埋め込みを `gemini-embedding-001`＋**テキスト埋め込み**（インデックスもクエリも同一空間）に修正し、`--with-embeddings` で 90×768次元 + kNN 意味検索を確認（MD-10 de-risk）。ADK タイムアウトを config 化（45→90）し SSE 上限を 150 に整合 → 主LLM経路で COMPLETED。Prior: 2026-06-15 — **MD（Phase 1a Production Deployment & Hardening）起票**（`docs/plans/20260615-md-phase1a-production-deployment.md`、MD-1…MD-14 🟡 In progress）。ローカル検証済みの Phase 1a スタックを Google Cloud へデプロイする計画: Compute Engine ES + Serverless VPC Access connector（ADL-023、M1-3 完了）、フル vector seed（`--with-embeddings`、M3-2）、Cloud Run ×2 + Secret Manager + OIDC（ADL-024、M2-5 ゲート）、Vertex AI 上の Nano Banana 実生成（M4-7/M5-6）、Firebase Hosting（ADL-025）。計画中に判明した配線課題: `ADK_INTERNAL_BASE_URL` が run-session と process-upload で混在（worker ルートは `fastapi-service` 実装だが adapter は ADK URL を参照）→ MD-8 で `FASTAPI_INTERNAL_BASE_URL` を分離。**M6（LINE, Phase 1b）には着手しない。** Prior: 2026-06-14 — M5 完了（`docs/plans/20260612-m5-coordination-flow-accordion-ui.md`）。FastAPI `/sessions`、ADK `/internal/run-session`、`agentEvents` 書き込み、SSE polling stream、Flutter Coordination/Accordion UI は実装済み。review hardening として final SSE drain、cursor event reads、ADK trigger failure compensation、ADK internal-secret guard、selected shared-closet filtering、ADK status sequencing を追加済み。local Docker/API smoke と rendered Flutter Web browser E2E は authenticated `SHARED_CLOSET` session → Accordion event evidence → `COMPLETED` result image まで通過。
> **ベース:** [req-phase01.md](req-phase01.md) / [req-phase02.md](req-phase02.md) / [req-phase03.md](req-phase03.md)（仕様の source of truth）・[feature-matrix-phase01.md](feature-matrix-phase01.md) / [feature-matrix-phase02.md](feature-matrix-phase02.md) / [feature-matrix-phase03.md](feature-matrix-phase03.md)（実装状況）
> **目的:** アーキテクチャ／システム構成を可視化し、**既に実装済みのコード**と**これから実装予定のコード**の境界を明確に強調する。

---

## 凡例 (Legend)

このドキュメントの全図は、コードの**実在状態**で色分けする。「ファイルが存在する」ことと「動作する」ことを区別する点が要点。

| 表記 | 意味 | コードの状態 |
|---|---|---|
| 🟩 **Done** | E2E で動作する実装済み機能 | 実装あり・検証済み |
| 🟨 **WIP** | 進行中／一部のみ確定 | 局所的に実装、残りは保留 |
| 🟧 **Stub**（橙・破線） | **スケルトンのみ**。ファイルは存在するが `NotImplementedError` / `throw Error("Implement in M…")` / `501` を返す | **これから実装予定** |
| ⬜ **Not started**（灰・破線） | コードが存在しない | **これから実装予定** |

```mermaid
flowchart LR
  A["🟩 Done<br/>動作する"] --> B["🟨 WIP<br/>進行中"] --> C["🟧 Stub<br/>骨組みのみ"] --> D["⬜ Not started<br/>未着手"]
  classDef done fill:#c8e6c9,stroke:#2e7d32,color:#1b5e20;
  classDef wip fill:#fff3cd,stroke:#f9a825,color:#795548;
  classDef stub fill:#ffe0b2,stroke:#e65100,color:#bf360c,stroke-dasharray:5 3;
  classDef todo fill:#eceff1,stroke:#90a4ae,color:#455a64,stroke-dasharray:6 3;
  class A done; class B wip; class C stub; class D todo;
```

> **🟧 Stub と ⬜ Not started はどちらも「これから実装予定」**である。違いは、M0 で骨組み（ポート IF・空のユースケース・空のエージェント）まで先行配置済みか否か。M5 は session/ADK/SSE/Flutter UI と rendered browser E2E まで完了。M3 は local で実装完了（フル vector seed のみ deployment 待ち）。M4 は Python ADK で実装完了（ローカル ADK Web UI / api_server で稼働）。

---

## マイルストーン別 実装サマリ

| Milestone | 内容 | Phase | 状態 |
|---|---|---|---|
| **M0** | プロジェクト基盤・ローカル開発環境 | 1a | 🟩 **Done** |
| **M1** | PoC & インフラ検証（画像生成・ADK イベント・ES） | 1a | 🟩 Done（M1-3 ES の GCE デプロイ部分のみ 🟨 WIP） |
| **M2** | 認証 & クローゼット管理（Web） | 1a | 🟩 **Done**（E2E 検証済み） |
| **M3** | 共有デモクローゼット | 1a | 🟩 **Done（local）**（seed script / SharedClosetSearchAdapter / attribution UI 実装済み。既存150件を保持してトップス/ボトムス60件を追加し、3クローゼットを210件・70/70/70でlive seed済み。Firestore emulatorはnamed volume `gen-fashion_firestore-data`からimport/exportし、コンテナ再作成後も再seedなしで復元確認済み 2026-06-24。フル vector seed（GCE ES）のみ deployment 待ち） |
| **M4** | ADK エージェント中核 | 1a | 🟩 **Done（local）**（2026-06-11: Python ADK 再構築完了（ADL-022・TS 骨組み削除）。orchestrator + 2 sub-agents + 4 tools が `adk api_server`/Web UI でローカル稼働、M3 シード済み `SHARED_CLOSET` に対する委譲 → `search_closet`（attribution 付き）→ `style_synthesizer`（collage fallback）E2E 確認、pytest 17 passed。Nano Banana 生成パスは free-tier quota の都合で fallback のみ実証） |
| **M5** | コーディネートフロー & Accordion UI | 1a | 🟩 **Done**（FastAPI session routes/repository/use cases、ADK run endpoint/event writer、SSE polling stream、Flutter Coordination/Accordion UI 実装済み。local API/SSE smoke と rendered browser E2E は `COMPLETED` まで検証済み） |
| **ME** | Pre-Deployment Experience & Domain Hardening | 1a | 🟩 **Done**（ME-1…ME-7 実装・ローカル検証完了。性別/child 伝播、必須候補選択ゲート、トレース/結果分離、共有/履歴ギャラリー、自分のメタデータ編集。履歴の weather / duplication 拡張は将来。） |
| **MD** | Phase 1a Production Deployment & Hardening | 1a | 🟨 **WIP（ME gate closed; resume next）**（`docs/plans/20260615-md-phase1a-production-deployment.md`、MD-1…MD-14。Milestone 0/A 完了（MD-1/MD-9 ✅）。GCE ES + Cloud Run **Direct VPC egress**（ADL-023、connector 不採用）、フル vector seed、Cloud Run ×2、Secret Manager + OIDC、Vertex AI Nano Banana、Firebase Hosting。） |
| **MF** | CI/CD（Continuous Delivery） | 1a | ⬜ **Planned（tracking only, no ExecPlan yet）**（MF-1…MF-6。GitHub Actions + Workload Identity Federation で MD の手動デプロイを自動化: CI ゲート（per-service tests + image build）+ CD（Artifact Registry → Cloud Run ×2 + Firebase Hosting）+ デプロイ後スモーク/ロールバック。req §19 / ADL-030–032。**MD 依存**、ExecPlan は MD 完了後。） |
| **MK** | Assisted Coordinate Mode（Web） | 2 | 🟩 **Done（local, 2026-07-03）**（`docs/plans/20260703-mk-assisted-coordinate-mode.md`、MK-1…MK-8 実装・ローカル検証済み。1-3 own anchor clothes、`search_rakuten` tool + fallback、save suggestion as `INTERESTING`、change to `OWNED`、Interesting READY items reusable in closet Coordinate。live Rakuten 出力も検証済み（403 の原因は `Origin`/`Referer` ヘッダー必須化。Rakuten 不通時は anchor-only degradation）。） |

### Phase 3（2026-08-06 起票・差別化 / 課金 / モバイル、2026-08-07 締切確定）

詳細は [feature-matrix-phase03.md](feature-matrix-phase03.md)。**14 マイルストーン**。
締切 **2026-09-30** に対し、着手順と切り捨て順は req §0.4 / ADL-051 で固定済み
（`MY-0 → MR → MX → MV+MW → NE → MY →（提出）→ MS → NA`。切り捨ては
`ND → MZ → NB → NC残り → MT → MU-4` の順に**下から**）。

| Milestone | 内容 | 依存 | 状態 |
|---|---|---|---|
| **MY-0** | 外部アカウント整備（Apple/Play/RevenueCat + 課金アイテム承認） | — | ⬜ Planned（**優先度1・着手日が全て**。コードなし。MW-6 のサンドボックス購入の隠れた前提） |
| **MR** | 意図タグ語彙・付与 UI・`hybrid_search` 読み口・on/off 検証 | — | 🟨 **WIP（MR-1…MR-7 のうち6行 ✅、MR-3 のみ残）**（`docs/plans/20260806-mr-intent-tag-capture-and-ranking.md`、Milestone A/B/C 全完了・2026-08-08。**リリースゲート MR-6 は通過**: 同一クローゼット・同一クエリで boost on/off により候補順（上位N の顔ぶれ含む）が変わることを、ライブ Elasticsearch に対する再実行可能な証跡（べき等な再実行込み）で確認済み。`ownership_status`（書かれるが誰も読まない）の再発は回避できた。**残る唯一の未決事項は MR-3**: API 側（`intentTags` の PATCH・Firestore/ES への反映・不正値の 400 拒否）はライブ round trip で確認済みだが、Flutter 側の付与 UI は `flutter analyze`/`flutter test` でのみ検証されており、本リポジトリにブラウザ自動化ツール（Playwright/Selenium/CDP）が存在しないため、チップ・キャプション・上限到達ヒントの**ピクセル/クリックレベルでの表示確認は未実施**。詳細は `feature-matrix-phase03.md` MR-3 行を参照。） |
| **MS** | セッション意図セレクタ（クエリ時シグナル） | MR | ⬜ Planned |
| **MT** | 自己発見ミラーリング（LLM 呼び出しゼロ） | MR | ⬜ Planned（**切り捨て線の下**） |
| **MU** | アプリ内 事後フィードバック（3択） | — | ⬜ Planned（**MU-1…3 は NA の valence 軸供給源＝硬依存**、ADL-049。MU-4 の加点のみ切り捨て線の下） |
| **MV** | コイン台帳 + debit ゲート + サインアップ付与（新 `domain/billing/`） | — | 🟩 Done 2026-08-11（`docs/plans/20260811-mv-coin-wallet-ledger-and-debit-gate.md`。**ただし稼働スタックでの実行は未検証** — 単体/ルートテストのみ。Firestore トランザクションは fake で検証しており、実 Firestore での競合時リトライ挙動は未確認。**debit 確定点 = `SelectCandidatesUseCase.execute`**、`ref_id = session_id`、ADK 起動失敗時は補償クレジット。ADL-041 改訂。新規アカウントに生成4回分を台帳経由で1回付与、ADL-048。**サーバー側にサインアップ契機が存在しない**ため、付与は初回ウォレット操作時の遅延発行（`ref_id = "signup:{user_id}"`、冪等性により再発行は no-op）。残高不足は **HTTP 402**（日次上限の 429 と伝送層で区別、req §5.1）。新規コレクション `wallets` / `wallets/{uid}/transactions`、新規 port `WalletRepositoryPort` + Firestore/in-memory アダプタ。外部サービス・デプロイ単位の追加なし） |
| **NE** | アカウント削除カスケード + 台帳匿名化 | — | 🟨 WIP（`docs/plans/20260811-ne-account-deletion-and-data-retention.md`、**現在の実装対象**。Firestore / R2 / Elasticsearch / **Firebase Auth** を跨ぐ削除。**ストア審査ブロッカー**。ADL-050 の台帳保持は、`wallets/{uid}/transactions/*` という**パス自体が本人を特定する**ため、フィールド上書きでは達成できない → 新コレクション `ledger_anonymized/{surrogate}/transactions/*` へ複製し元subtreeを削除。設計上の注意: `sessions` は**ユーザー配下ではなく `userId` フィールドで絞る最上位コレクション**であり、`users/{uid}` の再帰削除では取り残される。`agentEvents` は親doc削除で消えない） |
| **MW** | RevenueCat IAP + 署名検証 webhook | MV, MX, MY-0 | ⬜ Planned（クライアント SDK の申告は付与根拠にしない、ADL-042。**初回提出に同梱**＝消費型 IAP は初回バイナリと同時審査が必要、ADL-051） |
| **MX** | モバイル基盤（Android/iOS） | — | 🟨 WIP（`docs/plans/20260808-mx-mobile-platform-bootstrap.md`。**Milestone A 完了 2026-08-11** — `flutter-web-app/` に `android/`・`ios/` を追加済み、ADL-044 どおり新パッケージは作らず既存パッケージに同居。`lib/` は無変更、`flutter test` 75件パス。残り: MX-2 の Firebase コンソール登録（開発者の手作業）、Milestone B（実機検証、Android SDK と完全な Xcode の整備待ち）。**Milestone A の成果物はネイティブビルド未実行のため未検証**であり、MX-5 はその初回実行を兼ねる） |
| **MY** | ストア提出準備・内部配信 | MX, MY-0, NE | ⬜ Planned（審査待ち時間は工数で短縮できない。MY-2 の開示には**削除後の台帳匿名保持**も含める、ADL-050） |
| **MZ** | eBay アダプタ + `search_ebay`（共有 `ProductResult` 形状） | — | ⬜ Planned（**切り捨て線の下**。実装前に画質スパイク。使えなければ「検証の結果 非採用」で閉じる。port 抽出はまだしない、ADL-043） |
| **NA** | マンスリー誌・無料4スタイル合成（**生成モデル呼び出しゼロ**） | MR, **MU-1…3** | ⬜ Planned（既存 `final_result` 画像のサーバー側合成。既存 `image_generation.generate` は collage 禁止プロンプトのため流用不可、ADL-045。**感情軸 = intent の静的 arousal × フィードバック valence**、ADL-049） |
| **NB** | マンスリー誌・有料1スタイル生成 | NA, MV | ⬜ Planned（**切り捨て線の下**。`ImageGenPort` + 機微データ変換層、adapter は Nano Banana 単一。**既存 try-on も同じ変換層を経由**（phase 3 では経路集約のみ・ペイロード不変）、ADL-046） |
| **NC** | 誌面シェアのプライバシー死守線 | NA | ⬜ Planned（**NC-2/3/4 は NA と同時、残りは切り捨て線の下**。`PRIVATE_ONLY` は実行時フィルタでなく**型で**外部経路に到達不能、ADL-040。最小サブセットすら間に合わない場合、NA は**エクスポート経路を持たずに**出す） |
| **ND** | アフィリ確定購入によるコイン付与 | MV | ⬜ Planned（**切り捨て線の最下**。帰属取得可否が未検証。不可なら「非採用」で閉じ、他は無影響） |

**現在地:** Phase 1a は **ME（ME-1…ME-7）までローカル検証完了**。ME-3/ME-6 の must-fix は閉じ、次は **MD（本番デプロイ）を再開**する。MD 完了後に **MF（CI/CD）** を別 ExecPlan として起票し、MD の手動デプロイを GitHub Actions + WIF で自動化する（req §19、追跡のみ）。履歴の weather / duplication 拡張は将来。Phase 2 Web の Assisted Coordinate（MK）は実装・ローカル検証済み（live Rakuten 込み）。

**ME 実装追加（implemented and locally verified）:**
- **入力アダプタ（routes）:** `POST /sessions/{id}/select`（候補確定 → generate フェーズ起動）、`GET /sessions`（認証ユーザーの完了履歴、`completedAt` 降順）、`GET /shared-closets` ＋ `GET /shared-closets/{closetId}/items`（共有クローゼット閲覧、読み取り専用・バックエンド経由）、`PATCH /closet/items/{id}`（自分のアイテムの検索用メタデータ編集、ADL-028）。
- **ユースケース:** `SelectCandidatesUseCase`、`ListSharedClosets`/`ListSharedClosetItems`、`UpdateClosetItemMetadataUseCase`。
- **状態 / イベント:** `sessions/{id}.proposedCandidates`（新フィールド）、SSE `session.proposed`（`PROPOSING` 一時停止で候補を配信）、`selectedItems` が生成ゲートの必須入力に昇格。`ADK /internal/run-session` に `phase`（propose / generate）＋ `selectedItems` を追加し **2回の ADK agent 実行**へ分割（propose の agent tree から `style_synthesizer` を除外して req §3「同意なき自動生成禁止」を構造的に担保）。
- **データプレーン:** `gender`（keyword）を ES `clothing_items` と Firestore `users/{uid}/closet/{itemId}` / `shared_closet/{itemId}` / セッションの `userPreference` に追加。共有はシード時ヒューリスティック付与、個人は分析時付与＋ギャラリー編集（ADL-026/ADL-028）。生成プロンプトに着用者の性別・年代（adult/child）を渡す（ADL-026）。

---

## 1. システム構成図（コンテナ / デプロイ）

req §9.1 の 2 コンテナ構成を、外部サービス・データストアと合わせて示す。色は各要素の現状。

```mermaid
flowchart TB
  subgraph client["クライアント"]
    flutter_auth["Flutter Web: 認証 + クローゼット管理UI<br/>(flutter-web-app/lib/auth, /closet)"]
    flutter_acc["Flutter Web: Coordination + Accordion + 結果UI + History<br/>(M5/ME Done)"]
    flutter_assisted["Flutter Web: Assisted Coordinate + ownership UI<br/>(MK Done local)"]
  end

  subgraph cloudrun["Google Cloud Run"]
    subgraph fastapi["fastapi-service (Python/FastAPI) — 稼働中"]
      r_closet["/closet/* + PATCH metadata (M2/ME)"]
      r_import["/closet/import-suggestion + ownership status (MK)"]
      r_internal["/internal/tasks/process-upload (M2-5)"]
      r_session["/sessions/* (create/list/source/select/stream)"]
      r_assist["/sessions/{id}/assist (MK)"]
      r_shared["/shared-closets/* gallery reads"]
      r_wallet["/wallet (MV) 🟩"]
    end
    subgraph adk["adk-agent-service (Python ADK・ADL-022) — FastAPI wrapper + ADK app"]
      orch["StylingOrchestratorAgent + sub-agents (M4)"]
    end
  end

  subgraph data["データストア / 外部"]
    fs["Firestore<br/>(users, closet, sessions, agentEvents,<br/>wallets + wallets/{uid}/transactions ← MV,<br/>ledger_anonymized ← NE 計画中)<br/>local: gen-fashion_firestore-data 🟩"]
    es["Elasticsearch<br/>(clothing_items, ローカルDocker)"]
    r2["Cloudflare R2 / ローカルMinIO<br/>(服画像)"]
    ct["Cloud Tasks / LocalHttpTaskQueue"]
    gem_an["Gemini 2.0 Flash (画像分析・Embedding)"]
    gem_img["Nano Banana (コーデ画像生成)"]
    rakuten["Rakuten Ichiba API / Affiliate<br/>(MK adapter/tool implemented; live verified)"]
    fauth["Firebase Authentication"]
    shared_seed["scripts/seed_shared_closet/run_seed.py<br/>(live seed 済み: 3クローゼット210件; フル vector seed は deployment 待ち)"]
  end

  flutter_auth -->|"Firebase ID Token"| fastapi
  flutter_auth -->|"署名付きPUT (直接)"| r2
  flutter_auth -->|"realtime listener"| fs
  flutter_auth --- fauth
  flutter_acc -.->|"SSE (M5-9)"| r_session
  flutter_acc -->|"history reads (ME-7)"| r_session
  flutter_acc -->|"gallery reads"| r_shared
  flutter_assisted -.->|"assist proposal + selection"| r_assist
  flutter_assisted -.->|"save suggested item"| r_import
  flutter_assisted -->|"ownership updates"| r_closet

  r_closet --> fs
  r_closet --> r2
  r_import -.-> fs
  r_import -.-> r2
  r_import -.-> es
  r_closet -->|"enqueue"| ct
  ct --> r_internal
  r_internal --> gem_an
  r_internal --> es
  r_internal --> fs
  shared_seed -.-> r2
  shared_seed -.-> es
  shared_seed -.-> fs

  r_session -.-> adk
  r_assist -.-> adk
  r_shared --> es
  r_shared --> fs
  orch -.-> gem_an
  orch -.-> gem_img
  orch -.-> es
  orch -.-> fs
  orch -.-> rakuten

  classDef done fill:#c8e6c9,stroke:#2e7d32,color:#1b5e20;
  classDef wip fill:#fff3cd,stroke:#f9a825,color:#795548;
  classDef stub fill:#ffe0b2,stroke:#e65100,color:#bf360c,stroke-dasharray:5 3;
  classDef todo fill:#eceff1,stroke:#90a4ae,color:#455a64,stroke-dasharray:6 3;

  class flutter_auth,flutter_acc,flutter_assisted,r_closet,r_import,r_internal,r_session,r_assist,r_shared,fs,r2,ct,gem_an,fauth,shared_seed,adk,orch,rakuten done;
  class es,gem_img wip;
```

**読み取りポイント:**
- 🟩 **動く経路**: Flutter（認証＋クローゼット）→ fastapi `/closet` → R2 / Firestore / Cloud Tasks → `/internal` worker → Gemini 分析 + ES インデックス。これが M2 で E2E 検証済みの幹線。
- 🟩 **共有クローゼット**: seed script / shared search adapter / attribution UI は実装済み。ローカルは210件（70/70/70）をlive seedし、Firestore volumeからのコンテナ再作成復元も確認済み。GCE ES への full vector seedのみ未完了。
- 🟩 **エージェント中核（M4）**: `adk-agent-service` は Python ADK で実装済み・ローカル稼働（`adk web` / `adk api_server`、コンテナも healthy）。`search_closet` は ES の実データ（M3 シード含む）を返し、`style_synthesizer` は MinIO/R2 に結果画像を保存する。ADK が自前で発行した署名付き MinIO/R2 URL は内部 storage key として再取得できるため、Compose コンテナ内でも `localhost:9000` URL に依存しない。
- 🟩 **Nano Banana 画像生成**: `style_synthesizer` の生成呼び出しは実装済み。**2026-06-21 のローカル検証で Vertex AI（SA = プロジェクト `your-project-id`）の `gemini-2.5-flash-image` で実生成を確認**（コーデ画像 ~1.15 MB、`modelUsed=gemini-2.5-flash-image`、collage fallback ではない）。以前の「ローカルは free-tier quota の都合で collage のみ」という制約は解消。本番（MD-11）はモデル可用リージョン + 課金で再確認する。2026-07-06 以降、collage fallback は完成済みコーディネートとして保存せず、画像生成が retry 後も失敗した場合はセッションを ERROR にする。
- 🟩 **M5 Done**: `/sessions/*`、ADK `/internal/run-session`、`agentEvents` 書き込み、SSE、Accordion UI は実装済み。review hardening で SSE terminal race、orphaned `SEARCHING`、unbounded stream、unprotected ADK internal route、shared-closet picker filtering、ADK/FastAPI status-sequence mismatch を修正済み。local API/SSE smoke と rendered browser E2E は authenticated `SHARED_CLOSET` session → `COMPLETED` result まで通過。
- 🟩 **MK Done (local)**: Assisted Coordinate は実装済み。`/sessions/{id}/assist`、`/closet/import-suggestion`、Rakuten `search_rakuten` tool + deterministic fallback、closet `ownershipStatus`（`INTERESTING` / `OWNED`）が Firestore / ES / Flutter UI まで配線済み。Rakuten API 不通時は anchor/closet-only 提案へ degrade し、セッションを ERROR にしない。live Rakuten 出力も `--require-rakuten` smoke で検証済み（20260701 endpoint は `Origin`/`Referer` ヘッダー必須 — `RAKUTEN_APPLICATION_URL` から送出）。
- 🟨 ES はローカル Docker では動作。GCE VM + VPC + Cloud Run プライベート接続はデプロイ期に延期（M1-3）。

---

## 2. ヘキサゴナル ポート & アダプタ マップ

req §5 / §6 の Ports & Adapters を、実コードの状態で塗り分けたもの。**橙破線＝骨組み（実装予定）**が一目で分かる。

```mermaid
flowchart LR
  subgraph in["Input Adapters (handlers/)"]
    h_closet["closet_routes + PATCH metadata (M2/ME)"]
    h_import["closet_routes import-suggestion + ownership (MK)"]
    h_internal["internal_routes /process-upload (M2-5)"]
    h_session["session_routes create/list/source/select/stream (M5/ME)"]
    h_assist["session_routes assist mode (MK)"]
    h_shared["shared_closet_routes list/items (ME)"]
  end

  subgraph uc["Use Cases"]
    subgraph uc_closet["closet/"]
      u1["GetUploadUrl (6.7)"]
      u2["RegisterClothingItem (6.8)"]
      u3["ProcessUploadedItem (6.9)"]
      u4["DeleteClosetItem (6.10)"]
      u5["GetDownloadUrl (追加)"]
      u6["UpdateClosetItemMetadata (ME)"]
      u7["ImportSuggestedClosetItem (MK)"]
      u8["UpdateOwnershipStatus (MK)"]
    end
    subgraph uc_style["styling/"]
      s1["CreateSession (6.11)"]
      s2["SelectSource (6.2)"]
      s3["AnalyzeImage (6.1)"]
      s4["SearchCandidates (6.3)"]
      s5["GenerateCoordinate (6.5)"]
      s6["SelectCandidates (ME)"]
      s7["SharedClosetGallery (ME)"]
      s8["StartAssistedCoordinate (MK)"]
    end
  end

  subgraph out["Output Ports → Adapters"]
    p1["ClosetRepositoryPort → FirestoreClosetRepository"]
    p2["EmbeddingSearchPort → ElasticsearchEmbeddingRepository"]
    p3["ImageStoragePort → R2ImageStorageAdapter"]
    p4["TaskQueuePort → CloudTasks / LocalHttp"]
    p5["GeminiAnalysisPort → gemini_analysis"]
    p6["StylingRepositoryPort → FirestoreStyleSessionRepository"]
    p7["ClothingSearchPort → SharedCloset / Closet / Rakuten"]
    p8["ImageGenerationPort → image_generation_stub"]
    p10["SharedClosetGalleryPort → SharedClosetSearchAdapter"]
    p11["RakutenSearchPort / search_rakuten tool (MK)"]
  end

  h_closet --> u1 & u2 & u4 & u5 & u6 & u8
  h_import --> u7
  h_internal --> u3
  h_session --> s1 & s2 & s6
  h_assist --> s8
  h_shared --> s7
  u1 --> p3 & p1
  u2 --> p1 & p4
  u3 --> p3 & p5 & p1 & p2
  u4 --> p1 & p2 & p3
  u5 --> p3
  u6 --> p1 & p2
  u7 --> p1 & p2 & p3 & p6
  u8 --> p1 & p2
  s1 --> p6
  s3 --> p5 & p6
  s4 --> p7 & p2
  s5 --> p8 & p6
  s6 --> p6
  s7 --> p10
  s8 --> p1 & p6 & p11

  classDef done fill:#c8e6c9,stroke:#2e7d32,color:#1b5e20;
  classDef wip fill:#fff3cd,stroke:#f9a825,color:#795548;
  classDef stub fill:#ffe0b2,stroke:#e65100,color:#bf360c,stroke-dasharray:5 3;
  classDef todo fill:#eceff1,stroke:#90a4ae,color:#455a64,stroke-dasharray:6 3;

  class h_closet,h_import,h_internal,h_session,h_assist,h_shared,u1,u2,u3,u4,u5,u6,u7,u8,s1,s2,s3,s4,s5,s6,s7,s8,p1,p3,p4,p5,p6,p10,p11 done;
  class p2,p7 wip;
  class p8 stub;
```

> `ClothingSearchPort`(p7) は `SharedClosetSearchAdapter` が実装済み（署名付き共有画像 URL + attribution 返却）だが、`ClosetSearchAdapter` / `RakutenItemAdapter` は未作成（⬜）のため全体としては 🟨。MK の `search_rakuten` / Rakuten adapter（p11）は ADK 側に実装済み（credentials 無効時は unavailable として degrade）。`EmbeddingSearchPort`(p2) はキーワード検索まで実装済みだがベクトル/ハイブリッド検索の本番運用は ES デプロイ（M1-3）待ちで 🟨。

---

## 3. ADK エージェント構成（M4 — 🟩 実装済み・ローカル稼働）

req §7.1 のエージェントトポロジ。M4 ExecPlan（`docs/plans/20260609-m4-adk-agents-core.md`）で TS 骨組みを破棄し、**Python ADK（`google-adk` 2.1.0）** の `adk-agent-service/styling_app/` として実装完了（ADL-022、2026-06-11）。`adk web` / `adk api_server` が `styling_app` を `root_agent`（orchestrator）として公開し、各ツールは Tool Registry 経由でサブエージェントに配線される。本番では同じ factory から propose 用 root（生成ツールなし）と generate 用 StylingAgent（生成ツールあり）を構築し、両方を `runner.run_async` で実行する。

```mermaid
flowchart TB
  orch["StylingOrchestratorAgent (M4-1)"]
  closet["ClosetAgent (M4-2)"]
  styling["StylingAgent (M4-3)"]
  reg["Tool Registry (M4-4)"]
  t1["analyze_clothing_image (M4-5)"]
  t2["search_closet (M4-6)"]
  t3["style_synthesizer (M4-7)"]
  t4["ask_preference (M4-8)"]
  t5["search_rakuten (MK Done local)"]

  orch --> closet
  orch --> styling
  closet --> reg
  styling --> reg
  reg --> t1 & t2 & t3 & t4 & t5

  classDef done fill:#c8e6c9,stroke:#2e7d32,color:#1b5e20;
  classDef todo fill:#eceff1,stroke:#90a4ae,color:#455a64,stroke-dasharray:6 3;
  class orch,closet,styling,reg,t1,t2,t3,t4,t5 done;
```

---

## 4. フロー図① — クローゼット画像アップロード（🟩 M2: 実装済み・動作する）

req §6.7–6.9 / §8.4 / ADL-014。M2 で E2E 検証済みの実フロー。

```mermaid
sequenceDiagram
  autonumber
  participant F as Flutter Web 🟩
  participant API as fastapi /closet 🟩
  participant R2 as R2/MinIO 🟩
  participant FS as Firestore 🟩
  participant Q as Cloud Tasks 🟩
  participant W as /internal worker 🟩
  participant G as Gemini Flash 🟩
  participant ES as Elasticsearch 🟨

  F->>API: GET /closet/upload-url (Firebase ID Token)
  API->>API: 上限(MAX_CLOSET_IMAGES)検証
  API-->>F: 署名付きPUT URL + item_id
  F->>R2: PUT 画像 (直接アップロード, CORS)
  F->>API: POST /closet/items/{id}/complete
  API->>FS: placeholder {status: PROCESSING}
  API->>Q: enqueue ProcessUploadedJob
  Q->>W: POST /internal/tasks/process-upload
  W->>R2: 画像bytes取得
  W->>G: 構造化分析 + Embedding
  W->>FS: 更新 {status: READY, tags, category…}
  W->>ES: clothing_items に upsert
  FS-->>F: realtime listener で READY 反映
```

---

## 5. フロー図② — コーディネート提案（🟩 ME 選択ゲートまで Done）

req §6.1–6.5 / ADL-011 / ADL-020 / ADL-021 / ADL-027。アプリの
`/internal/run-session` は、人間の選択を境に2回の実 ADK run を起動する。
propose は orchestrator → ClosetAgent の委譲と LLM が作った検索文で候補を
集めるが、agent tree に生成ツールがない。generate は選択後に StylingAgent
を起動し、選択済み URL・gender・wearer_age で画像を生成する。各 ADK event
は `normalize_adk_event` から Firestore に保存される。固定 Python 検索/生成は
各 phase が結果を返せなかった場合だけの保険である。

```mermaid
sequenceDiagram
  autonumber
  participant F as Flutter (Accordion/A2UI) 🟩
  participant API as fastapi /sessions 🟩
  participant ADK as adk-agent-service 🟩
  participant FS as Firestore 🟩
  participant ES as Elasticsearch 🟨
  participant IMG as Nano Banana 🟧

  F-->>API: POST /sessions (好み入力済み)
  API-->>FS: sessions/{id} {status: SOURCE_SELECTING}
  F-->>API: POST /sessions/{id}/source (SHARED_CLOSET 等)
  API-->>ADK: POST /internal/run-session (直接HTTP, ADL-020)
  ADK-->>API: 202 Accepted
  Note over ADK: phase=propose: Runner(orchestrator)<br/>生成ツールなし
  ADK-->>ADK: LLM が ClosetAgent へ委譲
  ADK-->>ES: LLM 作成の garment description で search_closet
  ADK-->>FS: normalized agentEvents (ADL-021)
  ADK-->>FS: status=PROPOSING + proposedCandidates
  API-->>F: SSE session.proposed + 候補カード
  F-->>API: POST /sessions/{id}/select (selectedItemIds)
  API-->>ADK: phase=generate + selectedItems
  Note over ADK: phase=generate: Runner(StylingAgent)<br/>selected URLs + gender + wearer_age
  ADK-->>IMG: LLM が style_synthesizer を呼び画像生成
  ADK-->>FS: sessions/{id} {status: COMPLETED, styleResult}
  loop event polling → SSE (ADL-011)
    API-->>F: GET /sessions/{id}/stream で Accordion 配信
  end
```

---

## 6. 実装ロードマップ（依存関係）

```mermaid
flowchart LR
  M0["M0 基盤"] --> M1["M1 PoC/インフラ"]
  M0 --> M2["M2 認証+クローゼット"]
  M1 --> M2
  M2 --> M3["M3 共有クローゼット"]
  M1 --> M4["M4 ADKエージェント"]
  M2 --> M4
  M3 --> M5["M5 コーデフロー+Accordion"]
  M4 --> M5
  M5 --> ME["ME プレデプロイUX/硬化 (Phase 1a)"]
  ME --> MD["MD 本番デプロイ (Phase 1a)"]
  M5 --> MK["MK Assisted Coordinate (Phase 2 Web)"]

  MK --> MR["MR 意図タグ + 読み口 (P3)"]
  MR --> MS["MS 意図セレクタ"]
  MR --> MT["MT 自己発見ミラーリング"]
  MR --> NA["NA 無料誌 4スタイル合成"]
  MK --> MU["MU-1…3 事後フィードバック"]
  MU --> NA
  MK --> MV["MV コイン台帳 + debit gate"]
  MY0["MY-0 外部アカウント整備"] --> MW["MW RevenueCat IAP"]
  MY0 --> MY["MY ストア提出準備"]
  MV --> MW
  MV --> NB["NB 有料1スタイル生成"]
  MV --> ND["ND アフィリ確定購入付与"]
  MD --> MX["MX モバイル基盤 (Android/iOS)"]
  MX --> MY
  MX --> MW
  MK --> NE["NE アカウント削除"]
  NE --> MY
  NA --> NB
  NA --> NC["NC シェア死守線"]
  MK --> MZ["MZ eBay アダプタ"]

  classDef done fill:#c8e6c9,stroke:#2e7d32,color:#1b5e20;
  classDef wip fill:#fff3cd,stroke:#f9a825,color:#795548;
  classDef stub fill:#ffe0b2,stroke:#e65100,color:#bf360c,stroke-dasharray:5 3;
  classDef todo fill:#eceff1,stroke:#90a4ae,color:#455a64,stroke-dasharray:6 3;
  classDef cut fill:#fafafa,stroke:#bdbdbd,color:#9e9e9e,stroke-dasharray:2 4;
  class M0,M2,M3,M4,M5,MK,MV done; class M1,ME,MD,MR,MX,NE wip;
  class MS,MU,MW,MY,MY0,NA todo;
  class MT,MZ,NB,NC,ND cut;
```

**次の一手:** ME-1…ME-7 と must-fix（ME-3/ME-6）は完了したため、**MD（`docs/plans/20260615-md-phase1a-production-deployment.md`）を再開する**。MK（Assisted Coordinate）は実装・ローカル検証済み（live Rakuten credentials のみ未検証）。履歴の weather / duplication 拡張は将来対応とする。

**Phase 3 の着手順（2026-08-07 改訂・締切 2026-09-30）:** 着手順は `MY-0 → MR → MX → MV+MW → NE → MY →（初回提出）→ MS → NA`、切り捨ては `ND → MZ → NB → NC残り → MT → MU-4` の順に**下から**（req §0.4 / ADL-051）。**MY-0 を先頭に置くのは、それが作業ではなく待ち時間だから** — 開発者プログラム登録とストア側の課金アイテム承認は数日〜数週かかり、後者は MW-6（サンドボックス購入）の隠れた前提でもある。**MR を実装の先頭に置くのは**、差別化仮説が成立するかを最小コストで判定できるためで、**MR-6 の順位変化証明が通らなければ MS / MT / NA-2（感情軸レイアウト）は前提から作り直しになる**。**初回提出に MV + MW を同梱する**のは、消費型 IAP が初回バイナリと同時審査を要するためで、後追いにすると 7.5 週の中に審査が2回直列に入る。ExecPlan があるのは **MR**（`docs/plans/20260806-mr-intent-tag-capture-and-ranking.md`、Milestone A/B/C 完了、MR-3 のみ残）と **MX**（`docs/plans/20260808-mx-mobile-platform-bootstrap.md`、着手前）の2件。MR-3 は API 側検証済み・UI 側は未ブラウザ検証という製品判断待ちの残課題であり、実装を伴わない検証待ちのため、MX の着手はこれをブロックしない。上図の `MD --> MX` は実装依存ではなく、モバイルが本番 API を叩く運用上の前提を示す。

---

## 8. 実装と要件の乖離メモ（可視化中に検出）

図と実コードを突き合わせる過程で、req と実装の不一致を検出した。#1 は M4 ExecPlan 起票時に解消済み。#2 は配線本番修正のローカル分が 2026-06-21 に着手済み（クラウド分は MD-8）。#3・#4 は 2026-06-21 のローカル実機検証で発見・修正した実バグ（詳細: `docs/plans/20260621-md-phase1a-local-verification-checklist.md`）。

1. ~~**`adk-agent-service` の言語スタック**~~ — **解消済み（2026-06-09, ADL-022）**: **Python ADK に統一**する決定を `req-phase01.md` ADL-022 に記録。現状の TS 骨組み（`src/*.ts`）は M4 ExecPlan（`docs/plans/20260609-m4-adk-agents-core.md`）で破棄・置換する。根拠は req §2/§6/§7、M1-4 の Python `runner.run_async()` PoC、ADL-021 の共有 `FirestoreStyleSessionRepository`、および既存 Python アダプタの再利用。

2. **`process-upload` worker の配置 + 内部 base URL の混在**: req §6.9 / §9.1 は当該 worker を `adk-agent-service` 配置と記述。実装は **`fastapi-service` の `/internal/tasks/process-upload`**（feature-matrix M2-5 も fastapi-service と明記）。**MD 起票時（2026-06-15）の追加発見:** `fastapi-service` の task adapter（`cloud_tasks_adapter.py` / `local_task_queue.py`）はこの worker URL を `ADK_INTERNAL_BASE_URL` から組み立てているが、同 var は run-session（ADK サービス向け、`adk_agent_run.py`）にも使われ **混在**している。ローカルでは worker タスクが ADK サービス（:3000、当該ルート無し）に向くため、本番ではミスルートする。**MD-8 で `FASTAPI_INTERNAL_BASE_URL` を分離して解消**（worker タスクは fastapi 自身の URL を、run-session は ADK URL を指す）。**2026-06-21 のローカル検証で、これは本番だけでなく `make dev` でも実害**（アップロード→READY が常時 404）と判明したため、**base-URL 分離のローカル分を先行着手**（`config.py` の `fastapi_internal_base_url` + `local_task_queue.py` + compose の `FASTAPI_INTERNAL_BASE_URL`）。OIDC / Cloud Tasks audience 等のクラウド分は引き続き MD-8。req のコンテナ責務記述との不一致自体は引き続き申し送り。

3. **Firestore データプロジェクトの取り違え**（2026-06-21 発見・修正）: 両サービスの Firestore クライアントが Vertex 用 `GOOGLE_CLOUD_PROJECT`（ローカルは `your-project-id`）でバインドしており、フロント/Auth の `gen-fashion-local` とエミュレータ名前空間が分離 → UI がクローゼット/セッションを参照できなかった。`firestore_project_id`（= Firebase プロジェクト）を両 config に追加し 3 つの firestore アダプタへ適用、adk compose に `FIREBASE_PROJECT_ID` を追加。本番は全プロジェクト同一のため no-op。

4. **`clothing_items` の `closetId` が動的 `text` マッピング**（2026-06-21 発見・修正）: `fastapi-service` の `ensure_index`（M2-9 正規マッピング）が `closetId`/`closetKind`/`imageUrl` を宣言しておらず、fastapi が seed より先にインデックスを作るため動的 `text` 化 → SHARED_CLOSET の `closetId` term フィルタが 0 件 → コーディネーションが `ERROR`。当該 3 フィールドを keyword で明示宣言（seed マッピングと整合）、reindex + 再シードで解消。

> #2–#4 は feature-matrix の status と矛盾しない（実装行は引き続き ✅）。本メモはドキュメント整合と再発防止のための申し送りで、#2 のクラウド配線本番修正は MD-8 が担当する。
