import 'package:mr_sales/api/api_client.dart';

class ComboComponentLine {
  ComboComponentLine({required this.productId, required this.quantity});

  factory ComboComponentLine.fromJson(Map<String, dynamic> json) => ComboComponentLine(
    productId: json['product_id'] as String,
    quantity: double.parse(json['quantity'].toString()),
  );

  final String productId;
  final double quantity;

  Map<String, dynamic> toJson() => {'product_id': productId, 'quantity': quantity};
}

/// One combo (bundle of existing products sold at one price). Mirrors
/// `ComboResponse` in `app/schemas/combo.py`. Carries no stock of its own —
/// `availableQuantity` is derived live from component product stock.
class StoreCombo {
  StoreCombo({
    required this.id,
    required this.name,
    required this.price,
    required this.currency,
    required this.isActive,
    required this.components,
    required this.availableQuantity,
  });

  factory StoreCombo.fromJson(Map<String, dynamic> json) => StoreCombo(
    id: json['id'] as String,
    name: json['name'] as String,
    price: double.parse(json['price'].toString()),
    currency: json['currency'] as String,
    isActive: json['is_active'] as bool,
    components: (json['components'] as List)
        .map((e) => ComboComponentLine.fromJson(e as Map<String, dynamic>))
        .toList(),
    availableQuantity: json['available_quantity'] == null
        ? null
        : double.parse(json['available_quantity'].toString()),
  );

  final String id;
  final String name;
  final double price;
  final String currency;
  final bool isActive;
  final List<ComboComponentLine> components;
  final double? availableQuantity;

  String get formattedPrice => '${price.toStringAsFixed(2)} $currency';
}

/// Wraps the store-side combo CRUD endpoints (Items/Batches/Combos round).
/// Every call is scoped to the authenticated store user's own store_id
/// server-side.
class ComboApi {
  ComboApi(this._client);

  final ApiClient _client;

  Future<List<StoreCombo>> list({
    int limit = 100,
    int offset = 0,
    bool includeInactive = true,
    String? search,
  }) async {
    final data = await _client.get(
      '/combos',
      query: {
        'limit': limit,
        'offset': offset,
        'include_inactive': includeInactive,
        if (search != null && search.isNotEmpty) 'search': search,
      },
    );
    final items = (data as Map<String, dynamic>)['items'] as List;
    return items.map((e) => StoreCombo.fromJson(e as Map<String, dynamic>)).toList();
  }

  Future<StoreCombo> create({
    required String name,
    required double price,
    String currency = 'EGP',
    required List<ComboComponentLine> components,
  }) async {
    final data = await _client.post(
      '/combos',
      body: {
        'name': name,
        'price': price,
        'currency': currency,
        'components': components.map((line) => line.toJson()).toList(),
      },
    );
    return StoreCombo.fromJson(data as Map<String, dynamic>);
  }

  Future<StoreCombo> update(
    String comboId, {
    String? name,
    double? price,
    bool? isActive,
    List<ComboComponentLine>? components,
  }) async {
    final data = await _client.patch(
      '/combos/$comboId',
      body: {
        if (name != null) 'name': name,
        if (price != null) 'price': price,
        if (isActive != null) 'is_active': isActive,
        if (components != null)
          'components': components.map((line) => line.toJson()).toList(),
      },
    );
    return StoreCombo.fromJson(data as Map<String, dynamic>);
  }

  Future<void> delete(String comboId) async {
    await _client.delete('/combos/$comboId');
  }
}
