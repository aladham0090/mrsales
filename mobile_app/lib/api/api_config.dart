import 'package:flutter/foundation.dart';

/// Backend base URL.
///
/// The FastAPI server exposes everything under the `/api/v1` prefix
/// (see app/main.py, app/core/config.py `api_v1_prefix`).
///
/// Local development: the dev server listens on 127.0.0.1:8000. Web builds
/// must use 127.0.0.1 rather than localhost so the origin exactly matches
/// `CORS_ALLOW_ORIGINS` on the backend.
///
/// Release / Play Store builds use [_prodBaseUrl], which points at the
/// Hostinger VPS over HTTPS (Android blocks cleartext HTTP by default on
/// API 28+ and Google Play requires TLS). A `--dart-define=API_BASE_URL=...`
/// at build time still overrides everything, for pointing a build at staging
/// or an alternate environment without editing this file.
class ApiConfig {
  static const String _devBaseUrl = 'http://127.0.0.1:8000/api/v1';

  static const String _prodBaseUrl = 'https://api.mrsales.store/api/v1';

  /// Build-time override:
  ///   flutter build appbundle \
  ///     --dart-define=API_BASE_URL=https://api.example.com/api/v1
  static const String _override =
      String.fromEnvironment('API_BASE_URL', defaultValue: '');

  static String get baseUrl {
    if (_override.isNotEmpty) return _override;
    return kReleaseMode ? _prodBaseUrl : _devBaseUrl;
  }

  static bool get isWeb => kIsWeb;
}
