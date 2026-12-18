import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:vastunetra_mobile/api/api_client.dart';
import 'package:vastunetra_mobile/ui/format.dart';

import 'fake_backend.dart';

void main() {
  group('server address', () {
    test('adds http:// and drops a trailing slash or /api', () {
      expect(ApiClient.normaliseServer('192.168.1.5:5000'), 'http://192.168.1.5:5000');
      expect(ApiClient.normaliseServer(' http://192.168.1.5:5000/api/ '), 'http://192.168.1.5:5000');
      expect(ApiClient.normaliseServer('https://site.test/'), 'https://site.test');
    });
  });

  group('ApiClient', () {
    late FakeBackend backend;
    late ApiClient client;

    setUp(() async {
      backend = FakeBackend();
      client = ApiClient(store: MemoryTokenStore(), httpClient: backend.client);
      await client.setServer('laptop:5000');
      await client.saveTokens(access: 'old-access', refresh: 'the-refresh');
    });

    test('turns the backend error format into ApiException with field details', () async {
      backend.error('POST /api/auth/login', 401, 'INVALID_CREDENTIALS', 'Wrong email or password.');
      await expectLater(
        client.post('/auth/login', {'email': 'a@b.test', 'password': 'x'}),
        throwsA(isA<ApiException>()
            .having((e) => e.code, 'code', 'INVALID_CREDENTIALS')
            .having((e) => e.message, 'message', 'Wrong email or password.')),
      );
      backend.error('POST /api/images/1/review', 422, 'VALIDATION_ERROR', 'Invalid input data.', {
        'note': ['Please give the reason for rejecting the photo.']
      });
      try {
        await client.post('/images/1/review', {'decision': 'rejected'});
        fail('expected an error');
      } on ApiException catch (e) {
        expect(e.fieldError('note'), 'Please give the reason for rejecting the photo.');
      }
    });

    test('refreshes once on TOKEN_EXPIRED and retries with the new token', () async {
      var dashboardCalls = 0;
      backend.routes['GET /api/dashboard'] = (request) {
        dashboardCalls++;
        if (request.headers['Authorization'] == 'Bearer old-access') {
          return http.Response(jsonEncode({'error': {'code': 'TOKEN_EXPIRED', 'message': 'Expired'}}), 401);
        }
        return http.Response(jsonEncode({'ok': true}), 200);
      };
      backend.routes['POST /api/auth/refresh'] = (request) {
        expect(request.headers['Authorization'], 'Bearer the-refresh');
        return http.Response(jsonEncode({'access_token': 'new-access'}), 200);
      };
      expect(await client.get('/dashboard'), {'ok': true});
      expect(dashboardCalls, 2);
      expect(await client.store.read(ApiClient.keyAccess), 'new-access');
    });

    test('ends the session when the refresh token is rejected', () async {
      var ended = false;
      client.onSessionExpired = () => ended = true;
      backend.error('GET /api/dashboard', 401, 'TOKEN_EXPIRED', 'Expired');
      backend.error('POST /api/auth/refresh', 401, 'TOKEN_REVOKED', 'Revoked');
      await expectLater(client.get('/dashboard'), throwsA(isA<ApiException>()));
      expect(ended, isTrue);
      expect(client.hasSession, isFalse);
    });

    test('an unreachable backend gives a clear message instead of "something went wrong"', () async {
      final offline = ApiClient(
          store: MemoryTokenStore(), httpClient: _Throwing());
      await offline.setServer('192.168.1.5:5000');
      await expectLater(
        offline.get('/dashboard'),
        throwsA(isA<ApiException>()
            .having((e) => e.code, 'code', 'NETWORK_ERROR')
            .having((e) => e.message, 'message', contains('--host 0.0.0.0'))),
      );
    });

    test('uploads the original photo bytes unchanged as multipart', () async {
      final bytes = fakeJpeg();
      backend.routes['POST /api/areas/11/images'] = (request) {
        expect(request.headers['content-type'], startsWith('multipart/form-data'));
        // The raw multipart body must contain the exact bytes we sent.
        final body = request.bodyBytes;
        final at = _indexOf(body, bytes);
        expect(at, greaterThan(0));
        expect(latin1.decode(body), contains('name="stage"'));
        return http.Response(jsonEncode({'images': [], 'comparison': null, 'warnings': []}), 201);
      };
      await client.multipart('/areas/11/images', {'stage': 'brickwork'}, {'current': UploadFile('site.jpg', bytes)});
      expect(backend.count('POST /api/areas/11/images'), 1);
    });
  });

  group('format', () {
    test('money uses Indian digit grouping', () {
      expect(money('18500.00'), '₹18,500.00');
      expect(money('1234567.5'), '₹12,34,567.50');
      expect(money('4500000.00'), '₹45,00,000.00');
      expect(money(null), '–');
    });

    test('pct never invents a value', () {
      expect(pct(0.8003), '80%');
      expect(pct(null), '–');
    });
  });
}

int _indexOf(List<int> haystack, List<int> needle) {
  for (var i = 0; i <= haystack.length - needle.length; i++) {
    var match = true;
    for (var j = 0; j < needle.length; j++) {
      if (haystack[i + j] != needle[j]) {
        match = false;
        break;
      }
    }
    if (match) return i;
  }
  return -1;
}

class _Throwing extends http.BaseClient {
  @override
  Future<http.StreamedResponse> send(http.BaseRequest request) => throw const SocketLikeError();
}

class SocketLikeError implements Exception {
  const SocketLikeError();
}
