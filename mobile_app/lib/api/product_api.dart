import 'package:mr_sales/api/api_client.dart';

class StoreProduct {
  StoreProduct({
    required this.id,
    required this.storeId,
    required this.name,
    required this.description,
    required this.price,
    required this.currency,
    required this.unitQuantity,
    required this.unitName,
  });

  factory StoreProduct.fromJson(Map<String, dynamic> json) => StoreProduct(
    id: json['id'] as String,
    storeId: json['store_id'] as String,
    name: json['name'] as String,
    description: json['description'] as String?,
    price: double.parse(json['price'].toString()),
    currency: json['currency'] as String,
    unitQuantity: double.parse(json['unit_quantity'].toString()),
    unitName: json['unit_name'] as String,
  );

  final String id;
  final String storeId;
  final String name;
  final String? description;
  final double price;
  final String currency;
  final double unitQuantity;
  final String unitName;

  String get formattedPrice => '${price.toStringAsFixed(2)} $currency';
}

/// Wraps the public/customer-facing product endpoints (Section 9). Store-side
/// catalog management (create/update/delete) is a separate, not-yet-wired
/// concern for the store dashboard.
class ProductApi {
  ProductApi(this._client);

  final ApiClient _client;

  Future<List<StoreProduct>> search({
    String? query,
    String? storeId,
    int limit = 30,
    int offset = 0,
  }) async {
    final data = await _client.get(
      '/products/search',
      query: {
        if (query != null && query.isNotEmpty) 'query': query,
        if (storeId != null) 'store_id': storeId,
        'limit': limit,
        'offset': offset,
      },
    );
    return (data as List)
        .map((e) => StoreProduct.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  Future<StoreProduct> getPublic(String productId) async {
    final data = await _client.get('/products/$productId/public');
    return StoreProduct.fromJson(data as Map<String, dynamic>);
  }
}
