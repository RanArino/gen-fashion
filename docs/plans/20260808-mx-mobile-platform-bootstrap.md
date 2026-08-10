# MX — Mobile Platform Bootstrap (Android/iOS)


This ExecPlan is a living document. The sections `Progress`, `Surprises & Discoveries`, `Decision Log`, and `Outcomes & Retrospective` must be kept up to date as work proceeds.


This plan follows `PLANS.md` at `/Users/ran/my-app/PLANS.md`.


## Purpose / Big Picture


Today gen-fashion runs only in a browser (`flutter-web-app/`, `web/` platform
only). After this change, the same Flutter codebase also runs as a native
Android app and a native iOS app, sharing every screen, API client, and l10n
string with the web build. A user can install gen-fashion on a physical
Android phone or an iOS device/simulator, sign in with the same Firebase Auth
account, upload closet items, run a Coordinate session through to a generated
image, and view History — all without any app-specific backend change.

This milestone is pure platform plumbing, not new product behavior. Nothing a
user can do today changes; what changes is where they can do it. Per
ADL-044 (`docs/req-phase03.md` §7), mobile is **not** a new package — it is
`android/` and `ios/` directories added to the existing `flutter-web-app/`
package, so this plan touches build/platform configuration and near-zero
Dart application code.

Requirements: `docs/req-phase03.md` §7.1 (ADL-044).
Tracker: `docs/feature-matrix-phase03.md` rows **MX-1 … MX-6**.


## Progress


- [x] Milestone A — Platform scaffolding, native Firebase config, configurable
      API base URL, web-parity build. 2026-08-11, **with one row left open by
      an external dependency (MX-2)**.

      MX-1: `android/` and `ios/` generated. Three corrections were needed on
      top of the generator's output. `--org com.genfashion` derives
      `<org>.<pubspec name>`, producing `com.genfashion.gen_fashion_web` on
      Android and `com.genfashion.genFashionWeb` on iOS — **not matching each
      other, and neither matching the `com.genfashion.app` in this plan's own
      Decision Log**. The step as written in Concrete Steps was wrong about
      this; both are now set to `com.genfashion.app` and `MainActivity.kt`
      moved to the matching package directory. The generator also wrote a
      default `test/widget_test.dart` asserting a counter app that does not
      exist here (removed — it would have broken the suite) and bumped
      `pubspec.lock` via an implicit `pub get` (reverted — scaffolding should
      not smuggle in dependency upgrades). App display name set to
      `gen-fashion` on both platforms, matching `web/manifest.json`.

      MX-2: **half done, blocked on a console action.** The Google Services
      Gradle plugin (4.5.0, version confirmed directly from
      `dl.google.com/dl/android/maven2` rather than from a search result) is
      declared in `settings.gradle.kts` and applied in `app/build.gradle.kts`.
      Both native config files are gitignored, matching this repo's existing
      stance on `firebase_options.dart`. What remains is registering an
      Android and an iOS app as `com.genfashion.app` under the
      `animation-agent` Firebase project and downloading the two files —
      browser work no agent can do. Placement instructions, including the fact
      that `GoogleService-Info.plist` must be added to the Runner target in
      Xcode rather than merely copied into the directory, are in
      `docs/runbooks/my0-external-account-provisioning.md` §6.5. Note the
      plugin deliberately fails the Android build when `google-services.json`
      is absent, so the first successful Android build is gated on this.

      MX-3: `test/app_config_test.dart` added. Running it under `flutter test`
      exercises the **Dart VM** target — the non-web compilation path Android
      and iOS also use, which is the part MX-3 needed evidence for. Proven
      non-vacuous: running with
      `--dart-define=API_BASE_URL=http://localhost:8000` makes it fail on
      `Expected: not 'http://localhost:8000'`, so the flag demonstrably
      reaches `AppConfig`. Flutter's default `minSdk` is 24 here, above
      FlutterFire's floor of 23, so no bump was needed.

      MX-4: see the correction and the three-defect entry in Surprises &
      Discoveries. The package-by-package audit the plan anticipated found
      nothing; the real defects were native-manifest omissions.

      Verification for A: `flutter analyze` clean, `flutter test` 75 passed
      (up from a 67 baseline), `plutil -lint` on `Info.plist` OK, and `lib/`
      untouched by MX-1 as required. **No native build has been run**, so
      MX-2's Gradle wiring and all three MX-4 fixes are asserted from platform
      contracts, not observed.
- [ ] Milestone B — Device verification and parity fixes (physical Android
      device + iOS device or simulator). Not started; blocked on local
      toolchain gaps recorded below until resolved.


## Surprises & Discoveries


- Observation: This machine has neither a usable Android SDK nor a complete
  Xcode installation. `flutter doctor` reports both toolchains failing:
  Android SDK is not located at all, and Xcode is "installed" but incomplete
  (CocoaPods also missing).
  Evidence:

      [✗] Android toolchain - develop for Android devices
          ✗ Unable to locate Android SDK.
      [!] Xcode - develop for iOS and macOS
          ✗ Xcode installation is incomplete; a full installation is necessary
            for iOS and macOS development.
          ! CocoaPods not installed.

  This does not block Milestone A's scaffolding — `flutter create
  --platforms=android,ios .` generates the Gradle/Xcode project templates
  without either toolchain present, and `flutter analyze` / `flutter test`
  run against Dart code only. It does block every acceptance check in
  Milestone B that requires an actual build (`flutter build apk`, `flutter
  build ios`, `flutter run -d <device>`) or a device/simulator. Milestone B
  cannot start until at minimum Android SDK (via Android Studio or
  `sdkmanager`) is installed for Android, and Xcode is completed
  (`xcode-select`, `xcodebuild -runFirstLaunch`, `pod install` support) for
  iOS. This is a one-time host setup step, not engineering work, and is
  called out here so it is not mistaken for a code blocker.
- Observation: `flutter-web-app/lib/config.dart` already sources every
  Firebase option and the API base URL from `--dart-define` flags with
  `make dev`-shaped defaults (`AppConfig.apiBaseUrl`,
  `AppConfig.firebaseOptions`, etc.), not hardcoded values. The "API base URL
  is configurable per build" acceptance bar in `req-phase03.md` §7.1 is
  therefore **already met by the existing web build** — this plan does not
  need to invent a new configuration mechanism, only ensure Android/iOS
  native builds read the same `--dart-define` flags (they do, by default,
  since `String.fromEnvironment` / `bool.fromEnvironment` are resolved at
  Dart compile time regardless of target platform) and that the native
  Firebase config files (`google-services.json`,
  `GoogleService-Info.plist`) point at the same Firebase project
  (`animation-agent`, per `.firebaserc`) as the web build already targets in
  production, with `gen-fashion-local` as the emulator-backed local default.
- Observation: No `firebase_options.dart` exists in this repo (the web build
  constructs `FirebaseOptions` by hand in `config.dart` from `--dart-define`
  values rather than using the FlutterFire-CLI-generated file). Android and
  iOS native Firebase SDKs do not read `--dart-define` values — they read
  `google-services.json` / `GoogleService-Info.plist` at native build time.
  These two files do not exist yet anywhere in the repo (confirmed:
  `find . -iname "firebase*"` under `flutter-web-app/` returns nothing).
  Obtaining them requires registering an Android app (package name) and an
  iOS app (bundle ID) in the `animation-agent` Firebase console — a manual,
  one-time console action, not something this plan can script blind. See
  Decision Log for the bundle identifier chosen and Concrete Steps MX-2 for
  the exact registration/download step.
- Observation: `pubspec.yaml`'s dependency list is small and, on inspection,
  already mobile-safe with one exception that turns out to already be
  handled. `lib/api/api_client.dart:8-9` conditionally imports
  `streaming_http_client_web.dart` (which wraps `fetch_client`, a
  browser-`fetch`-only package used for incremental SSE body streaming) only
  `if (dart.library.html)`; the fallback `streaming_http_client.dart` used on
  every other platform is a plain `http.Client()`, whose doc comment already
  states "On non-web platforms the default client already streams response
  bodies incrementally via `Client.send`, so the standard client is
  sufficient." This is the one dependency in the tree that looked web-only
  at a glance and is in fact already platform-guarded — MX-4's audit should
  record this as confirmed-fine rather than re-deriving it, and spend its
  effort on the remaining dependencies (`image_picker`, `url_launcher`,
  `uuid`, `google_fonts`, `http`, `cloud_firestore`, `firebase_auth`,
  `firebase_core`), all of which are maintained cross-platform packages with
  no web-specific usage found elsewhere in `lib/`.
- **Correction (2026-08-11, during MX-4):** the entry above undercounts. There
  are **two** conditionally-imported web-only spots, not one. The second is
  `lib/e2e_probe_web.dart:4`, which imports `dart:html` directly and is
  selected by `lib/coordination/coordination_screen.dart:12` via
  `import '../e2e_probe_stub.dart' if (dart.library.html) '../e2e_probe_web.dart'`.
  The conclusion is unchanged — both are guarded, so neither breaks a mobile
  build — but "the one dependency that looked web-only" was wrong as written,
  and a future reader auditing against that sentence would have stopped one
  file short.
- **Observation (MX-4): the real mobile risks were not in `pubspec.yaml` at
  all.** Every package in the dependency list is cross-platform, so a
  package-by-package audit finds nothing. The three defects found are all
  native-manifest omissions in what `flutter create` generates — invisible to
  `flutter analyze`, `flutter test`, and to a debug-mode device walkthrough:
  1. `INTERNET` was declared only in `android/app/src/{debug,profile}/AndroidManifest.xml`,
     never in `src/main`. **Every network path in the app fails in a release
     build** — FastAPI, Firebase Auth, Firestore, R2 images, and
     `google_fonts`' runtime font download. This is the dangerous one: MX-5's
     device walkthrough runs debug builds, which merge the permission in, so
     the walkthrough would have passed and the failure would have surfaced
     first at store submission.
  2. `NSPhotoLibraryUsageDescription` was absent from `ios/Runner/Info.plist`
     while `lib/closet/upload_service.dart:23` calls
     `pickImage(source: ImageSource.gallery)`. iOS **terminates the process**
     rather than returning an error, so closet upload — a named §7.1
     acceptance flow — would crash on first use.
  3. No `<queries>` entry for `ACTION_VIEW` + `https`, required by
     `url_launcher` under Android 11+ package visibility.
     `lib/shared/help_dialog.dart:129` gates on `canLaunchUrl`, which returns
     `false` without it, so the Kaggle link would **silently do nothing** —
     the hardest of the three to notice in testing.

  All three are fixed. None of the fixes is verifiable here: they are native
  build and runtime behavior, and this machine has no Android SDK and an
  incomplete Xcode. They are asserted from the platform contracts, not
  observed, and MX-5 must confirm them — for (1), specifically with a
  **release** build, since a debug build cannot reproduce it.


## Decision Log


- Decision: Use `com.genfashion.app` as the bundle identifier / Android
  application ID for both platforms.
  Rationale: No prior mobile bundle ID exists anywhere in the repo to reuse
  (`pubspec.yaml`'s package name `gen_fashion_web` is a Dart package name,
  not a reverse-DNS bundle ID, and is a poor fit for a store listing since it
  hardcodes "web"). `com.genfashion.app` is short, has no trademark collision
  risk apparent from a cursory web search, and is stable across Android
  (`applicationId`) and iOS (`PRODUCT_BUNDLE_IDENTIFIER`) — using the same
  string on both platforms is standard practice and keeps store console
  configuration symmetric. This is a one-way door once either store
  registration (MY-0) uses it, so it is recorded here rather than left to an
  implementer's ad hoc choice.
  Date/Author: 2026-08-08 / Planning (this ExecPlan)
- Decision: `flutter-web-app/` is not renamed despite the directory name
  becoming a misnomer once `android/`/`ios/` exist.
  Rationale: Restated from ADL-044 (`req-phase03.md` §7) for this plan's own
  Decision Log so a reader of this file alone has the reasoning without
  cross-referencing the requirements doc: a rename touches CI, Dockerfiles,
  deploy scripts, and every doc path referencing the directory, and the diff
  would be indistinguishable from real work. Explicitly out of scope for MX.
  Date/Author: 2026-08-06 / Phase 3 planning (carried forward from ADL-044)


## Outcomes & Retrospective


Not yet started.


## Context and Orientation


`flutter-web-app/` is the single Flutter package serving the product today.
It currently has exactly one platform directory, `web/`. `lib/` contains the
full application: `lib/auth/`, `lib/closet/`, `lib/config.dart` (compile-time
config, see Surprises), `lib/api/api_client.dart` (HTTP client against
`fastapi-service`), and the Coordinate/Accordion/History screens referenced
in `docs/architecture-overview.md`.

`flutter create --platforms=<list> .` run inside an existing Flutter package
directory adds the requested platform directories without touching `lib/` or
`pubspec.yaml`'s dependencies — it is additive scaffolding, not a
regeneration. This is the standard, supported way to add platforms to an
existing package (as opposed to creating a fresh project and copying `lib/`
over), and is why ADL-044 could commit to "one codebase" up front.

Firebase is already wired for web via hand-built `FirebaseOptions` in
`lib/config.dart` (see Surprises). Android and iOS do not consume that
class — the native Firebase SDKs each read their own platform config file
(`android/app/google-services.json`, `ios/Runner/GoogleService-Info.plist`)
bundled into the native build. Both files are project-specific artifacts
downloaded from the Firebase console after registering an app; they are not
secrets in the sense of API credentials (they are safe to commit — Google's
own guidance is that these files identify the app to Firebase, they do not
grant access on their own, and `google-services.json` / plist files are
routinely checked into version control across the Flutter ecosystem), but
they must exist before Firebase Auth or Cloud Firestore initializes natively
on those platforms.

The `animation-agent` Firebase project (`.firebaserc`) is the one production
project already in use for Hosting; `gen-fashion-local` is the
emulator-backed local development default baked into `config.dart`'s
`String.fromEnvironment` defaults. This plan registers native apps against
`animation-agent` for production builds; local development against the
Firebase Auth/Firestore emulators (`AppConfig.useEmulators`) needs no
per-platform native config, since the emulator suite is reached over plain
HTTP using the existing `--dart-define` host/port flags on every platform,
same as web.

`Makefile`'s `flutter run -d chrome --web-port 8088 ...` target is the only
existing run recipe; there is no Android/iOS run target yet.


## Plan of Work


**Milestone A — Platform scaffolding, native Firebase config, per-build API
base URL, dependency audit (MX-1, MX-2, MX-3, MX-4).**

Add the `android/` and `ios/` platform directories via Flutter's own
scaffolding command, so generated build files follow current Flutter/Gradle/
Xcode conventions instead of being hand-authored (MX-1). Set the bundle
identifier consistently on both platforms per the Decision Log. Register two
apps (Android, iOS) against the `animation-agent` Firebase project in the
Firebase console, download the resulting `google-services.json` and
`GoogleService-Info.plist`, and place them at the paths each native SDK
expects (MX-2). Wire the Android Gradle files and iOS project settings to
actually load those config files (the `google-services` Gradle plugin on
Android; the plist is picked up automatically by the iOS Firebase SDK once
it is in `ios/Runner/` and referenced from the Xcode project). Confirm
`--dart-define` flags still resolve identically on every platform — per
Surprises & Discoveries this is already the mechanism the web build uses, so
MX-3 is verification, not new code (MX-3). Audit every `pubspec.yaml`
dependency for mobile support, confirming the `fetch_client`/SSE
conditional-import finding already recorded and checking the remainder
build cleanly on Android/iOS once the toolchain is present (MX-4). No
`lib/` application code changes are expected in this milestone; if any prove
necessary (e.g., a plugin that is web-only and lacks a guard), each one is
its own Decision Log entry naming the plugin and the platform-guard added,
not a silent change.

**Milestone B — Device verification and parity fixes (MX-5, MX-6).**

With Milestone A's build passing `flutter build apk` (Android) and `flutter
build ios` or a simulator run (iOS), install on a physical Android device
and an iOS device or simulator, and manually walk the acceptance flows named
in `req-phase03.md` §7.1: sign in, closet upload, a Coordinate session
through the selection gate to a generated image, History (MX-5). Any
platform-specific bug found (a plugin behaving differently, a layout
overflow on a smaller screen, a touch target too small, a permission prompt
not appearing) is fixed in this milestone, each as its own small commit
(MX-6) — this is exactly the feature matrix's own note that MX-6 is "likely
a second ExecPlan once MX-5 reveals the actual list," so if the fix list
turns out to be large this plan's Decision Log should record splitting MX-6
into its own ExecPlan rather than silently absorbing unbounded scope here.

Milestone B cannot begin until the local toolchain gaps in Surprises &
Discoveries are resolved (Android SDK installed; Xcode completed). This is
recorded as a blocker, not silently deferred.


## Concrete Steps


All commands run from `flutter-web-app/` unless noted otherwise.

MX-1 — Add platform directories:

    flutter create --platforms=android,ios --org com.genfashion .

Expected: new `android/` and `ios/` directories appear; `git status` shows
only additions under those two directories (and possibly `.metadata`), no
changes under `lib/`. `--org com.genfashion` sets the Android
`applicationId` / iOS bundle ID base to `com.genfashion.app` for the `app`
target name, matching the Decision Log.

Verify: `flutter analyze` and `flutter test` still report the same
pass/fail counts as before this step (scaffolding must not touch `lib/` or
break the existing web-only test suite).

MX-2 — Register native apps and place Firebase config:

In the Firebase console for project `animation-agent`, add an Android app
with package name `com.genfashion.app` and an iOS app with bundle ID
`com.genfashion.app`. Download the generated files and place them at:

    android/app/google-services.json
    ios/Runner/GoogleService-Info.plist

Add the Google Services Gradle plugin to `android/build.gradle` (project
level) and `android/app/build.gradle` (app level, `apply plugin:
'com.google.gms.google-services'`), following the versions the
`firebase_core`/`firebase_auth`/`cloud_firestore` pub packages currently
pinned in `pubspec.yaml` (`^3.6.0` / `^5.3.1` / `^5.4.4`) declare as their
minimum native SDK requirement — check each plugin's `README`/`CHANGELOG`
under `.pub-cache` if the exact native version floor is unclear, rather than
guessing.

Verify: `flutter build apk --debug` (Android) and opening
`ios/Runner.xcworkspace` in Xcode and building the `Runner` scheme for a
simulator (iOS) both succeed once the respective host toolchain is present
(see Milestone B gating). Until then, this step's completion is verified by
the config files existing at the correct paths and the Gradle/Xcode project
files referencing them, not by a successful native build.

MX-3 — Confirm dart-define parity:

    flutter build apk --debug \
      --dart-define=API_BASE_URL=http://10.0.2.2:8000 \
      --dart-define=FIREBASE_PROJECT_ID=gen-fashion-local

(`10.0.2.2` is the Android emulator's alias for the host machine's
`localhost`, needed because the emulator is a separate network namespace;
this is a device-networking fact, not a code change.) Confirm the same
`--dart-define` flags produce the equivalent `AppConfig` values by adding a
temporary debug print or, preferably, by extending
`flutter-web-app/test/` with a small widget/unit test that asserts
`AppConfig.apiBaseUrl` reflects a `--dart-define`-supplied value — this
reuses Dart's existing environment-constant test pattern and needs no new
mechanism.

Verify: build succeeds; the added test (if written) passes under `flutter
test`.

MX-4 — Dependency compatibility audit:

Read every `dependencies:` entry in `pubspec.yaml` and confirm no other
usage in `lib/` is web-only the way `fetch_client` was (see Surprises &
Discoveries — that one is already guarded by a conditional import).
`grep -rn "dart.library.html\|dart.library.io\|kIsWeb" lib/` finds every
existing platform-conditional spot; confirm the list is still just the one
already known, or record each new one found.

Verify: once Android/iOS build toolchains are present, `flutter build apk
--debug` and an iOS simulator build both succeed with no missing-plugin or
unsupported-platform error.

MX-5 — Physical/simulator device walkthrough (Milestone B):

    flutter run -d <android-device-id>
    flutter run -d <ios-device-or-simulator-id>

Walk: sign in → closet upload → Coordinate session to a generated image →
History, on both platforms, in that order, per `req-phase03.md` §7.1's
named acceptance flows.

Verify: each step completes with no crash and no visibly broken layout;
record the device model/OS version used for each run in Artifacts and
Notes below once performed.

MX-6 — Parity fixes:

Each fix found in MX-5 is its own commit, named after the concrete bug
(e.g., "fix(mobile): image picker permission prompt not shown on Android
13"), not batched into one "mobile fixes" commit.


## Validation and Acceptance


- `flutter analyze` clean on every platform (analysis is platform-agnostic
  in this repo, so one run covers all three).
- `flutter test` green, same suite as before this plan plus MX-3's added
  dart-define test if written.
- `flutter build apk --debug` succeeds (Android toolchain present).
- iOS build succeeds via Xcode for a simulator or a signed device build
  (Xcode/CocoaPods toolchain present).
- Acceptance is behavioral, per `req-phase03.md` §7.1: sign in, closet
  upload, a Coordinate session through the selection gate to a generated
  image, and History all complete on a physical Android device and an iOS
  device or simulator. This is Milestone B and cannot be claimed complete
  from a clean build alone.


## Idempotence and Recovery


`flutter create --platforms=... .` is safe to re-run — it only adds files
that do not already exist and will not silently overwrite hand-edited native
project files on a second run (Flutter prompts before overwriting). If
native Gradle/Xcode configuration is edited by hand after scaffolding and a
mistake is suspected, the affected platform directory can be deleted and
regenerated from `flutter create` without touching `lib/`, since the
platform directories are pure build output plus the config edits made in
MX-2/MX-3 — re-apply those edits after regeneration rather than trying to
recover a broken file by hand.

Firebase console app registrations (MX-2) are not undoable via this repo;
if a wrong package name/bundle ID is registered, delete the app entry in the
Firebase console and re-register rather than trying to rename it in place
(Firebase does not support renaming an app's package name/bundle ID after
registration).


## Artifacts and Notes


Not yet populated — this plan has not started implementation.


## Interfaces and Dependencies


- Firebase console access to the `animation-agent` project, to register the
  Android and iOS apps and download their config files (MX-2). This is a
  manual, credentialed action outside this repo's automatable surface.
- Android SDK (Android Studio or standalone `sdkmanager` + platform tools)
  for any Android build/run step beyond scaffolding.
- Xcode (complete installation, `xcode-select` pointed at it,
  `xcodebuild -runFirstLaunch` run) and CocoaPods for any iOS build/run step
  beyond scaffolding.
- A physical Android device or emulator, and a physical iOS device or
  simulator, for Milestone B's behavioral acceptance walkthrough.
- No `fastapi-service` or `adk-agent-service` changes are anticipated by
  this plan — both already serve the existing web client over plain HTTP,
  and MX adds a second HTTP client platform, not a new backend contract.
