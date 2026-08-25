import 'package:mr_sales/api/api_client.dart';
import 'package:mr_sales/api/api_exception.dart';

/// One line item on a purchase order. `quantityReceived` is the running total
/// across however many partial deliveries have arrived so far.
class PurchaseOrderItem {
  PurchaseOrderItem({
    required this.id,
    required this.productId,
    required this.quantityOrdered,
    required this.quantityReceived,
    required this.unitCost,
    required this.lineTotal,
  });

  factory PurchaseOrderItem.fromJson(Map<String, dynamic> json) =>
      PurchaseOrderItem(
        id: json['id'] as String,
        productId: json['product_id'] as String,
        quantityOrdered: double.parse(json['quantity_ordered'].toString()),
        quantityReceived: double.parse(json['quantity_received'].toString()),
        unitCost: double.parse(json['unit_cost'].toString()),
        lineTotal: double.parse(json['line_total'].toString()),
      );

  final String id;
  final String productId;
  final double quantityOrdered;
  final double quantityReceived;
  final double unitCost;
  final double lineTotal;

  double get quantityOutstanding {
    final remaining = quantityOrdered - quantityReceived;
    return remaining < 0 ? 0 : remaining;
  }

  bool get isFullyReceived => quantityOutstanding <= 0;
}

class PurchaseOrderPayment {
  PurchaseOrderPayment({
    required this.id,
    required this.amount,
    required this.paidAt,
    required this.method,
    required this.notes,
  });

  factory PurchaseOrderPayment.fromJson(Map<String, dynamic> json) =>
      PurchaseOrderPayment(
        id: json['id'] as String,
        amount: double.parse(json['amount'].toString()),
        paidAt: DateTime.parse(json['paid_at'] as String),
        method: json['method'] as String?,
        notes: json['notes'] as String?,
      );

  final String id;
  final double amount;
  final DateTime paidAt;
  final String? method;
  final String? notes;
}

class PurchaseOrder {
  PurchaseOrder({
    required this.id,
    required this.supplierId,
    required this.poNumber,
    required this.status,
    required this.paymentStatus,
    required this.subtotal,
    required this.taxTotal,
    required this.totalCost,
    required this.amountPaid,
    required this.remainingAmount,
    required this.dueDate,
    required this.expectedDeliveryDate,
    required this.notes,
    required this.items,
    required this.payments,
  });

  factory PurchaseOrder.fromJson(Map<String, dynamic> json) => PurchaseOrder(
    id: json['id'] as String,
    supplierId: json['supplier_id'] as String,
    poNumber: json['po_number'] as String,
    status: json['status'] as String,
    paymentStatus: json['payment_status'] as String,
    subtotal: double.parse(json['subtotal'].toString()),
    taxTotal: double.parse(json['tax_total'].toString()),
    totalCost: double.parse(json['total_cost'].toString()),
    amountPaid: double.parse(json['amount_paid'].toString()),
    remainingAmount: double.parse(json['remaining_amount'].toString()),
    dueDate: _parseDate(json['due_date']),
    expectedDeliveryDate: _parseDate(json['expected_delivery_date']),
    notes: json['notes'] as String?,
    items: ((json['items'] as List?) ?? const [])
        .map((e) => PurchaseOrderItem.fromJson(e as Map<String, dynamic>))
        .toList(),
    payments: ((json['payments'] as List?) ?? const [])
        .map((e) => PurchaseOrderPayment.fromJson(e as Map<String, dynamic>))
        .toList(),
  );

  static DateTime? _parseDate(Object? raw) =>
      raw == null ? null : DateTime.parse(raw.toString());

  final String id;
  final String supplierId;
  final String poNumber;
  final String status;
  final String paymentStatus;
  final double subtotal;
  final double taxTotal;
  final double totalCost;
  final double amountPaid;
  final double remainingAmount;
  final DateTime? dueDate;
  final DateTime? expectedDeliveryDate;
  final String? notes;
  final List<PurchaseOrderItem> items;
  final List<PurchaseOrderPayment> payments;

  bool get isDraft => status == 'DRAFT';
  bool get isCancelled => status == 'CANCELLED';
  bool get isReceived => status == 'RECEIVED';
  bool get isOpen => status == 'SENT' || status == 'PARTIALLY_RECEIVED';

  /// True once any stock has physically arrived. The backend refuses to cancel
  /// such a PO (cancelling would leave arrived stock unexplained), so the UI
  /// hides the Cancel action rather than letting the owner hit a confusing 4xx.
  bool get hasReceivedStock =>
      status == 'PARTIALLY_RECEIVED' ||
      status == 'RECEIVED' ||
      items.any((i) => i.quantityReceived > 0);

  bool get canCancel => (isDraft || status == 'SENT') && !hasReceivedStock;
  bool get canReceive => isOpen;
  bool get canRecordPayment => !isCancelled && remainingAmount > 0;
}

/// One row-level complaint from a rejected bulk import, so the UI can render
/// "Row 3: price - must be >= 0" instead of dumping raw JSON at the owner.
class ImportRowError {
  ImportRowError({required this.row, required this.field, required this.issue});

  factory ImportRowError.fromJson(Map<String, dynamic> json) => ImportRowError(
    row: json['row'] as int?,
    field: json['field'] as String?,
    issue: json['issue'] as String? ?? 'Invalid value',
  );

  final int? row;
  final String? field;
  final String issue;

  @override
  String toString() {
    final where = row == null ? 'File' : 'Row $row';
    return field == null ? '$where: $issue' : '$where: $field - $issue';
  }
}

/// A rejected bulk import. The backend validates every row before saving
/// anything, so a failure means nothing at all was imported - the message
/// says so explicitly to reassure the owner nothing is half-done.
class ImportFailure implements Exception {
  ImportFailure({required this.message, required this.rows, this.rowsRead});

  /// Pulls the structured `details.rows` list the bulk-import endpoints return
  /// on a 422. Falls back to a bare message when the error is shaped
  /// differently (permissions, wrong file type, unreachable server).
  factory ImportFailure.fromApiException(ApiException e) {
    final details = e.details;
    final rawRows = details?['rows'];
    final rows = <ImportRowError>[];
    if (rawRows is List) {
      for (final row in rawRows) {
        if (row is Map<String, dynamic>) rows.add(ImportRowError.fromJson(row));
      }
    }
    return ImportFailure(
      message: e.message,
      rows: rows,
      rowsRead: details?['rows_read'] as int?,
    );
  }

  final String message;
  final List<ImportRowError> rows;
  final int? rowsRead;

  @override
  String toString() => message;
}

/// Wraps the purchase-order endpoints (`app/api/v1/purchase_order_routes.py`).
/// Every write requires `purchase_order:manage` (OWNER only) server-side,
/// because purchasing commits real money.
class PurchaseOrderApi {
  PurchaseOrderApi(this._client);

  final ApiClient _client;

  Future<List<PurchaseOrder>> list({
    int limit = 50,
    int offset = 0,
    String? status,
    String? supplierId,
  }) async {
    final data = await _client.get(
      '/purchase-orders',
      query: {
        'limit': limit,
        'offset': offset,
        if (status != null) 'po_status': status,
        if (supplierId != null) 'supplier_id': supplierId,
      },
    );
    final items = (data as Map<String, dynamic>)['items'] as List;
    return items
        .map((e) => PurchaseOrder.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  Future<PurchaseOrder> get(String purchaseOrderId) async {
    final data = await _client.get('/purchase-orders/$purchaseOrderId');
    return PurchaseOrder.fromJson(data as Map<String, dynamic>);
  }

  /// The client never sends a total: it carries product ids, quantities and at
  /// most a per-line cost override. Every money figure is recomputed
  /// server-side.
  Future<PurchaseOrder> create({
    required String supplierId,
    required List<PurchaseOrderLineDraft> items,
    DateTime? dueDate,
    DateTime? expectedDeliveryDate,
    String? notes,
  }) async {
    final data = await _client.post(
      '/purchase-orders',
      body: {
        'supplier_id': supplierId,
        'items': [for (final item in items) item.toJson()],
        if (dueDate != null) 'due_date': _formatDate(dueDate),
        if (expectedDeliveryDate != null)
          'expected_delivery_date': _formatDate(expectedDeliveryDate),
        if (notes != null && notes.isNotEmpty) 'notes': notes,
      },
    );
    return PurchaseOrder.fromJson(data as Map<String, dynamic>);
  }

  Future<PurchaseOrder> send(String purchaseOrderId) async {
    final data = await _client.post('/purchase-orders/$purchaseOrderId/send');
    return PurchaseOrder.fromJson(data as Map<String, dynamic>);
  }

  Future<PurchaseOrder> cancel(String purchaseOrderId) async {
    final data = await _client.post('/purchase-orders/$purchaseOrderId/cancel');
    return PurchaseOrder.fromJson(data as Map<String, dynamic>);
  }

  /// `lines` maps a PO *item* id (not a product id) to the quantity arriving
  /// now. Received quantities, the stock increase and the ledger entries all
  /// happen in one backend transaction.
  Future<PurchaseOrder> receive(
    String purchaseOrderId,
    Map<String, double> lines,
  ) async {
    final data = await _client.post(
      '/purchase-orders/$purchaseOrderId/receive',
      body: {
        'lines': [
          for (final entry in lines.entries)
            {'item_id': entry.key, 'quantity_received_now': entry.value},
        ],
      },
    );
    return PurchaseOrder.fromJson(data as Map<String, dynamic>);
  }

  Future<PurchaseOrder> recordPayment(
    String purchaseOrderId, {
    required double amount,
    String? method,
    String? notes,
  }) async {
    final data = await _client.post(
      '/purchase-orders/$purchaseOrderId/payments',
      body: {
        'amount': amount,
        if (method != null && method.isNotEmpty) 'method': method,
        if (notes != null && notes.isNotEmpty) 'notes': notes,
      },
    );
    return PurchaseOrder.fromJson(data as Map<String, dynamic>);
  }

  /// Creates ONE draft purchase order for ONE supplier from a .csv/.xlsx of
  /// line items. All-or-nothing: if any row is bad, no PO is created and this
  /// throws an [ImportFailure] carrying the per-row complaints.
  ///
  /// Takes bytes rather than a path so the same code path works on web.
  Future<PurchaseOrder> importPurchaseOrder({
    required String supplierId,
    required String filename,
    required List<int> bytes,
  }) async {
    try {
      final data = await _client.postMultipart(
        '/purchase-orders/import',
        field: 'file',
        filename: filename,
        bytes: bytes,
        fields: {'supplier_id': supplierId},
      );
      return PurchaseOrder.fromJson(data as Map<String, dynamic>);
    } on ApiException catch (e) {
      throw ImportFailure.fromApiException(e);
    }
  }

  static String _formatDate(DateTime date) =>
      '${date.year.toString().padLeft(4, '0')}-'
      '${date.month.toString().padLeft(2, '0')}-'
      '${date.day.toString().padLeft(2, '0')}';
}

/// A line the owner is building in the create-PO form. `unitCost` is optional:
/// left null, the backend uses the cost on file for that product/supplier
/// pairing, and refuses the request if there is no such link.
class PurchaseOrderLineDraft {
  PurchaseOrderLineDraft({
    required this.productId,
    required this.productName,
    required this.quantity,
    this.unitCost,
  });

  final String productId;
  final String productName;
  final double quantity;
  final double? unitCost;

  Map<String, dynamic> toJson() => {
    'product_id': productId,
    'quantity': quantity,
    if (unitCost != null) 'unit_cost': unitCost,
  };
}
