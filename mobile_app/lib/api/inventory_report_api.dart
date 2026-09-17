import 'package:mr_sales/api/api_client.dart';

class InventorySummary {
  InventorySummary({
    required this.trackedProducts,
    required this.totalUnits,
    required this.outOfStockCount,
    required this.lowStockCount,
    required this.reorderCount,
    required this.stockValue,
    required this.currency,
  });

  factory InventorySummary.fromJson(Map<String, dynamic> json) =>
      InventorySummary(
        trackedProducts: json['tracked_products'] as int,
        totalUnits: double.parse(json['total_units'].toString()),
        outOfStockCount: json['out_of_stock_count'] as int,
        lowStockCount: json['low_stock_count'] as int,
        reorderCount: json['reorder_count'] as int,
        stockValue: double.parse(json['stock_value'].toString()),
        currency: json['currency'] as String,
      );

  final int trackedProducts;
  final double totalUnits;
  final int outOfStockCount;
  final int lowStockCount;
  final int reorderCount;
  final double stockValue;
  final String currency;
}

class ProductStockEntry {
  ProductStockEntry({
    required this.productId,
    required this.productName,
    required this.sku,
    required this.stockQuantity,
    required this.lowStockThreshold,
    required this.reorderPoint,
    required this.trackInventory,
    required this.isOutOfStock,
    required this.isLowStock,
    required this.needsReorder,
  });

  factory ProductStockEntry.fromJson(Map<String, dynamic> json) =>
      ProductStockEntry(
        productId: json['product_id'] as String,
        productName: json['product_name'] as String,
        sku: json['sku'] as String?,
        stockQuantity: double.parse(json['stock_quantity'].toString()),
        lowStockThreshold: json['low_stock_threshold'] == null
            ? null
            : double.parse(json['low_stock_threshold'].toString()),
        reorderPoint: json['reorder_point'] == null
            ? null
            : double.parse(json['reorder_point'].toString()),
        trackInventory: json['track_inventory'] as bool,
        isOutOfStock: json['is_out_of_stock'] as bool,
        isLowStock: json['is_low_stock'] as bool,
        needsReorder: json['needs_reorder'] as bool,
      );

  final String productId;
  final String productName;
  final String? sku;
  final double stockQuantity;
  final double? lowStockThreshold;
  final double? reorderPoint;
  final bool trackInventory;
  final bool isOutOfStock;
  final bool isLowStock;
  final bool needsReorder;
}

enum StockFilter {
  inStock('IN_STOCK'),
  lowStock('LOW_STOCK'),
  outOfStock('OUT_OF_STOCK');

  const StockFilter(this.value);
  final String value;
}

class ProductStockList {
  ProductStockList({
    required this.items,
    required this.total,
    required this.limit,
    required this.offset,
  });

  factory ProductStockList.fromJson(Map<String, dynamic> json) => ProductStockList(
        items: (json['items'] as List)
            .map((e) => ProductStockEntry.fromJson(e as Map<String, dynamic>))
            .toList(),
        total: json['total'] as int,
        limit: json['limit'] as int,
        offset: json['offset'] as int,
      );

  final List<ProductStockEntry> items;
  final int total;
  final int limit;
  final int offset;
}

class InventoryDashboard {
  InventoryDashboard({required this.summary, required this.attentionProducts});

  factory InventoryDashboard.fromJson(Map<String, dynamic> json) =>
      InventoryDashboard(
        summary:
            InventorySummary.fromJson(json['summary'] as Map<String, dynamic>),
        attentionProducts: (json['attention_products'] as List)
            .map((e) => ProductStockEntry.fromJson(e as Map<String, dynamic>))
            .toList(),
      );

  final InventorySummary summary;
  final List<ProductStockEntry> attentionProducts;
}

class SupplierSpendEntry {
  SupplierSpendEntry({
    required this.supplierId,
    required this.supplierName,
    required this.purchaseOrderCount,
    required this.totalCost,
    required this.amountPaid,
    required this.remainingAmount,
  });

  factory SupplierSpendEntry.fromJson(Map<String, dynamic> json) =>
      SupplierSpendEntry(
        supplierId: json['supplier_id'] as String,
        supplierName: json['supplier_name'] as String,
        purchaseOrderCount: json['purchase_order_count'] as int,
        totalCost: double.parse(json['total_cost'].toString()),
        amountPaid: double.parse(json['amount_paid'].toString()),
        remainingAmount: double.parse(json['remaining_amount'].toString()),
      );

  final String supplierId;
  final String supplierName;
  final int purchaseOrderCount;
  final double totalCost;
  final double amountPaid;
  final double remainingAmount;
}

class OutstandingPurchaseOrder {
  OutstandingPurchaseOrder({
    required this.purchaseOrderId,
    required this.poNumber,
    required this.supplierName,
    required this.totalCost,
    required this.amountPaid,
    required this.remainingAmount,
    required this.dueDate,
    required this.paymentStatus,
    required this.isOverdue,
  });

  factory OutstandingPurchaseOrder.fromJson(Map<String, dynamic> json) =>
      OutstandingPurchaseOrder(
        purchaseOrderId: json['purchase_order_id'] as String,
        poNumber: json['po_number'] as String,
        supplierName: json['supplier_name'] as String,
        totalCost: double.parse(json['total_cost'].toString()),
        amountPaid: double.parse(json['amount_paid'].toString()),
        remainingAmount: double.parse(json['remaining_amount'].toString()),
        dueDate: json['due_date'] == null
            ? null
            : DateTime.parse(json['due_date'] as String),
        paymentStatus: json['payment_status'] as String,
        isOverdue: json['is_overdue'] as bool,
      );

  final String purchaseOrderId;
  final String poNumber;
  final String supplierName;
  final double totalCost;
  final double amountPaid;
  final double remainingAmount;
  final DateTime? dueDate;
  final String paymentStatus;
  final bool isOverdue;
}

class SupplierSpend {
  SupplierSpend({
    required this.purchaseOrderCount,
    required this.totalCost,
    required this.amountPaid,
    required this.remainingAmount,
    required this.currency,
    required this.bySupplier,
    required this.outstanding,
  });

  factory SupplierSpend.fromJson(Map<String, dynamic> json) => SupplierSpend(
    purchaseOrderCount: json['purchase_order_count'] as int,
    totalCost: double.parse(json['total_cost'].toString()),
    amountPaid: double.parse(json['amount_paid'].toString()),
    remainingAmount: double.parse(json['remaining_amount'].toString()),
    currency: json['currency'] as String,
    bySupplier: (json['by_supplier'] as List)
        .map((e) => SupplierSpendEntry.fromJson(e as Map<String, dynamic>))
        .toList(),
    outstanding: (json['outstanding'] as List)
        .map((e) => OutstandingPurchaseOrder.fromJson(e as Map<String, dynamic>))
        .toList(),
  );

  final int purchaseOrderCount;
  final double totalCost;
  final double amountPaid;
  final double remainingAmount;
  final String currency;
  final List<SupplierSpendEntry> bySupplier;
  final List<OutstandingPurchaseOrder> outstanding;
}

/// Wraps the inventory and supplier reporting endpoints. Every figure is a
/// deterministic SQL aggregate scoped to the caller's own store - the same
/// service methods the owner-chat AI tools call, so a number shown here and a
/// number the assistant quotes can never disagree.
class InventoryReportApi {
  InventoryReportApi(this._client);

  final ApiClient _client;

  Future<InventoryDashboard> inventoryDashboard() async {
    final data = await _client.get('/reports/inventory');
    return InventoryDashboard.fromJson(data as Map<String, dynamic>);
  }

  /// The report behind tapping an inventory dashboard tile: every product
  /// matching one stock filter, paged.
  Future<ProductStockList> stockByFilter(
    StockFilter filter, {
    int limit = 50,
    int offset = 0,
  }) async {
    final data = await _client.get(
      '/reports/inventory/stock',
      query: {
        'stock_filter': filter.value,
        'limit': limit,
        'offset': offset,
      },
    );
    return ProductStockList.fromJson(data as Map<String, dynamic>);
  }

  Future<SupplierSpend> supplierSpend({
    String? supplierId,
    DateTime? start,
    DateTime? end,
  }) async {
    final data = await _client.get(
      '/reports/suppliers',
      query: {
        if (supplierId != null) 'supplier_id': supplierId,
        if (start != null) 'start': start.toIso8601String(),
        if (end != null) 'end': end.toIso8601String(),
      },
    );
    return SupplierSpend.fromJson(data as Map<String, dynamic>);
  }

}
