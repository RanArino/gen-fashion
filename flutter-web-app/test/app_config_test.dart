import 'package:flutter_test/flutter_test.dart';
import 'package:gen_fashion_web/config.dart';

/// Re-reads the same `--dart-define` key `AppConfig` reads, with an empty
/// default, so a test run can tell whether an override was supplied on the
/// command line. `String.fromEnvironment` is resolved at compile time, so this
/// is a constant, not a runtime lookup.
const String _apiBaseUrlOverride = String.fromEnvironment('API_BASE_URL');
const bool _hasApiBaseUrlOverride = _apiBaseUrlOverride != '';

/// MX-3. `req-phase03.md` §7.1 requires that "a device build targets local or
/// production without code changes". `AppConfig` already satisfies this via
/// `--dart-define`, and because `String.fromEnvironment` and friends are
/// resolved by the Dart front end rather than by any platform API, the same
/// mechanism works identically on web, Android, and iOS.
///
/// These tests exist to keep that true. Running them under `flutter test`
/// exercises the **Dart VM** target — the non-web compilation path that Android
/// and iOS builds also use — which is the part MX-3 needs evidence for; the web
/// build is already known to work in production.
void main() {
  group('defaults match the local make dev stack', () {
    test('API base URL defaults to the local FastAPI service', () {
      if (_hasApiBaseUrlOverride) {
        // A --dart-define was supplied for this run; the override test below
        // is the meaningful one. Asserting the default here would fail for a
        // reason that is not a defect.
        return;
      }
      expect(AppConfig.apiBaseUrl, 'http://localhost:8000');
    });

    test('Firebase project defaults to the emulator project', () {
      expect(AppConfig.firebaseProjectId, 'gen-fashion-local');
      expect(AppConfig.firebaseAuthDomain, 'gen-fashion-local.firebaseapp.com');
    });

    test('emulator wiring is off by default and points at localhost', () {
      expect(AppConfig.useEmulators, isFalse);
      expect(AppConfig.authEmulatorHost, 'localhost');
      expect(AppConfig.firestoreEmulatorHost, 'localhost');
    });

    test('E2E hooks are off by default', () {
      // These drive automatic sign-in and an automatic coordination run. A
      // build that shipped with either one enabled would be a live defect, so
      // the default is pinned rather than left implicit.
      expect(AppConfig.e2eAutoSignIn, isFalse);
      expect(AppConfig.e2eAutoRun, isFalse);
    });
  });

  test('a --dart-define override reaches AppConfig on the Dart VM target', () {
    if (!_hasApiBaseUrlOverride) {
      // No flag supplied. Run this suite as:
      //   flutter test --dart-define=API_BASE_URL=http://10.0.2.2:8000
      // to exercise the override path. (10.0.2.2 is the Android emulator's
      // alias for the host's localhost.)
      return;
    }
    expect(AppConfig.apiBaseUrl, _apiBaseUrlOverride);
    expect(AppConfig.apiBaseUrl, isNot('http://localhost:8000'));
  });

  test('int.fromEnvironment ports resolve as ints, not strings', () {
    // A mis-declared port would only surface when the emulator connection is
    // attempted at runtime, which no test covers.
    expect(AppConfig.authEmulatorPort, 9099);
    expect(AppConfig.firestoreEmulatorPort, 8080);
  });

  group('FirebaseOptions is threaded from the matching AppConfig field', () {
    // The failure this guards is a transposition — e.g. authDomain wired to
    // storageBucket. Both are non-empty strings, so nothing else catches it,
    // and on mobile it would surface only as an opaque auth failure on a
    // device we currently cannot build for.
    test('each option matches its source field', () {
      expect(AppConfig.firebaseOptions.apiKey, AppConfig.firebaseApiKey);
      expect(AppConfig.firebaseOptions.appId, AppConfig.firebaseAppId);
      expect(
        AppConfig.firebaseOptions.messagingSenderId,
        AppConfig.firebaseMessagingSenderId,
      );
      expect(AppConfig.firebaseOptions.projectId, AppConfig.firebaseProjectId);
      expect(
        AppConfig.firebaseOptions.authDomain,
        AppConfig.firebaseAuthDomain,
      );
      expect(
        AppConfig.firebaseOptions.storageBucket,
        AppConfig.firebaseStorageBucket,
      );
    });

    test('no option is left empty', () {
      expect(AppConfig.firebaseOptions.apiKey, isNotEmpty);
      expect(AppConfig.firebaseOptions.appId, isNotEmpty);
      expect(AppConfig.firebaseOptions.messagingSenderId, isNotEmpty);
      expect(AppConfig.firebaseOptions.projectId, isNotEmpty);
    });
  });
}
