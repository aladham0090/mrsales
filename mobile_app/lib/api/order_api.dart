import 'package:mr_sales/api/api_client.dart';

class OrderItem {
  OrderItem({
    required this.id,
    required this.productId,
    required this.productNameSnapshot,
    required this.unitPriceSnapshot,
    required this.quantity,
    required this.discountSnapshot,
    required this.lineTotal,
  });

  factory OrderItem.fromJson(Map<String, dynamic> json) => OrderItem(
    id: json['id'] as String,
    productId: json['product_id'] as String,
    productNameSnapshot: json['product_name_snapshot'] as String,
    unitPriceSnapshot: double.parse(json['unit_price_snapshot'].toString()),
    quantity: json['quantity'] as int,
    discountSnapshot: double.parse(json['discount_snapshot'].toString()),
    lineTotal: double.parse(json['line_total'].toString()),
  );

  final String id;
  final String productId;
  final String productNameSnapshot;
  final double unitPriceSnapshot;
  final int quantity;
  final double discountSnapshot;
  final double lineTotal;
}

class Order {
  Order({
    required this.id,
    required this.storeId,
    required this.status,
    required this.subtotal,
    required this.discountTotal,
    required this.deliveryFee,
    required this.total,
    required this.currency,
    required this.shippingAddress,
    required this.createdAt,
    required this.items,
  });

  factory Order.fromJson(Map<String, dynamic> json) => Order(
    id: json['id'] as String,
    storeId: json['store_id'] as String,
    status: json['status'] as String,
    subtotal: double.parse(json['subtotal'].toString()),
    discountTotal: double.parse(json['discount_total'].toString()),
    deliveryFee: double.parse(json['delivery_fee'].toString()),
    total: double.parse(json['total'].toString()),
    currency: json['currency'] as String,
    shippingAddress: json['shipping_address'] as String?,
    createdAt: DateTime.parse(json['created_at'] as String),
    items: (json['items'] as List)
        .map((e) => OrderItem.fromJson(e as Map<String, dynamic>))
        .toList(),
  );

  final String id;
  final String storeId;
  final String status;
  final double subtotal;
  final double discountTotal;
  final double deliveryFee;
  final double total;
  final String currency;
  final String? shippingAddress;
  final DateTime createdAt;
  final List<OrderItem> items;

  String get formattedTotal => '${total.toStringAsFixed(2)} $currency';

  /// Mirrors the backend's `_CUSTOMER_CANCELLABLE` set
  /// (`app/services/order_service.py`): once an order is being prepared for
  /// delivery, the customer can no longer back out of it themselves.
  bool get isCancellableByCustomer =>
      status == 'PENDING' || status == 'CONFIRMED';
}

/// Wraps the customer-facing order endpoints (Section 16). Every money
/// figure on the response is computed server-side by PricingService - the
/// client only ever sends product ids and quantities.
class OrderApi {
  OrderApi(this._client);

  final ApiClient _client;

  Future<Order> create({
    required String storeId,
    required List<({String productId, int quantity})> items,
    required String idempotencyKey,
    bool deliveryRequested = false,
    String? shippingAddress,
    String? sessionId,
  }) async {
    final data = await _client.post(
      '/orders',
      body: {
        'store_id': storeId,
        'items': [
          for (final item in items)
            {'product_id': item.productId, 'quantity': item.quantity},
        ],
        'delivery_requested': deliveryRequested,
        if (sessionId != null) 'session_id': sessionId,
        if (shippingAddress != null) 'shipping_address': shippingAddress,
        'idempotency_key': idempotencyKey,
      },
    );
    return Order.fromJson(data as Map<String, dynamic>);
  }

  Future<List<Order>> listOwn({int limit = 50, int offset = 0}) async {
    final data = await _client.get(
      '/orders',
      query: {'limit': limit, 'offset': offset},
    );
    final items = (data as Map<String, dynamic>)['items'] as List;
    return items.map((e) => Order.fromJson(e as Map<String, dynamic>)).toList();
  }

  Future<Order> getOwn(String orderId) async {
    final data = await _client.get('/orders/$orderId');
    return Order.fromJson(data as Map<String, dynamic>);
  }

  Future<Order> cancelOwn(String orderId) async {
    final data = await _client.post('/orders/$orderId/cancel');
    return Order.fromJson(data as Map<String, dynamic>);
  }
}
