/// Thrown for any non-2xx response, or a 2xx response whose envelope has
/// `success: false`. Carries the backend's error code so callers can branch
/// on specific failures (e.g. "AI_RATE_LIMITED_MINUTE") rather than just
/// showing the message.
class ApiException implements Exception {
  const ApiException({
    required this.statusCode,
    required this.code,
    required this.message,
    this.details,
  });

  final int statusCode;
  final String code;
  final String message;
  final Map<String, dynamic>? details;

  bool get isUnauthorized => statusCode == 401;
  bool get isForbidden => statusCode == 403;
  bool get isNotFound => statusCode == 404;
  bool get isConflict => statusCode == 409;
  bool get isRateLimited => statusCode == 429;

  @override
  String toString() => 'ApiException($statusCode $code: $message)';
}

/// Thrown when the request could not reach the server at all (offline, DNS
/// failure, connection refused) - distinct from ApiException, which means
/// the server was reached and responded with an error.
class ApiConnectionException implements Exception {
  const ApiConnectionException(this.message);

  final String message;

  @override
  String toString() => 'ApiConnectionException($message)';
}
