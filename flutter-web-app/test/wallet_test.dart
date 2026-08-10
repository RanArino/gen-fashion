import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:gen_fashion_web/api/api_client.dart';
import 'package:gen_fashion_web/coordination/coordination_screen.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

ApiClient _client(MockClient httpClient) => ApiClient(
      httpClient: httpClient,
      baseUrl: 'http://api.test',
      tokenProvider: () async => 'fake-token',
    );

void main() {
  test('getWalletBalance reads the balance from GET /wallet', () async {
    http.BaseRequest? captured;
    final mock = MockClient((req) async {
      captured = req;
      return http.Response(
        jsonEncode({'balance': 4}),
        200,
        headers: {'content-type': 'application/json'},
      );
    });

    expect(await _client(mock).getWalletBalance(), 4);
    expect(captured?.url.path, '/wallet');
    expect(captured?.headers['Authorization'], 'Bearer fake-token');
  });

  test('a zero balance is returned as 0, not treated as absent', () async {
    final mock = MockClient(
      (req) async => http.Response(
        jsonEncode({'balance': 0}),
        200,
        headers: {'content-type': 'application/json'},
      ),
    );

    expect(await _client(mock).getWalletBalance(), 0);
  });

  test('selectCandidates maps 402 to InsufficientCoinsException', () async {
    final mock = MockClient(
      (req) async => http.Response(
        jsonEncode({'detail': 'Insufficient coin balance: 0 available, 1 required.'}),
        402,
        headers: {'content-type': 'application/json'},
      ),
    );

    expect(
      () => _client(mock).selectCandidates(
        sessionId: 'session-1',
        selectedItemIds: const ['item-1'],
      ),
      throwsA(isA<InsufficientCoinsException>()),
    );
  });

  test('selectCandidates leaves 429 as a plain ApiException', () async {
    // The daily cap must not be swallowed by the coin path -- they are
    // different refusals with different remedies (MV-3).
    final mock = MockClient(
      (req) async => http.Response(
        jsonEncode({'detail': 'Daily generation limit of 5 reached.'}),
        429,
        headers: {'content-type': 'application/json'},
      ),
    );

    expect(
      () => _client(mock).selectCandidates(
        sessionId: 'session-1',
        selectedItemIds: const ['item-1'],
      ),
      throwsA(
        isA<ApiException>().having((e) => e.statusCode, 'statusCode', 429),
      ),
    );
  });

  group('the two refusals read differently to the user', () {
    for (final language in ['ja', 'en']) {
      test('in $language', () {
        final outOfCoins = userFacingErrorMessage(
          const InsufficientCoinsException(),
          language,
        );
        final dailyCap = userFacingErrorMessage(
          ApiException(429, jsonEncode({'detail': 'Daily generation limit of 5 reached.'})),
          language,
        );

        expect(outOfCoins, isNot(dailyCap));
        expect(outOfCoins, isNotEmpty);
        expect(dailyCap, contains('Daily generation limit'));
      });
    }
  });

  test('the out-of-coins message does not promise a purchase that does not exist yet',
      () {
    // MW has not shipped, so offering "buy coins" here would dangle an action
    // the user cannot take.
    final ja = userFacingErrorMessage(const InsufficientCoinsException(), 'ja');
    final en = userFacingErrorMessage(const InsufficientCoinsException(), 'en');

    expect(ja, contains('まだ'));
    expect(en.toLowerCase(), contains('not available yet'));
  });
}
