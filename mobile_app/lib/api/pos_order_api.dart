import 'package:mr_sales/api/api_client.dart';

/// Payment methods a POS sale can use. Values match `PaymentMethod` in
/// `app/core/enums.py`.
class PosPaymentMethod {
  static const cash = 'CASH';
  static const card = 'CARD';
  static const walletInstapay = 'WALLET_INSTAPAY';
  static const walletVodafone = 'WALLET_VODAFONE';
}

class PosOrderItem {
  PosOrderItem({
    required this.productId,
    required this.name,
    required this.unitPrice,
    required this.quantity,
    required this.discount,
    required this.lineTotal,
  });

  factory PosOrderItem.fromJson(Map<String, dynamic> j) => PosOrderItem(
        productId: j['product_id'] as String,
        name: j['product_name_snapshot'] as String,
        unitPrice: double.parse(j['unit_price_snapshot'].toString()),
        quantity: j['quantity'] as int,
        discount: double.parse(j['discount_snapshot'].toString()),
        lineTotal: double.parse(j['line_total'].toString()),
      );

  final String productId;
  final String name;
  final double unitPrice;
  final int quantity;
  final double discount;
  final double lineTotal;
}

class PosOrder {
  PosOrder({
    required this.id,
    required this.status,
    required this.paymentMethod,
    required this.receiptNumber,
    required this.subtotal,
    required this.discountTotal,
    required this.total,
    required this.currency,
    required this.completedAt,
    required this.voidedAt,
    required this.items,
  });

  factory PosOrder.fromJson(Map<String, dynamic> j) => PosOrder(
        id: j['id'] as String,
        status: j['status'] as String,
        paymentMethod: j['payment_method'] as String,
        receiptNumber: j['receipt_number'] as int?,
        subtotal: double.parse(j['subtotal'].toString()),
        discountTotal: double.parse(j['discount_total'].toString()),
        total: double.parse(j['total'].toString()),
        currency: j['currency'] as String,
        completedAt: j['completed_at'] == null
            ? null
            : DateTime.parse(j['completed_at'] as String),
        voidedAt: j['voided_at'] == null
            ? null
            : DateTime.parse(j['voided_at'] as String),
        items: ((j['items'] as List?) ?? const [])
            .map((e) => PosOrderItem.fromJson(e as Map<String, dynamic>))
            .toList(),
      );

  final String id;
  final String status;
  final String paymentMethod;
  final int? receiptNumber;
  final double subtotal;
  final double discountTotal;
  final double total;
  final String currency;
  final DateTime? completedAt;
  final DateTime? voidedAt;
  final List<PosOrderItem> items;

  bool get isCompleted => status == 'COMPLETED';
  bool get isPending => status == 'PENDING';
  bool get isVoided => status == 'VOIDED';
}

class LowStockFlag {
  LowStockFlag({required this.productId, required this.name, required this.remaining});

  factory LowStockFlag.fromJson(Map<String, dynamic> j) => LowStockFlag(
        productId: j['product_id'] as String,
        name: j['name'] as String,
        remaining: double.parse(j['remaining_quantity'].toString()),
      );

  final String productId;
  final String name;
  final double remaining;
}

class PosOrderCreateResult {
  PosOrderCreateResult({
    required this.order,
    required this.lowStock,
    required this.pendingReason,
    required this.walletNumber,
  });

  factory PosOrderCreateResult.fromJson(Map<String, dynamic> j) =>
      PosOrderCreateResult(
        order: PosOrder.fromJson(j['order'] as Map<String, dynamic>),
        lowStock: ((j['low_stock'] as List?) ?? const [])
            .map((e) => LowStockFlag.fromJson(e as Map<String, dynamic>))
            .toList(),
        pendingReason: j['pending_reason'] as String?,
        walletNumber: j['wallet_number'] as String?,
      );

  final PosOrder order;
  final List<LowStockFlag> lowStock;
  final String? pendingReason;
  final String? walletNumber;
}

class PosReceiptLine {
  PosReceiptLine({
    required this.name,
    required this.quantity,
    required this.unitPrice,
    required this.discount,
    required this.lineTotal,
  });

  factory PosReceiptLine.fromJson(Map<String, dynamic> j) => PosReceiptLine(
        name: j['name'] as String,
        quantity: j['quantity'] as int,
        unitPrice: double.parse(j['unit_price'].toString()),
        discount: double.parse(j['discount'].toString()),
        lineTotal: double.parse(j['line_total'].toString()),
      );

  final String name;
  final int quantity;
  final double unitPrice;
  final double discount;
  final double lineTotal;
}

class PosReceipt {
  PosReceipt({
    required this.receiptNumber,
    required this.storeName,
    required this.status,
    required this.paymentMethod,
    required this.issuedAt,
    required this.currency,
    required this.lines,
    required this.subtotal,
    required this.discountTotal,
    required this.total,
  });

  factory PosReceipt.fromJson(Map<String, dynamic> j) => PosReceipt(
        receiptNumber: j['receipt_number'] as int?,
        storeName: j['store_name'] as String,
        status: j['status'] as String,
        paymentMethod: j['payment_method'] as String,
        issuedAt: j['issued_at'] == null
            ? null
            : DateTime.parse(j['issued_at'] as String),
        currency: j['currency'] as String,
        lines: ((j['lines'] as List?) ?? const [])
            .map((e) => PosReceiptLine.fromJson(e as Map<String, dynamic>))
            .toList(),
        subtotal: double.parse(j['subtotal'].toString()),
        discountTotal: double.parse(j['discount_total'].toString()),
        total: double.parse(j['total'].toString()),
      );

  final int? receiptNumber;
  final String storeName;
  final String status;
  final String paymentMethod;
  final DateTime? issuedAt;
  final String currency;
  final List<PosReceiptLine> lines;
  final double subtotal;
  final double discountTotal;
  final double total;
}

class PosCashSummary {
  PosCashSummary({
    required this.currency,
    required this.poolBalance,
    required this.completedOrdersToday,
    required this.totalTakenToday,
  });

  factory PosCashSummary.fromJson(Map<String, dynamic> j) => PosCashSummary(
        currency: j['currency'] as String,
        poolBalance: double.parse(j['pool_balance'].toString()),
        completedOrdersToday: j['completed_orders_today'] as int,
        totalTakenToday: double.parse(j['total_taken_today'].toString()),
      );

  final String currency;
  final double poolBalance;
  final int completedOrdersToday;
  final double totalTakenToday;
}

/// Wraps the store-side in-store POS endpoints
/// (`app/api/v1/pos_order_routes.py`). Requires `pos_order:create` (cashier
/// tier and up) AND a paid subscription server-side.
class PosOrderApi {
  PosOrderApi(this._client);

  final ApiClient _client;

  Future<PosOrderCreateResult> create({
    required List<({String productId, int quantity})> lines,
    List<({String comboId, int quantity})> combos = const [],
    required String paymentMethod,
    required String idempotencyKey,
  }) async {
    final data = await _client.post(
      '/stores/me/pos-orders',
      body: {
        'items': [
          for (final l in lines)
            {'product_id': l.productId, 'quantity': l.quantity}
        ],
        'combos': [
          for (final c in combos) {'combo_id': c.comboId, 'quantity': c.quantity}
        ],
        'payment_method': paymentMethod,
        'idempotency_key': idempotencyKey,
      },
    );
    return PosOrderCreateResult.fromJson(data as Map<String, dynamic>);
  }

  Future<PosReceipt> receipt(String posOrderId) async {
    final data = await _client.get('/stores/me/pos-orders/$posOrderId/receipt');
    return PosReceipt.fromJson(data as Map<String, dynamic>);
  }

  Future<PosCashSummary> summary() async {
    final data = await _client.get('/stores/me/pos-orders/summary');
    return PosCashSummary.fromJson(data as Map<String, dynamic>);
  }

  Future<List<PosOrder>> list({int limit = 50, int offset = 0, String? status}) async {
    final data = await _client.get(
      '/stores/me/pos-orders',
      query: {
        'limit': limit,
        'offset': offset,
        if (status != null) 'pos_status': status,
      },
    );
    final items = (data as Map<String, dynamic>)['items'] as List;
    return items
        .map((e) => PosOrder.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  Future<PosOrder> voidOrder(String posOrderId) async {
    final data = await _client.post('/stores/me/pos-orders/$posOrderId/void');
    return PosOrder.fromJson(data as Map<String, dynamic>);
  }
}
