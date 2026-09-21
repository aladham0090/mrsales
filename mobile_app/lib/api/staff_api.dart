import 'package:mr_sales/api/api_client.dart';

class StoreStaffMember {
  StoreStaffMember({
    required this.id,
    required this.storeId,
    required this.userId,
    required this.email,
    required this.role,
    required this.isActive,
    required this.createdAt,
  });

  factory StoreStaffMember.fromJson(Map<String, dynamic> json) => StoreStaffMember(
    id: json['id'] as String,
    storeId: json['store_id'] as String,
    userId: json['user_id'] as String,
    email: json['email'] as String,
    role: json['role'] as String,
    isActive: json['is_active'] as bool,
    createdAt: DateTime.parse(json['created_at'] as String),
  );

  final String id;
  final String storeId;
  final String userId;
  final String email;
  final String role;
  final bool isActive;
  final DateTime createdAt;

  String get roleLabel => switch (role) {
    'STORE_OWNER' => 'Owner',
    'STORE_MANAGER' => 'Manager',
    'STORE_EMPLOYEE' => 'Employee',
    'STORE_CASHIER' => 'Cashier',
    'STORE_DELIVERY_AGENT' => 'Delivery',
    _ => role,
  };
}

/// Wraps the store team endpoints (Section 8). Every call is scoped to the
/// authenticated store user's own store server-side. Adding a member requires
/// that person to already hold a platform account under that email - no
/// account is created on their behalf here.
class StaffApi {
  StaffApi(this._client);

  final ApiClient _client;

  static const List<String> assignableRoles = [
    'STORE_MANAGER',
    'STORE_EMPLOYEE',
    'STORE_CASHIER',
    'STORE_DELIVERY_AGENT',
    'STORE_OWNER',
  ];

  Future<List<StoreStaffMember>> list({
    int limit = 50,
    int offset = 0,
  }) async {
    final data = await _client.get(
      '/stores/me/users',
      query: {'limit': limit, 'offset': offset},
    );
    final items = data as List;
    return items
        .map((e) => StoreStaffMember.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  Future<StoreStaffMember> add({
    required String email,
    required String role,
  }) async {
    final data = await _client.post(
      '/stores/me/users',
      body: {'email': email, 'role': role},
    );
    return StoreStaffMember.fromJson(data as Map<String, dynamic>);
  }

  Future<StoreStaffMember> changeRole(String storeUserId, String role) async {
    final data = await _client.patch(
      '/stores/me/users/$storeUserId/role',
      body: {'role': role},
    );
    return StoreStaffMember.fromJson(data as Map<String, dynamic>);
  }

  Future<StoreStaffMember> deactivate(String storeUserId) async {
    final data = await _client.post('/stores/me/users/$storeUserId/deactivate');
    return StoreStaffMember.fromJson(data as Map<String, dynamic>);
  }
}
