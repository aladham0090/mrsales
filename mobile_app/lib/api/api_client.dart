import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:mr_sales/api/api_config.dart';
import 'package:mr_sales/api/api_exception.dart';
import 'package:mr_sales/api/auth_storage.dart';

/// Thin wrapper over the backend's envelope
/// (`{"success": bool, "data": ..., "error": {...}}`, ARCHITECTURE.md
/// section 20). Every call returns the unwrapped `data` on success, or
/// throws [ApiException]/[ApiConnectionException].
///
/// Handles the access-token refresh dance transparently: a 401 with
/// TOKEN_EXPIRED-shaped codes triggers one silent refresh-and-retry using
/// the stored refresh token before giving up. A second-consecutive 401
/// clears the stored session so the UI can route back to sign-in.
class ApiClient {
  ApiClient({http.Client? httpClient, AuthStorage? storage})
      : _http = httpClient ?? http.Client(),
        _storage = storage ?? AuthStorage();

  final http.Client _http;
  final AuthStorage _storage;

  /// Called after a session is cleared due to an unrecoverable 401, so the
  /// app shell can navigate back to sign-in. Set once from main.dart.
  void Function()? onSessionExpired;

  /// The current access token, if any. Only needed for the one route a
  /// browser must reach by full navigation rather than a fetch/XHR call
  /// that can set an Authorization header (CSV export opened in a new tab).
  Future<String?> get currentAccessToken => _storage.accessToken;

  /// Builds a fully-qualified URL under the API base, for callers that need
  /// the raw URL (e.g. to open in a new browser tab) rather than a fetch.
  Uri buildUrl(String path, [Map<String, dynamic>? query]) => _uri(path, query);

  Uri _uri(String path, [Map<String, dynamic>? query]) {
    final base = Uri.parse(ApiConfig.baseUrl);
    return base.replace(
      path: '${base.path}$path',
      queryParameters: query?.map((k, v) => MapEntry(k, '$v')),
    );
  }

  Future<Map<String, String>> _headers({bool authorized = true}) async {
    final headers = {'Content-Type': 'application/json'};
    if (authorized) {
      final token = await _storage.accessToken;
      if (token != null) headers['Authorization'] = 'Bearer $token';
    }
    return headers;
  }

  Future<dynamic> get(
    String path, {
    Map<String, dynamic>? query,
    bool authorized = true,
  }) => _send('GET', path, query: query, authorized: authorized);

  Future<dynamic> post(
    String path, {
    Object? body,
    bool authorized = true,
  }) => _send('POST', path, body: body, authorized: authorized);

  Future<dynamic> patch(
    String path, {
    Object? body,
    bool authorized = true,
  }) => _send('PATCH', path, body: body, authorized: authorized);

  Future<dynamic> put(
    String path, {
    Object? body,
    bool authorized = true,
  }) => _send('PUT', path, body: body, authorized: authorized);

  Future<dynamic> delete(String path, {bool authorized = true}) =>
      _send('DELETE', path, authorized: authorized);

  /// Fetches a non-JSON response body as raw bytes (e.g. a report export in
  /// Excel/PDF format), using the normal Authorization header rather than
  /// the `?access_token=` query-param workaround `buildUrl` callers use for
  /// a plain browser navigation. Native platforms save these bytes directly
  /// through the file picker; only the web build still opens the URL.
  ///
  /// Throws [ApiException] on a non-2xx response, parsing the same JSON
  /// error envelope every other call uses (export routes still return that
  /// shape on failure, only success is raw bytes).
  Future<List<int>> getBytes(String path, {Map<String, dynamic>? query}) async {
    final uri = _uri(path, query);
    final headers = await _headers(authorized: true);
    http.Response response;
    try {
      response = await _http.get(uri, headers: headers);
    } catch (e) {
      throw ApiConnectionException(
        'Could not reach the server. Check your connection and try again.',
      );
    }
    if (response.statusCode >= 200 && response.statusCode < 300) {
      return response.bodyBytes;
    }
    try {
      final envelope = jsonDecode(response.body) as Map<String, dynamic>;
      final error = envelope['error'] as Map<String, dynamic>? ?? {};
      throw ApiException(
        statusCode: response.statusCode,
        code: error['code'] as String? ?? 'UNKNOWN_ERROR',
        message: error['message'] as String? ?? 'Something went wrong.',
        details: error['details'] as Map<String, dynamic>?,
      );
    } on ApiException {
      rethrow;
    } catch (_) {
      throw ApiException(
        statusCode: response.statusCode,
        code: 'INVALID_RESPONSE',
        message: 'The server returned an unexpected response.',
      );
    }
  }

  /// Uploads a file as `multipart/form-data`, unwrapping the same envelope and
  /// throwing the same [ApiException]/[ApiConnectionException] as every other
  /// verb, so callers handle bulk-import failures exactly like any other error.
  ///
  /// Takes the file's [bytes] rather than a path so it compiles and works
  /// identically on web (where `dart:io File` does not exist) and mobile.
  /// A 401 gets the same one-shot refresh-and-retry as [_send].
  Future<dynamic> postMultipart(
    String path, {
    required String field,
    required String filename,
    required List<int> bytes,
    Map<String, String> fields = const {},
    bool authorized = true,
    bool isRetry = false,
  }) async {
    final uri = _uri(path);
    final request = http.MultipartRequest('POST', uri);
    if (authorized) {
      final token = await _storage.accessToken;
      if (token != null) request.headers['Authorization'] = 'Bearer $token';
    }
    request.fields.addAll(fields);
    request.files.add(
      http.MultipartFile.fromBytes(field, bytes, filename: filename),
    );

    http.Response response;
    try {
      final streamed = await _http.send(request);
      response = await http.Response.fromStream(streamed);
    } catch (e) {
      throw ApiConnectionException(
        'Could not reach the server. Check your connection and try again.',
      );
    }

    Map<String, dynamic> envelope;
    try {
      envelope = jsonDecode(response.body) as Map<String, dynamic>;
    } catch (_) {
      throw ApiException(
        statusCode: response.statusCode,
        code: 'INVALID_RESPONSE',
        message: 'The server returned an unexpected response.',
      );
    }

    if (envelope['success'] == true) {
      return envelope['data'];
    }

    final error = envelope['error'] as Map<String, dynamic>? ?? {};
    final code = error['code'] as String? ?? 'UNKNOWN_ERROR';

    if (response.statusCode == 401 && authorized && !isRetry) {
      final refreshed = await _tryRefresh();
      if (refreshed) {
        return postMultipart(
          path,
          field: field,
          filename: filename,
          bytes: bytes,
          fields: fields,
          authorized: authorized,
          isRetry: true,
        );
      }
      await _storage.clear();
      onSessionExpired?.call();
    }

    throw ApiException(
      statusCode: response.statusCode,
      code: code,
      message: error['message'] as String? ?? 'Something went wrong.',
      details: error['details'] as Map<String, dynamic>?,
    );
  }

  Future<dynamic> _send(
    String method,
    String path, {
    Map<String, dynamic>? query,
    Object? body,
    required bool authorized,
    bool isRetry = false,
  }) async {
    final uri = _uri(path, query);
    final headers = await _headers(authorized: authorized);
    final encodedBody = body == null ? null : jsonEncode(body);

    http.Response response;
    try {
      response = await _dispatch(method, uri, headers, encodedBody);
    } catch (e) {
      throw ApiConnectionException(
        'Could not reach the server. Check your connection and try again.',
      );
    }

    Map<String, dynamic> envelope;
    try {
      envelope = jsonDecode(response.body) as Map<String, dynamic>;
    } catch (_) {
      throw ApiException(
        statusCode: response.statusCode,
        code: 'INVALID_RESPONSE',
        message: 'The server returned an unexpected response.',
      );
    }

    if (envelope['success'] == true) {
      return envelope['data'];
    }

    final error = envelope['error'] as Map<String, dynamic>? ?? {};
    final code = error['code'] as String? ?? 'UNKNOWN_ERROR';

    // One silent refresh-and-retry on an expired/invalid token, never on the
    // auth endpoints themselves (those failures are real credential errors).
    final isAuthRoute = path.startsWith('/auth/');
    if (response.statusCode == 401 &&
        authorized &&
        !isRetry &&
        !isAuthRoute) {
      final refreshed = await _tryRefresh();
      if (refreshed) {
        return _send(
          method,
          path,
          query: query,
          body: body,
          authorized: authorized,
          isRetry: true,
        );
      }
      await _storage.clear();
      onSessionExpired?.call();
    }

    throw ApiException(
      statusCode: response.statusCode,
      code: code,
      message: error['message'] as String? ?? 'Something went wrong.',
      details: error['details'] as Map<String, dynamic>?,
    );
  }

  Future<http.Response> _dispatch(
    String method,
    Uri uri,
    Map<String, String> headers,
    String? body,
  ) {
    switch (method) {
      case 'GET':
        return _http.get(uri, headers: headers);
      case 'POST':
        return _http.post(uri, headers: headers, body: body);
      case 'PATCH':
        return _http.patch(uri, headers: headers, body: body);
      case 'PUT':
        return _http.put(uri, headers: headers, body: body);
      case 'DELETE':
        return _http.delete(uri, headers: headers, body: body);
      default:
        throw ArgumentError('Unsupported method: $method');
    }
  }

  Future<bool> _tryRefresh() async {
    final refreshToken = await _storage.refreshToken;
    if (refreshToken == null) return false;
    try {
      final response = await _http.post(
        _uri('/auth/refresh'),
        headers: {'Content-Type': 'application/json'},
        body: jsonEncode({'refresh_token': refreshToken}),
      );
      final envelope = jsonDecode(response.body) as Map<String, dynamic>;
      if (envelope['success'] != true) return false;
      final data = envelope['data'] as Map<String, dynamic>;
      await _storage.updateAccessToken(data['access_token'] as String);
      return true;
    } catch (_) {
      return false;
    }
  }
}
