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
/// Release / Play Store builds use [_prodBaseUrl]. It MUST be HTTPS -
/// Android blocks cleartext HTTP by default (API 28+) and Google Play
/// requires TLS. A `--dart-define=API_BASE_URL=...` at build time overrides
/// everything, which is the recommended way to point a build at staging or
/// production without editing this file.
///
/// +-------------------------------------------------------------------+
/// |  !!  BEFORE THE REAL PLAY STORE BUILD  !!                         |
/// |  Replace `_prodBaseUrl` below (or pass --dart-define) with the    |
/// |  real Hostinger VPS domain over HTTPS, e.g.                       |
/// |      https://api.your-real-domain.com/api/v1                      |
/// |  The value shipped here is a PLACEHOLDER; the app cannot reach a  |
/// |  backend until it is set.                                         |
/// +-------------------------------------------------------------------+
class ApiConfig {
  static const String _devBaseUrl = 'http://127.0.0.1:8000/api/v1';

  // TODO(vps): replace with the real HTTPS domain on the Hostinger VPS.
  static const String _prodBaseUrl = 'https://api.CHANGEME.com/api/v1';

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
