# MY-0 外部アカウント整備 — 手作業チェックリスト

Phase 3 の **MY-0**（`docs/feature-matrix-phase03.md` の MY セクション、
`docs/req-phase03.md` §7.2）を実行するための手順書。

**この文書の対象読者は開発者本人であり、AI エージェントではない。**
MY-0 はコードを一行も書かない。Apple / Google / RevenueCat の各コンソールに
人間がログインし、本人確認書類を提出し、承認を待つ作業だけで構成される。
エージェントが代行できる部分は存在しないため、feature matrix 上は「作業行」
として追跡しつつ、実体はこのチェックリストになる。

**なぜ最優先か:** 承認待ちは工数で短縮できない。着手日そのものがコストの全体で
あり、遅らせた日数はそのまま締切（2026-09-30）を削る。

---

## 0. 結論から — 今日やること

締切から逆算すると、**Google Play の本番公開は 8月中に登録を完了しないと
物理的に間に合わない**（理由は §4 の日程表）。以下の順で、今日中に §1 と §2 の
アカウント登録（支払いと本人確認書類の提出）まで進めること。

1. Apple Developer Program に登録（年額、本人確認1〜2日）
2. Google Play Console に登録（一回払い、本人確認あり）
3. 上記2件の承認を待つ間に RevenueCat プロジェクトを作成
4. 承認後、両ストアに消費型（consumable）コインパック商品を登録

---

## 1. Apple Developer Program 登録

**費用:** 年額 99 USD（日本の請求では 12,980 円）。個人・法人とも同額。
**待ち時間:** 個人アカウントなら本人確認は通常 24〜48時間。法人アカウントは
D-U-N-S ナンバー取得（約14日）が別途必要で、合計 2〜4週間。

> **判断が必要な点:** 個人と法人のどちらで登録するか。**個人を推奨する。**
> 法人は D-U-N-S 取得だけで2週間を消費し、締切まで51日しかない現状では
> その2週間が致命的。法人の利点（App Store 上に会社名を表示、チーム管理）は
> 初回リリースに必須ではなく、後から法人アカウントへ移行する道も残る。

### 手順

1. https://developer.apple.com/programs/enroll/ にアクセス
2. Apple ID でサインイン。**この Apple ID は二要素認証が有効である必要がある**
3. エンティティタイプで「個人 / 個人事業主（Individual / Sole Proprietor）」を選択
4. 本人確認書類を提出（運転免許証・パスポート等の政府発行 photo ID）
5. 年額 99 USD を支払う
6. 承認メールを待つ

### 完了判定

- Apple Developer アカウントのステータスが「有効（Active）」になっている
- https://appstoreconnect.apple.com/ にログインでき、「マイ App」が表示される

### 詰まったときの注意

「身分証確認中（identity verification in progress）」のまま数日放置される事例が
報告されている。**48時間を超えても動かない場合は放置せず、Apple Developer
サポートに問い合わせること** — 問い合わせ当日に承認された実例がある。待ち続ける
のが最も高くつく失敗パターン。

---

## 2. Google Play Console 登録

**費用:** 一回払い 25 USD（更新なし）。
**待ち時間:** 本人確認あり。個人アカウントなら D-U-N-S は原則不要
（法人アカウントを選ぶ場合は必要）。

### 手順

1. https://play.google.com/console/signup にアクセス
2. Google アカウントでサインイン（Firebase プロジェクト `animation-agent` と
   同じ Google アカウントを使うと後の紐付けが楽だが、必須ではない）
3. アカウント種別で「個人（Personal / 自分用）」を選択
4. 本人確認書類（運転免許証・パスポート・在留カード等）と住所確認情報を提出
5. クレジットカードで 25 USD を支払う
6. 承認を待つ

### 完了判定

- Play Console にログインし、「アプリを作成」ボタンが押せる状態になっている

---

## 3. ⚠️ Google Play「12人 × 14日」クローズドテスト要件

**これは今回の調査で判明した、Phase 3 の計画にまだ反映されていない日程制約。**

2023年11月13日以降に作成された**個人用**デベロッパーアカウントは、アプリを
**本番公開（production）する前に、クローズドテストを12人以上のテスターが
14日以上連続でオプトインした状態で実施する**ことが必須。要件を満たすまで
本番トラックと事前登録は無効化されたままになる。要件達成後に「製品版への
アクセスを申請」し、3部構成の質問に回答すると、**さらに約7日の審査**がある。

### 正確な適用範囲 — 過大に見積もらないこと

| やりたいこと | 12人×14日要件 |
|---|---|
| 内部テスト（internal testing）トラックで配信 | **不要** |
| クローズドテストで配信 | 不要（これ自体が要件の実施手段） |
| 本番公開（production） | **必須** |

`req-phase03.md` §7.2 が MY の完了条件として挙げているのは
「TestFlight と Play の内部テストトラックからテスターがインストールできること」
であり、**MY-4 の受入条件そのものはこの要件にブロックされない**。
ブロックされるのは実際の一般公開。したがって:

- **Phase 3 の締切 2026-09-30 が「内部配信まで」を指すなら**、この要件は
  クリティカルパスに乗らない。
- **「ストアで一般公開」まで含むなら**、§4 の逆算が効いてきて、極めて厳しい。

> **これは製品判断であり、私（エージェント）が決めるべきことではない。**
> どちらなのかを決めて `req-phase03.md` §0.4 に明記すること。現状の
> ExecPlan とマトリクスは、この区別を記録していない。

### テスター12人をどう確保するか

実在の Google アカウントが12個必要で、かつ**各テスターが実際にアプリを
インストールして起動している実績**が Play Console 上で必要（登録するだけでは
カウントされない）。14日の途中でオプトアウトした人はカウントから外れるため、
連続性が切れると数え直しになる。知人に依頼する場合は、**14日間アンインストール
しないよう明示的に伝えること**。

---

## 4. 締切からの逆算（本番公開まで行う場合）

基準日: 2026-08-10（現在）／締切: 2026-09-30（残り51日）

| 期限 | 完了していなければならないこと |
|---|---|
| 08-12 | Apple / Google 両アカウントの登録申請・支払い・本人確認提出 |
| 08-15 | 両アカウント承認済み。RevenueCat プロジェクト作成済み |
| 08-末 | MX 完了（Android 実機で動くビルド）＋ MV/MW（コイン台帳・IAP）実装 |
| 09-08 | 署名済み AAB をクローズドテストトラックにアップロード、テスター12人オプトイン完了 |
| 09-22 | 14日連続テスト達成（09-08 開始の場合） |
| 09-23 | 「製品版へのアクセス」申請 |
| 09-30 | 審査（約7日）通過＝締切当日 |

**余裕はゼロ。** 09-08 のクローズドテスト開始が1日でも遅れると締切を割る。
そして 09-08 に間に合わせるには、MX（モバイル基盤）と MV+MW（コイン＋IAP、
ADL-051 により初回バイナリに同梱が必須）を8月中に終える必要がある。

この日程が現実的でないと判断するなら、**スコープを「内部テスト配信まで」に
切り下げる**のが唯一の現実的な選択肢（§3 の表のとおり、それなら要件は外れる）。

---

## 5. RevenueCat プロジェクト作成

アカウント承認待ちの間に進められる。

1. https://app.revenuecat.com/ でアカウント作成
2. 新規プロジェクト `gen-fashion` を作成
3. App を2つ追加:
   - Google Play Store 用（package name: `com.genfashion.app`）
   - Apple App Store 用（bundle ID: `com.genfashion.app`）
     ※ この識別子は MX の ExecPlan
     （`docs/plans/20260808-mx-mobile-platform-bootstrap.md` の Decision Log）
     で決定済み。ここと食い違わせないこと。
4. 各ストアの API 認証情報を RevenueCat に接続（下記 §6 の商品登録後）
5. **Secret API key を控える** — MW のサーバー側 webhook 署名検証で使う。
   `.env` にもリポジトリにも直接書かず、Secret Manager 経由にすること
   （`docs/gcp-cheatsheet.md` の既存の秘密情報の扱いに従う）

---

## 6. 消費型（consumable）コインパック商品の登録

**両ストアのアカウントが承認済みであることが前提。** また Google Play では
**先に APK/AAB を1本アップロードしないと商品を作成できない**ため、MX が
インストール可能なビルドを出すまで着手できない。この依存関係が MY-0 の中で
唯一「待ち時間ではなく作業順序」の制約になっている点に注意。

### 商品の性質

コインは**消費型（consumable）**として登録する。非消費型（non-consumable）に
すると、RevenueCat は購入を自動的に consume せず、Google は再購入を許可しなく
なる — つまり「コインパックを2回買えない」という壊れ方をする。

### Google Play

1. Play Console → 対象アプリ → 「収益化」→「アプリ内アイテム」
2. 「アプリ内商品」（サブスクリプションではない）として作成
3. 商品タイプ: **消費型（Consumable）**
4. 商品 ID・価格・各言語の表示名を設定
5. 「有効（Active）」にする

### App Store Connect

1. App Store Connect → 対象 App →「App内課金」
2. タイプ: **消費型（Consumable）**
3. 参照名・製品 ID・価格帯・ローカライズ情報・審査用スクリーンショットを設定
4. 審査に提出（**初回バイナリと同時審査**になる。ADL-051）

### 完了判定と、これがブロックしているもの

両ストアで商品が承認済みステータスになっていること。これが
**MW-6（サンドボックス購入テスト）の隠れた前提**である — ストア側に商品が
存在しないとサンドボックス購入は実行できない。MW の ExecPlan を書く前に
ここが終わっている必要がある。

---

## 6.5 ダウンロードした Firebase 設定ファイルの置き場所（MX-2）

§5 の RevenueCat とは別に、**Firebase コンソール**（`animation-agent` プロジェクト）で
Android アプリと iOS アプリを登録し、設定ファイルを2つダウンロードする必要がある。
これは MX-2 の残り半分で、コンソール操作なので開発者本人にしかできない。

登録に使う識別子は**両プラットフォームとも `com.genfashion.app`**。
これは既にコード側に反映済み（`android/app/build.gradle.kts` の `applicationId` と
`ios/Runner.xcodeproj` の `PRODUCT_BUNDLE_IDENTIFIER`）なので、**コンソール側で
違う値を入力すると Firebase 接続が黙って失敗する**。

### Android

ダウンロードした `google-services.json` を次の場所に置くだけでよい:

    flutter-web-app/android/app/google-services.json

Gradle 側の配線（`com.google.gms.google-services` プラグイン 4.5.0）は実装済み。
**注意: このプラグインはファイルが存在しないと Android ビルドを失敗させる。**
これは意図した挙動で、Firebase 未設定のまま気づかずビルドが通る事故を防いでいる。

### iOS

`GoogleService-Info.plist` は**ファイルを置くだけでは効かない**。Xcode の
プロジェクトに登録されている必要がある:

1. `flutter-web-app/ios/Runner.xcworkspace` を Xcode で開く
2. `Runner` グループにファイルをドラッグ＆ドロップ
3. ダイアログで **"Copy items if needed" にチェック**、**Target に `Runner` を選択**
4. 配置先が `flutter-web-app/ios/Runner/GoogleService-Info.plist` になっていることを確認

この手順を Xcode の GUI 抜きで代行しなかったのは、`project.pbxproj` を手書きで
編集する必要があり、ビルドで検証できない現状（Xcode 未整備）では壊れても
気づけないため。Xcode が整った後に実施すること。

### 両ファイルはコミットしない

`.gitignore` に登録済み。web ビルドが Firebase 設定を `--dart-define` 経由で
渡してリポジトリに入れていないのと同じ方針。

---

## 7. 進捗の記録先

このチェックリストは状態を持たない。実際の進捗（申請日・承認日・商品 ID）は
`docs/feature-matrix-phase03.md` の **MY-0 行**に記録すること。承認待ちに
入った時点で MY-0 は「🟡 In progress」であり、両ストアの商品が承認された
時点で「✅ Implemented」になる。

---

## 参照

- [Apple Developer Program 登録](https://developer.apple.com/programs/enroll/)
- [新しい個人用デベロッパー アカウント向けのアプリテスト要件 — Play Console ヘルプ](https://support.google.com/googleplay/android-developer/answer/14151465?hl=ja)
- [RevenueCat — Non-Subscription Purchases](https://www.revenuecat.com/docs/platform-resources/non-subscriptions)
- [RevenueCat — Google Play Product Setup](https://www.revenuecat.com/docs/getting-started/entitlements/android-products)
- `docs/req-phase03.md` §7.2（MY-0 の要件本文）、§0.4 / ADL-051（単一提出戦略）
- `docs/plans/20260808-mx-mobile-platform-bootstrap.md`（bundle ID の決定）
