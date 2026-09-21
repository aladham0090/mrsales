import 'package:mr_sales/api/api_client.dart';

/// One item (internal raw material — never sold, never discountable).
/// Mirrors `ItemResponse` in `app/schemas/item.py`.
class StoreItem {
  StoreItem({
    required this.id,
    required this.name,
    required this.description,
    required this.sku,
    required this.unitQuantity,
    required this.unitName,
    required this.costPrice,
    required this.currency,
    required this.isActive,
    required this.stockQuantity,
    required this.lowStockThreshold,
    required this.trackInventory,
  });

  factory StoreItem.fromJson(Map<String, dynamic> json) => StoreItem(
    id: json['id'] as String,
    name: json['name'] as String,
    description: json['description'] as String?,
    sku: json['sku'] as String?,
    unitQuantity: double.parse(json['unit_quantity'].toString()),
    unitName: json['unit_name'] as String,
    costPrice: json['cost_price'] == null
        ? null
        : double.parse(json['cost_price'].toString()),
    currency: json['currency'] as String,
    isActive: json['is_active'] as bool,
    stockQuantity: double.parse(json['stock_quantity'].toString()),
    lowStockThreshold: json['low_stock_threshold'] == null
        ? null
        : double.parse(json['low_stock_threshold'].toString()),
    trackInventory: json['track_inventory'] as bool? ?? true,
  );

  final String id;
  final String name;
  final String? description;
  final String? sku;
  final double unitQuantity;
  final String unitName;
  final double? costPrice;
  final String currency;
  final bool isActive;
  final double stockQuantity;
  final double? lowStockThreshold;
  final bool trackInventory;

  String get formattedStock => '${stockQuantity.toStringAsFixed(0)} $unitName';
}

/// Wraps the store-side item CRUD endpoints (Items/Batches/Combos round).
/// Every call is scoped to the authenticated store user's own store_id
/// server-side.
class ItemApi {
  ItemApi(this._client);

  final ApiClient _client;

  Future<List<StoreItem>> list({
    int limit = 100,
    int offset = 0,
    bool includeInactive = true,
    String? search,
  }) async {
    final data = await _client.get(
      '/items',
      query: {
        'limit': limit,
        'offset': offset,
        'include_inactive': includeInactive,
        if (search != null && search.isNotEmpty) 'search': search,
      },
    );
    final items = (data as Map<String, dynamic>)['items'] as List;
    return items.map((e) => StoreItem.fromJson(e as Map<String, dynamic>)).toList();
  }

  Future<StoreItem> create({
    required String name,
    String? sku,
    double unitQuantity = 1,
    String unitName = 'piece',
    double? costPrice,
    String currency = 'EGP',
  }) async {
    final data = await _client.post(
      '/items',
      body: {
        'name': name,
        if (sku != null && sku.isNotEmpty) 'sku': sku,
        'unit_quantity': unitQuantity,
        'unit_name': unitName,
        if (costPrice != null) 'cost_price': costPrice,
        'currency': currency,
      },
    );
    return StoreItem.fromJson(data as Map<String, dynamic>);
  }

  Future<StoreItem> update(
    String itemId, {
    String? name,
    String? sku,
    double? unitQuantity,
    String? unitName,
    double? costPrice,
    bool? isActive,
  }) async {
    final data = await _client.patch(
      '/items/$itemId',
      body: {
        if (name != null) 'name': name,
        if (sku != null) 'sku': sku,
        if (unitQuantity != null) 'unit_quantity': unitQuantity,
        if (unitName != null) 'unit_name': unitName,
        if (costPrice != null) 'cost_price': costPrice,
        if (isActive != null) 'is_active': isActive,
      },
    );
    return StoreItem.fromJson(data as Map<String, dynamic>);
  }

  Future<void> delete(String itemId) async {
    await _client.delete('/items/$itemId');
  }
}
