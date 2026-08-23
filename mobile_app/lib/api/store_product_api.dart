import 'package:mr_sales/api/api_client.dart';

class StoreOwnedProduct {
  StoreOwnedProduct({
    required this.id,
    required this.storeId,
    required this.name,
    required this.description,
    required this.sku,
    required this.price,
    required this.currency,
    required this.unitQuantity,
    required this.unitName,
    required this.isActive,
  });

  factory StoreOwnedProduct.fromJson(Map<String, dynamic> json) => StoreOwnedProduct(
    id: json['id'] as String,
    storeId: json['store_id'] as String,
    name: json['name'] as String,
    description: json['description'] as String?,
    sku: json['sku'] as String?,
    price: double.parse(json['price'].toString()),
    currency: json['currency'] as String,
    unitQuantity: double.parse(json['unit_quantity'].toString()),
    unitName: json['unit_name'] as String,
    isActive: json['is_active'] as bool,
  );

  final String id;
  final String storeId;
  final String name;
  final String? description;
  final String? sku;
  final double price;
  final String currency;
  final double unitQuantity;
  final String unitName;
  final bool isActive;

  String get formattedPrice => '${price.toStringAsFixed(2)} $currency';
}

/// Wraps the store-side product CRUD endpoints (Section 9/10). Every call is
/// scoped to the authenticated store user's own store_id server-side - no
/// route here ever takes a store id.
class StoreProductApi {
  StoreProductApi(this._client);

  final ApiClient _client;

  Future<List<StoreOwnedProduct>> list({
    int limit = 50,
    int offset = 0,
    bool includeInactive = true,
    String? search,
  }) async {
    final data = await _client.get(
      '/products',
      query: {
        'limit': limit,
        'offset': offset,
        'include_inactive': includeInactive,
        if (search != null && search.isNotEmpty) 'search': search,
      },
    );
    final items = (data as Map<String, dynamic>)['items'] as List;
    return items
        .map((e) => StoreOwnedProduct.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  Future<StoreOwnedProduct> create({
    required String name,
    String? description,
    required double price,
    String currency = 'EGP',
    double unitQuantity = 1,
    String unitName = 'piece',
  }) async {
    final data = await _client.post(
      '/products',
      body: {
        'name': name,
        if (description != null && description.isNotEmpty) 'description': description,
        'price': price,
        'currency': currency,
        'unit_quantity': unitQuantity,
        'unit_name': unitName,
      },
    );
    return StoreOwnedProduct.fromJson(data as Map<String, dynamic>);
  }

  Future<StoreOwnedProduct> update(
    String productId, {
    String? name,
    String? description,
    double? price,
    bool? isActive,
  }) async {
    final data = await _client.patch(
      '/products/$productId',
      body: {
        if (name != null) 'name': name,
        if (description != null) 'description': description,
        if (price != null) 'price': price,
        if (isActive != null) 'is_active': isActive,
      },
    );
    return StoreOwnedProduct.fromJson(data as Map<String, dynamic>);
  }

  Future<void> delete(String productId) async {
    await _client.delete('/products/$productId');
  }
}
