import 'package:shared_preferences/shared_preferences.dart';

/// Which identity context a stored token pair belongs to - mirrors the
/// backend's AuthContextType (Section 6): a token is exactly one or the
/// other, never both.
enum AuthContext { customer, storeUser }

/// Persists the access/refresh token pair and which identity context they
/// belong to. One stored session at a time - logging in as the other
/// context replaces it, matching the backend's one-context-per-token rule.
class AuthStorage {
  static const _accessTokenKey = 'mr_sales.access_token';
  static const _refreshTokenKey = 'mr_sales.refresh_token';
  static const _contextKey = 'mr_sales.auth_context';
  static const _displayNameKey = 'mr_sales.display_name';

  Future<void> saveSession({
    required String accessToken,
    required String refreshToken,
    required AuthContext context,
    String? displayName,
  }) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_accessTokenKey, accessToken);
    await prefs.setString(_refreshTokenKey, refreshToken);
    await prefs.setString(_contextKey, context.name);
    if (displayName != null) {
      await prefs.setString(_displayNameKey, displayName);
    } else {
      await prefs.remove(_displayNameKey);
    }
  }

  /// The customer's first name or the store's name, saved at sign-in/
  /// register time so a relaunch can show it without an extra round-trip -
  /// GET /auth/me returns only ids/context/permissions, not display names.
  Future<String?> get displayName async {
    final prefs = await SharedPreferences.getInstance();
    return prefs.getString(_displayNameKey);
  }

  Future<void> updateAccessToken(String accessToken) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_accessTokenKey, accessToken);
  }

  Future<String?> get accessToken async {
    final prefs = await SharedPreferences.getInstance();
    return prefs.getString(_accessTokenKey);
  }

  Future<String?> get refreshToken async {
    final prefs = await SharedPreferences.getInstance();
    return prefs.getString(_refreshTokenKey);
  }

  Future<AuthContext?> get context async {
    final prefs = await SharedPreferences.getInstance();
    final raw = prefs.getString(_contextKey);
    if (raw == null) return null;
    for (final value in AuthContext.values) {
      if (value.name == raw) return value;
    }
    return null;
  }

  Future<void> clear() async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.remove(_accessTokenKey);
    await prefs.remove(_refreshTokenKey);
    await prefs.remove(_contextKey);
    await prefs.remove(_displayNameKey);
  }
}
