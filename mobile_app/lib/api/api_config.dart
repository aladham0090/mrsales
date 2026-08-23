import 'package:flutter/foundation.dart';

/// Backend base URL. The FastAPI dev server listens on 127.0.0.1:8000 with
/// the /api/v1 prefix (see app/main.py, app/core/config.py api_v1_prefix).
///
/// Web builds must use 127.0.0.1 rather than localhost so the origin
/// exactly matches CORS_ALLOW_ORIGINS on the backend.
class ApiConfig {
  static const String _devBaseUrl = 'http://127.0.0.1:8000/api/v1';

  static String get baseUrl {
    // Single dev target for now; swap by environment once there is a real
    // staging/prod deployment to point at.
    return _devBaseUrl;
  }

  static bool get isWeb => kIsWeb;
}
