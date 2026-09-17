import 'package:flutter/material.dart';
import 'package:mr_sales/api/api_client.dart';
import 'package:mr_sales/api/api_exception.dart';
import 'package:mr_sales/api/auth_api.dart';
import 'package:mr_sales/api/auth_storage.dart';
import 'package:mr_sales/api/entitlements_api.dart';

enum AuthStatus { unknown, signedOut, customer, store, admin }

/// App-wide session state, following the same ChangeNotifier + Provider
/// pattern as ThemeNotifier (theme.dart). Owns the ApiClient/AuthApi
/// instances the rest of the app should share, so there is exactly one
/// token store and one in-flight-refresh path.
class AuthState extends ChangeNotifier {
  AuthState() {
    _client.onSessionExpired = () {
      _status = AuthStatus.signedOut;
      _error = 'Your session has expired. Please sign in again.';
      notifyListeners();
    };
    _restore();
  }

  final ApiClient _client = ApiClient();
  final AuthStorage _storage = AuthStorage();
  late final AuthApi authApi = AuthApi(_client);
  late final EntitlementsApi _entitlementsApi = EntitlementsApi(_client);

  ApiClient get client => _client;

  /// The signed-in store's subscription tier + unlocked drawer features.
  /// Free-tier fallback until [refreshStoreEntitlements] first succeeds, so
  /// paid tiles stay hidden rather than flashing in. Only meaningful while
  /// [status] is [AuthStatus.store].
  StoreEntitlements _storeEntitlements = StoreEntitlements.freeFallback();
  StoreEntitlements get storeEntitlements => _storeEntitlements;

  /// Convenience for widgets: does the current store tier unlock [feature]?
  bool storeCan(String feature) => _storeEntitlements.can(feature);

  AuthStatus _status = AuthStatus.unknown;
  AuthStatus get status => _status;

  String? _error;
  String? get error => _error;

  String? _customerFirstName;
  String? get customerFirstName => _customerFirstName;

  String? _storeName;
  String? get storeName => _storeName;

  bool _isLoading = false;
  bool get isLoading => _isLoading;

  Future<void> _restore() async {
    final context = await _storage.context;
    final token = await _storage.accessToken;
    if (context == null || token == null) {
      _status = AuthStatus.signedOut;
      notifyListeners();
      return;
    }
    // Trust the stored context optimistically; a stale/expired token still
    // surfaces correctly the first time a real request 401s.
    final displayName = await _storage.displayName;
    if (context == AuthContext.customer) {
      _customerFirstName = displayName;
      _status = AuthStatus.customer;
    } else if (context == AuthContext.storeUser) {
      _storeName = displayName;
      _status = AuthStatus.store;
    } else {
      // Admin has no refresh token, so a session that has expired since
      // the app was last open cannot silently restore - the first admin
      // request 401s and onSessionExpired already routes back to signed
      // out, same as any other expired session.
      _status = AuthStatus.admin;
    }
    notifyListeners();
    if (_status == AuthStatus.store) {
      await refreshStoreEntitlements();
    }
  }

  /// Fetches the store's tier + feature entitlements. Called after any store
  /// sign-in/registration and on restore. A failure keeps the free-tier
  /// fallback rather than throwing — the drawer just shows fewer tiles.
  Future<void> refreshStoreEntitlements() async {
    if (_status != AuthStatus.store) return;
    try {
      _storeEntitlements = await _entitlementsApi.fetch();
    } catch (_) {
      _storeEntitlements = StoreEntitlements.freeFallback();
    }
    notifyListeners();
  }

  Future<bool> registerCustomer({
    required String email,
    required String password,
    required String firstName,
    String? lastName,
    String? phone,
  }) => _run(() async {
    final result = await authApi.registerCustomer(
      email: email,
      password: password,
      firstName: firstName,
      lastName: lastName,
      phone: phone,
    );
    await _storage.saveSession(
      accessToken: result.accessToken,
      refreshToken: result.refreshToken,
      context: AuthContext.customer,
      displayName: result.firstName,
    );
    _customerFirstName = result.firstName;
    _status = AuthStatus.customer;
  });

  Future<bool> loginCustomer({
    required String email,
    required String password,
  }) => _run(() async {
    final result = await authApi.loginCustomer(email: email, password: password);
    await _storage.saveSession(
      accessToken: result.accessToken,
      refreshToken: result.refreshToken,
      context: AuthContext.customer,
      displayName: result.firstName,
    );
    _customerFirstName = result.firstName;
    _status = AuthStatus.customer;
  });

  Future<bool> registerStore({
    required String email,
    required String password,
    required String storeName,
    required String ownerName,
  }) => _run(() async {
    final result = await authApi.registerStore(
      email: email,
      password: password,
      storeName: storeName,
      ownerName: ownerName,
    );
    await _storage.saveSession(
      accessToken: result.accessToken,
      refreshToken: result.refreshToken,
      context: AuthContext.storeUser,
      displayName: result.storeName,
    );
    _storeName = result.storeName;
    _status = AuthStatus.store;
    await refreshStoreEntitlements();
  });

  Future<bool> loginStore({
    required String email,
    required String password,
    String? storeId,
  }) => _run(() async {
    final result = await authApi.loginStore(
      email: email,
      password: password,
      storeId: storeId,
    );
    await _storage.saveSession(
      accessToken: result.accessToken,
      refreshToken: result.refreshToken,
      context: AuthContext.storeUser,
      displayName: result.storeName,
    );
    _storeName = result.storeName;
    _status = AuthStatus.store;
    await refreshStoreEntitlements();
  });

  /// Signs in with a verified Google ID token as a customer. The backend
  /// logs in an existing account or silently registers a new one - either
  /// way this looks exactly like [loginCustomer] from here on.
  Future<bool> loginCustomerWithGoogle(String idToken) => _run(() async {
    final result = await authApi.authCustomerGoogle(idToken);
    await _storage.saveSession(
      accessToken: result.accessToken,
      refreshToken: result.refreshToken,
      context: AuthContext.customer,
      displayName: result.firstName,
    );
    _customerFirstName = result.firstName;
    _status = AuthStatus.customer;
  });

  /// Signs in with a verified Google ID token as a store owner. [storeName]
  /// is only used if this Google account has no store yet.
  Future<bool> loginStoreWithGoogle(String idToken, {String? storeName}) => _run(() async {
    final result = await authApi.authStoreGoogle(idToken, storeName: storeName);
    await _storage.saveSession(
      accessToken: result.accessToken,
      refreshToken: result.refreshToken,
      context: AuthContext.storeUser,
      displayName: result.storeName,
    );
    _storeName = result.storeName;
    _status = AuthStatus.store;
    await refreshStoreEntitlements();
  });

  /// Signs in as the single hardcoded platform admin. Not reachable from
  /// any normal sign-in screen - only a caller that already knows the
  /// dedicated admin route gets here. No refresh token: see
  /// AuthStorage.saveSession.
  Future<bool> loginAdmin({
    required String email,
    required String password,
  }) => _run(() async {
    final result = await authApi.loginAdmin(email: email, password: password);
    await _storage.saveSession(
      accessToken: result.accessToken,
      context: AuthContext.admin,
    );
    _status = AuthStatus.admin;
  });

  /// Changes the current account's password. Returns true on success;
  /// on failure [error] holds the backend message (e.g. wrong old password).
  Future<bool> changePassword({
    required String oldPassword,
    required String newPassword,
  }) => _run(() async {
    await authApi.changePassword(
      oldPassword: oldPassword,
      newPassword: newPassword,
    );
  });

  /// Keeps the drawer/dashboard header in sync after the store renames
  /// itself via the profile screen - GET /auth/me has no display name to
  /// re-fetch from, so the caller passes the new name through directly.
  Future<void> updateStoreDisplayName(String name) async {
    _storeName = name;
    await _storage.saveSession(
      accessToken: (await _storage.accessToken)!,
      refreshToken: (await _storage.refreshToken)!,
      context: AuthContext.storeUser,
      displayName: name,
    );
    notifyListeners();
  }

  /// Same purpose as [updateStoreDisplayName] but for the customer identity.
  Future<void> updateCustomerDisplayName(String firstName) async {
    _customerFirstName = firstName;
    await _storage.saveSession(
      accessToken: (await _storage.accessToken)!,
      refreshToken: (await _storage.refreshToken)!,
      context: AuthContext.customer,
      displayName: firstName,
    );
    notifyListeners();
  }

  Future<void> signOut() async {
    final refreshToken = await _storage.refreshToken;
    try {
      await authApi.logout(refreshToken: refreshToken);
    } catch (_) {
      // Best-effort revoke; the local session is cleared regardless.
    }
    await _storage.clear();
    _customerFirstName = null;
    _storeName = null;
    _storeEntitlements = StoreEntitlements.freeFallback();
    _status = AuthStatus.signedOut;
    notifyListeners();
  }

  Future<bool> _run(Future<void> Function() action) async {
    _isLoading = true;
    _error = null;
    notifyListeners();
    try {
      await action();
      return true;
    } on ApiException catch (e) {
      _error = e.message;
      return false;
    } on ApiConnectionException catch (e) {
      _error = e.message;
      return false;
    } finally {
      _isLoading = false;
      notifyListeners();
    }
  }
}
