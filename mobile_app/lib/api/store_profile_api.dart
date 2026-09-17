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
    required this.businessCategory,
    required this.portfolioNotes,
    required this.cancellationWindowDays,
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
    businessCategory: json['business_category'] as String?,
    portfolioNotes: json['portfolio_notes'] as String?,
    cancellationWindowDays: json['cancellation_window_days'] as int?,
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
  final String? businessCategory;
  final String? portfolioNotes;
  final int? cancellationWindowDays;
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
    String? businessCategory,
    String? portfolioNotes,
    int? cancellationWindowDays,
    bool clearCancellationWindow = false,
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
        if (businessCategory != null) 'business_category': businessCategory,
        if (portfolioNotes != null) 'portfolio_notes': portfolioNotes,
        if (clearCancellationWindow)
          'cancellation_window_days': null
        else if (cancellationWindowDays != null)
          'cancellation_window_days': cancellationWindowDays,
      },
    );
    return StoreProfile.fromJson(data as Map<String, dynamic>);
  }
}
