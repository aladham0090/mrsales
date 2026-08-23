import 'package:mr_sales/api/api_client.dart';

class StoreDiscount {
  StoreDiscount({
    required this.id,
    required this.storeId,
    required this.productId,
    required this.name,
    required this.description,
    required this.discountType,
    required this.discountValue,
    required this.startAt,
    required this.endAt,
    required this.maxUses,
    required this.currentUses,
    required this.isActive,
  });

  factory StoreDiscount.fromJson(Map<String, dynamic> json) => StoreDiscount(
    id: json['id'] as String,
    storeId: json['store_id'] as String,
    productId: json['product_id'] as String?,
    name: json['name'] as String,
    description: json['description'] as String?,
    discountType: json['discount_type'] as String,
    discountValue: double.parse(json['discount_value'].toString()),
    startAt: DateTime.parse(json['start_at'] as String),
    endAt: json['end_at'] == null ? null : DateTime.parse(json['end_at'] as String),
    maxUses: json['max_uses'] as int?,
    currentUses: json['current_uses'] as int,
    isActive: json['is_active'] as bool,
  );

  final String id;
  final String storeId;
  final String? productId;
  final String name;
  final String? description;
  final String discountType;
  final double discountValue;
  final DateTime startAt;
  final DateTime? endAt;
  final int? maxUses;
  final int currentUses;
  final bool isActive;

  String get formattedValue => discountType == 'PERCENTAGE'
      ? '${discountValue.toStringAsFixed(discountValue % 1 == 0 ? 0 : 1)}% off'
      : '${discountValue.toStringAsFixed(2)} off';
}

/// Wraps the store-side discount endpoints (Section 12). Every call is
/// scoped to the authenticated store user's own store server-side.
///
/// The negotiation-ladder `steps` field is deliberately not exposed here -
/// authoring it is deferred to v2's dedicated prompt-engineering tooling.
class DiscountApi {
  DiscountApi(this._client);

  final ApiClient _client;

  Future<List<StoreDiscount>> list({
    int limit = 50,
    int offset = 0,
    bool includeInactive = true,
  }) async {
    final data = await _client.get(
      '/discounts',
      query: {
        'limit': limit,
        'offset': offset,
        'include_inactive': includeInactive,
      },
    );
    final items = (data as Map<String, dynamic>)['items'] as List;
    return items.map((e) => StoreDiscount.fromJson(e as Map<String, dynamic>)).toList();
  }

  Future<StoreDiscount> create({
    required String name,
    String? description,
    required String discountType,
    required double discountValue,
    String? productId,
    DateTime? endAt,
    int? maxUses,
  }) async {
    final data = await _client.post(
      '/discounts',
      body: {
        'name': name,
        if (description != null && description.isNotEmpty) 'description': description,
        'discount_type': discountType,
        'discount_value': discountValue,
        if (productId != null) 'product_id': productId,
        if (endAt != null) 'end_at': endAt.toIso8601String(),
        if (maxUses != null) 'max_uses': maxUses,
      },
    );
    return StoreDiscount.fromJson(data as Map<String, dynamic>);
  }

  Future<StoreDiscount> update(
    String discountId, {
    String? name,
    double? discountValue,
    bool? isActive,
  }) async {
    final data = await _client.patch(
      '/discounts/$discountId',
      body: {
        if (name != null) 'name': name,
        if (discountValue != null) 'discount_value': discountValue,
        if (isActive != null) 'is_active': isActive,
      },
    );
    return StoreDiscount.fromJson(data as Map<String, dynamic>);
  }

  Future<StoreDiscount> deactivate(String discountId) async {
    final data = await _client.post('/discounts/$discountId/deactivate');
    return StoreDiscount.fromJson(data as Map<String, dynamic>);
  }
}
