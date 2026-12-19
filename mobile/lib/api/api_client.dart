import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:http/http.dart' as http;

/// An error from the backend in its single format {"error": {"code", "message", "details"}},
/// or a network problem (code NETWORK_ERROR).
class ApiException implements Exception {
  ApiException(this.code, this.message, {this.status, this.details = const {}});

  final String code;
  final String message;
  final int? status;
  final Map<String, dynamic> details;

  /// Field messages, e.g. {"email": "Not a valid email address."}.
  String? fieldError(String field) {
    final value = details[field];
    if (value == null) return null;
    if (value is List) return value.join(' ');
    return value.toString();
  }

  @override
  String toString() => message;
}

/// Where tokens and the server address are kept between app starts.
/// The real app uses secure storage; tests use [MemoryTokenStore].
abstract class TokenStore {
  Future<String?> read(String key);
  Future<void> write(String key, String? value);
}

class MemoryTokenStore implements TokenStore {
  final Map<String, String> _values = {};

  @override
  Future<String?> read(String key) async => _values[key];

  @override
  Future<void> write(String key, String? value) async {
    if (value == null) {
      _values.remove(key);
    } else {
      _values[key] = value;
    }
  }
}

/// A photo to upload: the original bytes as taken, never re-encoded, because the authenticity
/// checks need the camera's EXIF data and untouched pixels.
class UploadFile {
  UploadFile(this.name, this.bytes);

  final String name;
  final Uint8List bytes;
}

/// Talks to the VastuNetra Flask API. Same rules as the website: JWT access + refresh token,
/// one refresh on TOKEN_EXPIRED, then the request is retried once.
class ApiClient {
  ApiClient({required this.store, http.Client? httpClient, this.timeout = const Duration(seconds: 30)})
      : _http = httpClient ?? http.Client();

  static const keyServer = 'server_url';
  static const keyAccess = 'access_token';
  static const keyRefresh = 'refresh_token';

  final TokenStore store;
  final http.Client _http;
  final Duration timeout;

  String? _server;
  String? _access;
  String? _refresh;
  Future<bool>? _refreshing;

  /// Called when the session ends by itself (refresh failed, account deactivated).
  void Function()? onSessionExpired;

  String? get server => _server;
  bool get hasSession => _refresh != null;

  Future<void> load() async {
    _server = await store.read(keyServer);
    _access = await store.read(keyAccess);
    _refresh = await store.read(keyRefresh);
  }

  /// "192.168.1.5:5000" or "http://192.168.1.5:5000/" -> "http://192.168.1.5:5000".
  static String normaliseServer(String input) {
    var s = input.trim();
    if (s.isEmpty) return s;
    if (!s.startsWith('http://') && !s.startsWith('https://')) s = 'http://$s';
    while (s.endsWith('/')) {
      s = s.substring(0, s.length - 1);
    }
    if (s.endsWith('/api')) s = s.substring(0, s.length - 4);
    return s;
  }

  Future<void> setServer(String url) async {
    _server = normaliseServer(url);
    await store.write(keyServer, _server);
  }

  Future<void> saveTokens({String? access, String? refresh}) async {
    if (access != null) {
      _access = access;
      await store.write(keyAccess, access);
    }
    if (refresh != null) {
      _refresh = refresh;
      await store.write(keyRefresh, refresh);
    }
  }

  Future<void> clearTokens() async {
    _access = null;
    _refresh = null;
    await store.write(keyAccess, null);
    await store.write(keyRefresh, null);
  }

  Uri _uri(String path, [Map<String, dynamic>? query]) {
    final base = _server;
    if (base == null || base.isEmpty) {
      throw ApiException('NO_SERVER', 'Enter the server address first.');
    }
    final clean = path.startsWith('/api') ? path : '/api$path';
    final q = query?.map((k, v) => MapEntry(k, '$v'))?..removeWhere((k, v) => v == 'null');
    return Uri.parse('$base$clean').replace(queryParameters: (q == null || q.isEmpty) ? null : q);
  }

  Map<String, String> _headers({bool json = false, String? token}) => {
        if (json) 'Content-Type': 'application/json',
        'Accept': 'application/json',
        if ((token ?? _access) != null) 'Authorization': 'Bearer ${token ?? _access}',
      };

  Future<dynamic> get(String path, {Map<String, dynamic>? query}) =>
      _send(() => _http.get(_uri(path, query), headers: _headers()));

  Future<dynamic> post(String path, [Map<String, dynamic>? body]) => _send(
      () => _http.post(_uri(path), headers: _headers(json: true), body: jsonEncode(body ?? const {})));

  Future<dynamic> patch(String path, Map<String, dynamic> body) =>
      _send(() => _http.patch(_uri(path), headers: _headers(json: true), body: jsonEncode(body)));

  /// Protected image files (photos, heatmaps) need the auth header, like the website's AuthImage.
  Future<Uint8List> bytes(String path) async {
    final response = await _withRefresh(() => _http.get(_uri(path), headers: _headers()));
    if (response.statusCode >= 400) throw _errorFrom(response);
    return response.bodyBytes;
  }

  Future<dynamic> multipart(String path, Map<String, String> fields, Map<String, UploadFile> files) {
    Future<http.Response> send() async {
      final request = http.MultipartRequest('POST', _uri(path))
        ..headers.addAll(_headers())
        ..fields.addAll(fields);
      files.forEach((field, file) {
        request.files.add(http.MultipartFile.fromBytes(field, file.bytes, filename: file.name));
      });
      final streamed = await _http.send(request).timeout(const Duration(minutes: 2));
      return http.Response.fromStream(streamed);
    }

    return _send(send);
  }

  Future<dynamic> _send(Future<http.Response> Function() request) async {
    final response = await _withRefresh(request);
    if (response.statusCode >= 400) throw _errorFrom(response);
    if (response.body.isEmpty) return null;
    return jsonDecode(utf8.decode(response.bodyBytes));
  }

  Future<http.Response> _withRefresh(Future<http.Response> Function() request) async {
    var response = await _guard(request);
    if (response.statusCode == 401) {
      final code = _codeOf(response);
      if (code == 'TOKEN_EXPIRED' && _refresh != null && await _refreshOnce()) {
        response = await _guard(request);
      } else if (code == 'TOKEN_REVOKED' || code == 'ACCOUNT_UNAVAILABLE') {
        await clearTokens();
        onSessionExpired?.call();
      }
    }
    return response;
  }

  Future<http.Response> _guard(Future<http.Response> Function() request) async {
    try {
      return await request().timeout(timeout);
    } on ApiException {
      rethrow;
    } on TimeoutException {
      throw ApiException('NETWORK_ERROR',
          'The server did not answer in time. Check the Wi-Fi and that the backend is running.');
    } catch (_) {
      throw ApiException('NETWORK_ERROR',
          'Cannot reach the server at $_server. Is the backend running with --host 0.0.0.0, '
          'and is the phone on the same Wi-Fi?');
    }
  }

  Future<bool> _refreshOnce() {
    return _refreshing ??= () async {
      try {
        final response = await _http
            .post(_uri('/auth/refresh'), headers: _headers(token: _refresh))
            .timeout(timeout);
        if (response.statusCode != 200) {
          await clearTokens();
          onSessionExpired?.call();
          return false;
        }
        final data = jsonDecode(response.body) as Map<String, dynamic>;
        await saveTokens(access: data['access_token'] as String?);
        return true;
      } catch (_) {
        return false;
      } finally {
        _refreshing = null;
      }
    }();
  }

  static String? _codeOf(http.Response response) {
    try {
      final data = jsonDecode(response.body);
      return (data['error'] as Map?)?['code'] as String?;
    } catch (_) {
      return null;
    }
  }

  static ApiException _errorFrom(http.Response response) {
    try {
      final data = jsonDecode(utf8.decode(response.bodyBytes));
      final error = data['error'] as Map<String, dynamic>;
      return ApiException(
        error['code'] as String? ?? 'ERROR',
        error['message'] as String? ?? 'Something went wrong.',
        status: response.statusCode,
        details: (error['details'] as Map?)?.cast<String, dynamic>() ?? const {},
      );
    } catch (_) {
      final hint = response.statusCode == 502 || response.statusCode == 503
          ? 'The server is not answering. Is the backend running?'
          : 'Something went wrong (HTTP ${response.statusCode}). Please try again.';
      return ApiException('HTTP_${response.statusCode}', hint, status: response.statusCode);
    }
  }
}
