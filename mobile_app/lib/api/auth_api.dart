import 'package:mr_sales/api/api_client.dart';

/// Result of a successful customer registration/login - mirrors
/// CustomerAuthResult (app/schemas/auth.py).
class CustomerAuthResult {
  CustomerAuthResult({
    required this.accessToken,
    required this.refreshToken,
    required this.customerId,
    required this.userId,
    required this.email,
    required this.firstName,
    this.lastName,
  });

  factory CustomerAuthResult.fromJson(Map<String, dynamic> json) {
    final tokens = json['tokens'] as Map<String, dynamic>;
    final identity = json['identity'] as Map<String, dynamic>;
    return CustomerAuthResult(
      accessToken: tokens['access_token'] as String,
      refreshToken: tokens['refresh_token'] as String,
      customerId: identity['customer_id'] as String,
      userId: identity['user_id'] as String,
      email: identity['email'] as String,
      firstName: identity['first_name'] as String,
      lastName: identity['last_name'] as String?,
    );
  }

  final String accessToken;
  final String refreshToken;
  final String customerId;
  final String userId;
  final String email;
  final String firstName;
  final String? lastName;
}

/// Result of a successful store-user registration/login - mirrors
/// StoreAuthResult (app/schemas/auth.py).
class StoreAuthResult {
  StoreAuthResult({
    required this.accessToken,
    required this.refreshToken,
    required this.storeId,
    required this.storeUserId,
    required this.userId,
    required this.storeName,
    required this.email,
    required this.role,
  });

  factory StoreAuthResult.fromJson(Map<String, dynamic> json) {
    final tokens = json['tokens'] as Map<String, dynamic>;
    final identity = json['identity'] as Map<String, dynamic>;
    return StoreAuthResult(
      accessToken: tokens['access_token'] as String,
      refreshToken: tokens['refresh_token'] as String,
      storeId: identity['store_id'] as String,
      storeUserId: identity['store_user_id'] as String,
      userId: identity['user_id'] as String,
      storeName: identity['store_name'] as String,
      email: identity['email'] as String,
      role: identity['role'] as String,
    );
  }

  final String accessToken;
  final String refreshToken;
  final String storeId;
  final String storeUserId;
  final String userId;
  final String storeName;
  final String email;
  final String role;
}

/// Result of a successful admin login - mirrors AdminTokenResponse
/// (app/schemas/admin.py). Flat, not wrapped in tokens/identity like the
/// other two: there is no refresh token and no store/customer identity to
/// report, just the single hardcoded admin account.
class AdminAuthResult {
  AdminAuthResult({required this.accessToken});

  factory AdminAuthResult.fromJson(Map<String, dynamic> json) {
    return AdminAuthResult(accessToken: json['access_token'] as String);
  }

  final String accessToken;
}

/// Wraps the two identity-context auth flows (Section 6/19). There is
/// deliberately no combined "login" call - callers pick customer or store.
class AuthApi {
  AuthApi(this._client);

  final ApiClient _client;

  Future<CustomerAuthResult> registerCustomer({
    required String email,
    required String password,
    required String firstName,
    String? lastName,
    String? phone,
  }) async {
    final data = await _client.post(
      '/auth/register/customer',
      body: {
        'email': email,
        'password': password,
        'first_name': firstName,
        if (lastName != null && lastName.isNotEmpty) 'last_name': lastName,
        if (phone != null && phone.isNotEmpty) 'phone': phone,
      },
      authorized: false,
    );
    return CustomerAuthResult.fromJson(data as Map<String, dynamic>);
  }

  Future<StoreAuthResult> registerStore({
    required String email,
    required String password,
    required String storeName,
    required String ownerName,
    String? storePhone,
    String? whatsappNumber,
  }) async {
    final data = await _client.post(
      '/auth/register/store',
      body: {
        'email': email,
        'password': password,
        'store_name': storeName,
        'owner_name': ownerName,
        if (storePhone != null && storePhone.isNotEmpty)
          'store_phone': storePhone,
        if (whatsappNumber != null && whatsappNumber.isNotEmpty)
          'whatsapp_number': whatsappNumber,
      },
      authorized: false,
    );
    return StoreAuthResult.fromJson(data as Map<String, dynamic>);
  }

  Future<CustomerAuthResult> loginCustomer({
    required String email,
    required String password,
  }) async {
    final data = await _client.post(
      '/auth/customer/login',
      body: {'email': email, 'password': password},
      authorized: false,
    );
    return CustomerAuthResult.fromJson(data as Map<String, dynamic>);
  }

  Future<StoreAuthResult> loginStore({
    required String email,
    required String password,
    String? storeId,
  }) async {
    final data = await _client.post(
      '/auth/store/login',
      body: {
        'email': email,
        'password': password,
        if (storeId != null) 'store_id': storeId,
      },
      authorized: false,
    );
    return StoreAuthResult.fromJson(data as Map<String, dynamic>);
  }

  /// Logs in as a customer with a verified Google ID token, or silently
  /// registers a new customer if the email has no account yet - the backend
  /// decides which; the app just relays the token.
  Future<CustomerAuthResult> authCustomerGoogle(String idToken) async {
    final data = await _client.post(
      '/auth/customer/google',
      body: {'id_token': idToken},
      authorized: false,
    );
    return CustomerAuthResult.fromJson(data as Map<String, dynamic>);
  }

  /// Logs in as a store owner with a verified Google ID token, or registers
  /// a brand-new store (using [storeName] if this is a fresh signup).
  Future<StoreAuthResult> authStoreGoogle(String idToken, {String? storeName}) async {
    final data = await _client.post(
      '/auth/store/google',
      body: {
        'id_token': idToken,
        if (storeName != null && storeName.isNotEmpty) 'store_name': storeName,
      },
      authorized: false,
    );
    return StoreAuthResult.fromJson(data as Map<String, dynamic>);
  }

  /// Logs in as the single hardcoded platform admin. Not linked from any
  /// normal sign-in screen (Section: admin dashboard round).
  Future<AdminAuthResult> loginAdmin({
    required String email,
    required String password,
  }) async {
    final data = await _client.post(
      '/admin/auth/login',
      body: {'email': email, 'password': password},
      authorized: false,
    );
    return AdminAuthResult.fromJson(data as Map<String, dynamic>);
  }

  Future<void> logout({String? refreshToken}) async {
    await _client.post(
      '/auth/logout',
      body: {if (refreshToken != null) 'refresh_token': refreshToken},
    );
  }

  /// Changes the signed-in account's password. The backend verifies
  /// [oldPassword] against the stored hash; a wrong old password comes back
  /// as an ApiException with a message the UI can show directly.
  Future<void> changePassword({
    required String oldPassword,
    required String newPassword,
  }) async {
    await _client.post(
      '/auth/me/password',
      body: {'old_password': oldPassword, 'new_password': newPassword},
    );
  }

  Future<Map<String, dynamic>> me() async {
    final data = await _client.get('/auth/me');
    return data as Map<String, dynamic>;
  }
}
