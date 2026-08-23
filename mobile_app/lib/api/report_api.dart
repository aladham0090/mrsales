import 'package:mr_sales/api/api_client.dart';

class SalesSummary {
  SalesSummary({
    required this.orderCount,
    required this.subtotal,
    required this.discountTotal,
    required this.deliveryFee,
    required this.revenue,
    required this.currency,
  });

  factory SalesSummary.fromJson(Map<String, dynamic> json) => SalesSummary(
    orderCount: json['order_count'] as int,
    subtotal: double.parse(json['subtotal'].toString()),
    discountTotal: double.parse(json['discount_total'].toString()),
    deliveryFee: double.parse(json['delivery_fee'].toString()),
    revenue: double.parse(json['revenue'].toString()),
    currency: json['currency'] as String,
  );

  final int orderCount;
  final double subtotal;
  final double discountTotal;
  final double deliveryFee;
  final double revenue;
  final String currency;
}

class StatusBreakdownEntry {
  StatusBreakdownEntry({required this.status, required this.orderCount});

  factory StatusBreakdownEntry.fromJson(Map<String, dynamic> json) =>
      StatusBreakdownEntry(
        status: json['status'] as String,
        orderCount: json['order_count'] as int,
      );

  final String status;
  final int orderCount;
}

class TopProductEntry {
  TopProductEntry({
    required this.productId,
    required this.productName,
    required this.unitsSold,
    required this.revenue,
  });

  factory TopProductEntry.fromJson(Map<String, dynamic> json) => TopProductEntry(
    productId: json['product_id'] as String,
    productName: json['product_name'] as String,
    unitsSold: json['units_sold'] as int,
    revenue: double.parse(json['revenue'].toString()),
  );

  final String productId;
  final String productName;
  final int unitsSold;
  final double revenue;
}

class SalesDashboard {
  SalesDashboard({
    required this.summary,
    required this.statusBreakdown,
    required this.topProducts,
    required this.distinctCustomers,
  });

  factory SalesDashboard.fromJson(Map<String, dynamic> json) => SalesDashboard(
    summary: SalesSummary.fromJson(json['summary'] as Map<String, dynamic>),
    statusBreakdown: (json['status_breakdown'] as List)
        .map((e) => StatusBreakdownEntry.fromJson(e as Map<String, dynamic>))
        .toList(),
    topProducts: (json['top_products'] as List)
        .map((e) => TopProductEntry.fromJson(e as Map<String, dynamic>))
        .toList(),
    distinctCustomers: json['distinct_customers'] as int,
  );

  final SalesSummary summary;
  final List<StatusBreakdownEntry> statusBreakdown;
  final List<TopProductEntry> topProducts;
  final int distinctCustomers;
}

class RevenuePoint {
  RevenuePoint({required this.date, required this.orderCount, required this.revenue});

  factory RevenuePoint.fromJson(Map<String, dynamic> json) => RevenuePoint(
    date: DateTime.parse(json['date'] as String),
    orderCount: json['order_count'] as int,
    revenue: double.parse(json['revenue'].toString()),
  );

  final DateTime date;
  final int orderCount;
  final double revenue;
}

/// Wraps the store-side reporting endpoints (Section 50). Every figure is a
/// deterministic SQL aggregate scoped to the caller's own store.
class ReportApi {
  ReportApi(this._client);

  final ApiClient _client;

  Future<SalesDashboard> salesDashboard({DateTime? start, DateTime? end}) async {
    final data = await _client.get(
      '/reports/sales',
      query: {
        if (start != null) 'start': start.toIso8601String(),
        if (end != null) 'end': end.toIso8601String(),
      },
    );
    return SalesDashboard.fromJson(data as Map<String, dynamic>);
  }

  Future<List<RevenuePoint>> salesTimeseries({DateTime? start, DateTime? end}) async {
    final data = await _client.get(
      '/reports/sales/timeseries',
      query: {
        if (start != null) 'start': start.toIso8601String(),
        if (end != null) 'end': end.toIso8601String(),
      },
    );
    final points = (data as Map<String, dynamic>)['points'] as List;
    return points.map((e) => RevenuePoint.fromJson(e as Map<String, dynamic>)).toList();
  }

  /// Builds the CSV export URL, including the access token as a query param
  /// so the link works as a plain browser navigation (opened in a new tab) -
  /// the one route in this app that can't rely on an Authorization header.
  Future<Uri> exportOrdersCsvUrl({DateTime? start, DateTime? end}) async {
    final token = await _client.currentAccessToken;
    return _client.buildUrl('/reports/export/orders.csv', {
      if (token != null) 'access_token': token,
      if (start != null) 'start': start.toIso8601String(),
      if (end != null) 'end': end.toIso8601String(),
    });
  }
}
