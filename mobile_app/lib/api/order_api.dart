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

/// Mirrors `app.core.enums.PaymentMethod`.
class PaymentMethod {
  static const cash = 'CASH';
  static const card = 'CARD';
  static const walletInstapay = 'WALLET_INSTAPAY';
  static const walletVodafone = 'WALLET_VODAFONE';

  static bool isWallet(String value) =>
      value == walletInstapay || value == walletVodafone;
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
    required this.paymentMethod,
    required this.paymentVerifiedAt,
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
    paymentMethod: json['payment_method'] as String? ?? PaymentMethod.cash,
    paymentVerifiedAt: json['payment_verified_at'] != null
        ? DateTime.parse(json['payment_verified_at'] as String)
        : null,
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
  final String paymentMethod;
  final DateTime? paymentVerifiedAt;
  final DateTime createdAt;
  final List<OrderItem> items;

  String get formattedTotal => '${total.toStringAsFixed(2)} $currency';

  /// Whether this order still needs a passed payment-photo verification
  /// before it counts as confirmed (payment-photo-verification round).
  bool get needsPaymentVerification =>
      PaymentMethod.isWallet(paymentMethod) && paymentVerifiedAt == null;

  /// Mirrors the backend's `_CUSTOMER_CANCELLABLE` set
  /// (`app/services/order_service.py`): once an order is being prepared for
  /// delivery, the customer can no longer back out of it themselves.
  bool get isCancellableByCustomer =>
      status == 'PENDING' || status == 'CONFIRMED';
}

/// One customer-submitted payment photo's review outcome. Mirrors
/// `app.core.enums.PaymentVerificationStatus`.
class PaymentVerification {
  PaymentVerification({
    required this.id,
    required this.orderId,
    required this.status,
    required this.extractedPaymentId,
    required this.extractedAmount,
    required this.extractedDate,
    required this.aiEditedSuspected,
    required this.reasoning,
  });

  factory PaymentVerification.fromJson(Map<String, dynamic> json) =>
      PaymentVerification(
        id: json['id'] as String,
        orderId: json['order_id'] as String,
        status: json['status'] as String,
        extractedPaymentId: json['extracted_payment_id'] as String?,
        extractedAmount: json['extracted_amount'] != null
            ? double.parse(json['extracted_amount'].toString())
            : null,
        extractedDate: json['extracted_date'] as String?,
        aiEditedSuspected: json['ai_edited_suspected'] as bool?,
        reasoning: json['reasoning'] as String?,
      );

  final String id;
  final String orderId;
  final String status;
  final String? extractedPaymentId;
  final double? extractedAmount;
  final String? extractedDate;
  final bool? aiEditedSuspected;
  final String? reasoning;

  bool get isPassed => status == 'PASSED';
  bool get isFailed => status == 'FAILED';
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
    String paymentMethod = PaymentMethod.cash,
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
        'payment_method': paymentMethod,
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

  /// Submits a wallet-transfer payment photo for [orderId] and returns the
  /// verification result. Runs synchronously server-side — this call
  /// completes only once the LLM has examined the photo.
  Future<PaymentVerification> submitPaymentPhoto(
    String orderId, {
    required String filename,
    required List<int> bytes,
  }) async {
    final data = await _client.postMultipart(
      '/orders/$orderId/payment-photo',
      field: 'file',
      filename: filename,
      bytes: bytes,
    );
    return PaymentVerification.fromJson(data as Map<String, dynamic>);
  }

  Future<PaymentVerification?> getPaymentVerification(String orderId) async {
    final data = await _client.get('/orders/$orderId/payment-verification');
    if (data == null) return null;
    return PaymentVerification.fromJson(data as Map<String, dynamic>);
  }
}
