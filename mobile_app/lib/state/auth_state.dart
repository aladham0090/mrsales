import 'package:flutter/material.dart';
import 'package:mr_sales/api/api_client.dart';
import 'package:mr_sales/api/api_exception.dart';
import 'package:mr_sales/api/auth_api.dart';
import 'package:mr_sales/api/auth_storage.dart';

enum AuthStatus { unknown, signedOut, customer, store }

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

  ApiClient get client => _client;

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
    } else {
      _storeName = displayName;
      _status = AuthStatus.store;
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
