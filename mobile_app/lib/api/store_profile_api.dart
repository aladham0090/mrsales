import 'package:mr_sales/api/api_client.dart';

class StoreProfile {
  StoreProfile({
    required this.id,
    required this.name,
    required this.description,
    required this.ownerName,
    required this.email,
    required this.phone,
    required this.whatsappNumber,
    required this.status,
    required this.isActive,
    required this.isVerified,
  });

  factory StoreProfile.fromJson(Map<String, dynamic> json) => StoreProfile(
    id: json['id'] as String,
    name: json['name'] as String,
    description: json['description'] as String?,
    ownerName: json['owner_name'] as String,
    email: json['email'] as String?,
    phone: json['phone'] as String?,
    whatsappNumber: json['whatsapp_number'] as String?,
    status: json['status'] as String,
    isActive: json['is_active'] as bool,
    isVerified: json['is_verified'] as bool,
  );

  final String id;
  final String name;
  final String? description;
  final String ownerName;
  final String? email;
  final String? phone;
  final String? whatsappNumber;
  final String status;
  final bool isActive;
  final bool isVerified;
}

/// Wraps the store-side profile endpoints (Sections 7, 8). Every call is
/// scoped to the authenticated store user's own store server-side.
class StoreProfileApi {
  StoreProfileApi(this._client);

  final ApiClient _client;

  Future<StoreProfile> getOwn() async {
    final data = await _client.get('/stores/me');
    return StoreProfile.fromJson(data as Map<String, dynamic>);
  }

  Future<StoreProfile> update({
    String? name,
    String? description,
    String? ownerName,
    String? email,
    String? phone,
    String? whatsappNumber,
  }) async {
    final data = await _client.patch(
      '/stores/me',
      body: {
        if (name != null) 'name': name,
        if (description != null) 'description': description,
        if (ownerName != null) 'owner_name': ownerName,
        if (email != null) 'email': email,
        if (phone != null) 'phone': phone,
        if (whatsappNumber != null) 'whatsapp_number': whatsappNumber,
      },
    );
    return StoreProfile.fromJson(data as Map<String, dynamic>);
  }
}
