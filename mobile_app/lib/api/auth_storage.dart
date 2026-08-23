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

  Future<void> saveSession({
    required String accessToken,
    required String refreshToken,
    required AuthContext context,
  }) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_accessTokenKey, accessToken);
    await prefs.setString(_refreshTokenKey, refreshToken);
    await prefs.setString(_contextKey, context.name);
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
  }
}
