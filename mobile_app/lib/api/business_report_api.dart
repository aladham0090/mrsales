import 'package:mr_sales/api/api_client.dart';

double _num(dynamic v) => v == null ? 0 : double.parse(v.toString());
double? _numOrNull(dynamic v) => v == null ? null : double.parse(v.toString());
DateTime? _dateOrNull(dynamic v) => v == null ? null : DateTime.parse(v as String);

/// #1 Executive Overview.
class ExecutiveOverview {
  ExecutiveOverview({
    required this.currency,
    required this.onlineOrderCount,
    required this.onlineRevenue,
    required this.posOrderCount,
    required this.posRevenue,
    required this.totalRevenue,
    required this.unitsSold,
    required this.stockValue,
    required this.stockValueBasis,
    required this.outstandingPayables,
  });

  factory ExecutiveOverview.fromJson(Map<String, dynamic> json) => ExecutiveOverview(
        currency: json['currency'] as String,
        onlineOrderCount: json['online_order_count'] as int,
        onlineRevenue: _num(json['online_revenue']),
        posOrderCount: json['pos_order_count'] as int,
        posRevenue: _num(json['pos_revenue']),
        totalRevenue: _num(json['total_revenue']),
        unitsSold: json['units_sold'] as int,
        stockValue: _num(json['stock_value']),
        stockValueBasis: json['stock_value_basis'] as String,
        outstandingPayables: _num(json['outstanding_payables']),
      );

  final String currency;
  final int onlineOrderCount;
  final double onlineRevenue;
  final int posOrderCount;
  final double posRevenue;
  final double totalRevenue;
  final int unitsSold;
  final double stockValue;
  final String stockValueBasis;
  final double outstandingPayables;
}

/// #6 Products performance.
class ProductPerformanceEntry {
  ProductPerformanceEntry({
    required this.productId,
    required this.productName,
    required this.sku,
    required this.unitsSold,
    required this.revenue,
    required this.cogs,
    required this.grossProfit,
  });

  factory ProductPerformanceEntry.fromJson(Map<String, dynamic> json) => ProductPerformanceEntry(
        productId: json['product_id'] as String,
        productName: json['product_name'] as String,
        sku: json['sku'] as String?,
        unitsSold: json['units_sold'] as int,
        revenue: _num(json['revenue']),
        cogs: _num(json['cogs']),
        grossProfit: _num(json['gross_profit']),
      );

  final String productId;
  final String productName;
  final String? sku;
  final int unitsSold;
  final double revenue;
  final double cogs;
  final double grossProfit;
}

class ProductPerformanceReport {
  ProductPerformanceReport({
    required this.currency,
    required this.items,
    required this.total,
    required this.limit,
    required this.offset,
    required this.truncated,
  });

  factory ProductPerformanceReport.fromJson(Map<String, dynamic> json) => ProductPerformanceReport(
        currency: json['currency'] as String,
        items: (json['items'] as List)
            .map((e) => ProductPerformanceEntry.fromJson(e as Map<String, dynamic>))
            .toList(),
        total: json['total'] as int,
        limit: json['limit'] as int,
        offset: json['offset'] as int,
        truncated: json['truncated'] as bool,
      );

  final String currency;
  final List<ProductPerformanceEntry> items;
  final int total;
  final int limit;
  final int offset;
  final bool truncated;
}

class SlowMoverEntry {
  SlowMoverEntry({
    required this.productId,
    required this.productName,
    required this.stockQuantity,
    required this.lastSaleAt,
  });

  factory SlowMoverEntry.fromJson(Map<String, dynamic> json) => SlowMoverEntry(
        productId: json['product_id'] as String,
        productName: json['product_name'] as String,
        stockQuantity: _num(json['stock_quantity']),
        lastSaleAt: _dateOrNull(json['last_sale_at']),
      );

  final String productId;
  final String productName;
  final double stockQuantity;
  final DateTime? lastSaleAt;
}

class SlowMoversReport {
  SlowMoversReport({
    required this.items,
    required this.total,
    required this.limit,
    required this.offset,
    required this.truncated,
  });

  factory SlowMoversReport.fromJson(Map<String, dynamic> json) => SlowMoversReport(
        items: (json['items'] as List)
            .map((e) => SlowMoverEntry.fromJson(e as Map<String, dynamic>))
            .toList(),
        total: json['total'] as int,
        limit: json['limit'] as int,
        offset: json['offset'] as int,
        truncated: json['truncated'] as bool,
      );

  final List<SlowMoverEntry> items;
  final int total;
  final int limit;
  final int offset;
  final bool truncated;
}

/// #5 Inventory forecast / replenishment.
class ReplenishmentSuggestion {
  ReplenishmentSuggestion({
    required this.productId,
    required this.productName,
    required this.currentStock,
    required this.incoming,
    required this.projectedStock,
    required this.suggestedReorderQty,
  });

  factory ReplenishmentSuggestion.fromJson(Map<String, dynamic> json) => ReplenishmentSuggestion(
        productId: json['product_id'] as String,
        productName: json['product_name'] as String,
        currentStock: _num(json['current_stock']),
        incoming: _num(json['incoming']),
        projectedStock: _num(json['projected_stock']),
        suggestedReorderQty: _num(json['suggested_reorder_qty']),
      );

  final String productId;
  final String productName;
  final double currentStock;
  final double incoming;
  final double projectedStock;
  final double suggestedReorderQty;
}

class ForecastReport {
  ForecastReport({required this.atRisk});

  factory ForecastReport.fromJson(Map<String, dynamic> json) => ForecastReport(
        atRisk: (json['at_risk'] as List)
            .map((e) => ReplenishmentSuggestion.fromJson(e as Map<String, dynamic>))
            .toList(),
      );

  final List<ReplenishmentSuggestion> atRisk;
}

/// #7 Customers.
class CustomerSummaryEntry {
  CustomerSummaryEntry({
    required this.customerId,
    required this.customerName,
    required this.orderCount,
    required this.revenue,
  });

  factory CustomerSummaryEntry.fromJson(Map<String, dynamic> json) => CustomerSummaryEntry(
        customerId: json['customer_id'] as String,
        customerName: json['customer_name'] as String,
        orderCount: json['order_count'] as int,
        revenue: _num(json['revenue']),
      );

  final String customerId;
  final String customerName;
  final int orderCount;
  final double revenue;
}

class CustomersReport {
  CustomersReport({
    required this.currency,
    required this.customerCount,
    required this.returningCustomerCount,
    required this.newCustomerCount,
    required this.repeatPurchaseRate,
    required this.orderCount,
    required this.revenue,
    required this.averageOrderValue,
    required this.topCustomers,
  });

  factory CustomersReport.fromJson(Map<String, dynamic> json) => CustomersReport(
        currency: json['currency'] as String,
        customerCount: json['customer_count'] as int,
        returningCustomerCount: json['returning_customer_count'] as int,
        newCustomerCount: json['new_customer_count'] as int,
        repeatPurchaseRate: _num(json['repeat_purchase_rate']),
        orderCount: json['order_count'] as int,
        revenue: _num(json['revenue']),
        averageOrderValue: _num(json['average_order_value']),
        topCustomers: (json['top_customers'] as List)
            .map((e) => CustomerSummaryEntry.fromJson(e as Map<String, dynamic>))
            .toList(),
      );

  final String currency;
  final int customerCount;
  final int returningCustomerCount;
  final int newCustomerCount;
  final double repeatPurchaseRate;
  final int orderCount;
  final double revenue;
  final double averageOrderValue;
  final List<CustomerSummaryEntry> topCustomers;
}

/// #8 Expenses.
class ExpenseEntry {
  ExpenseEntry({
    required this.id,
    required this.category,
    required this.description,
    required this.amount,
    required this.currency,
    required this.expenseDate,
    required this.isRecurring,
    required this.status,
  });

  factory ExpenseEntry.fromJson(Map<String, dynamic> json) => ExpenseEntry(
        id: json['id'] as String,
        category: json['category'] as String,
        description: json['description'] as String?,
        amount: _num(json['amount']),
        currency: json['currency'] as String,
        expenseDate: DateTime.parse(json['expense_date'] as String),
        isRecurring: json['is_recurring'] as bool,
        status: json['status'] as String,
      );

  final String id;
  final String category;
  final String? description;
  final double amount;
  final String currency;
  final DateTime expenseDate;
  final bool isRecurring;
  final String status;
}

class ExpenseCategoryTotal {
  ExpenseCategoryTotal({required this.category, required this.totalAmount, required this.expenseCount});

  factory ExpenseCategoryTotal.fromJson(Map<String, dynamic> json) => ExpenseCategoryTotal(
        category: json['category'] as String,
        totalAmount: _num(json['total_amount']),
        expenseCount: json['expense_count'] as int,
      );

  final String category;
  final double totalAmount;
  final int expenseCount;
}

class ExpensesReport {
  ExpensesReport({
    required this.currency,
    required this.totalAmount,
    required this.expenseCount,
    required this.byCategory,
    required this.items,
    required this.total,
    required this.limit,
    required this.offset,
    required this.truncated,
  });

  factory ExpensesReport.fromJson(Map<String, dynamic> json) => ExpensesReport(
        currency: json['currency'] as String,
        totalAmount: _num(json['total_amount']),
        expenseCount: json['expense_count'] as int,
        byCategory: (json['by_category'] as List)
            .map((e) => ExpenseCategoryTotal.fromJson(e as Map<String, dynamic>))
            .toList(),
        items: (json['items'] as List).map((e) => ExpenseEntry.fromJson(e as Map<String, dynamic>)).toList(),
        total: json['total'] as int,
        limit: json['limit'] as int,
        offset: json['offset'] as int,
        truncated: json['truncated'] as bool,
      );

  final String currency;
  final double totalAmount;
  final int expenseCount;
  final List<ExpenseCategoryTotal> byCategory;
  final List<ExpenseEntry> items;
  final int total;
  final int limit;
  final int offset;
  final bool truncated;
}

/// #9 Profit & Loss.
class ProfitAndLoss {
  ProfitAndLoss({
    required this.currency,
    required this.revenue,
    required this.cogs,
    required this.grossProfit,
    required this.grossMargin,
    required this.expensesTotal,
    required this.netProfit,
    required this.linesMissingCost,
    required this.totalLines,
  });

  factory ProfitAndLoss.fromJson(Map<String, dynamic> json) => ProfitAndLoss(
        currency: json['currency'] as String,
        revenue: _num(json['revenue']),
        cogs: _num(json['cogs']),
        grossProfit: _num(json['gross_profit']),
        grossMargin: _numOrNull(json['gross_margin']),
        expensesTotal: _num(json['expenses_total']),
        netProfit: _num(json['net_profit']),
        linesMissingCost: json['lines_missing_cost'] as int,
        totalLines: json['total_lines'] as int,
      );

  final String currency;
  final double revenue;
  final double cogs;
  final double grossProfit;
  final double? grossMargin;
  final double expensesTotal;
  final double netProfit;
  final int linesMissingCost;
  final int totalLines;
}

/// #10 Payments.
class PosCollectionEntry {
  PosCollectionEntry({required this.paymentMethod, required this.orderCount, required this.amount});

  factory PosCollectionEntry.fromJson(Map<String, dynamic> json) => PosCollectionEntry(
        paymentMethod: json['payment_method'] as String,
        orderCount: json['order_count'] as int,
        amount: _num(json['amount']),
      );

  final String paymentMethod;
  final int orderCount;
  final double amount;
}

class PaymentsReport {
  PaymentsReport({
    required this.currency,
    required this.payablesAmountPaid,
    required this.payablesPaymentCount,
    required this.outstandingPayables,
    required this.posCollectionsByMethod,
  });

  factory PaymentsReport.fromJson(Map<String, dynamic> json) => PaymentsReport(
        currency: json['currency'] as String,
        payablesAmountPaid: _num(json['payables_amount_paid']),
        payablesPaymentCount: json['payables_payment_count'] as int,
        outstandingPayables: _num(json['outstanding_payables']),
        posCollectionsByMethod: (json['pos_collections_by_method'] as List)
            .map((e) => PosCollectionEntry.fromJson(e as Map<String, dynamic>))
            .toList(),
      );

  final String currency;
  final double payablesAmountPaid;
  final int payablesPaymentCount;
  final double outstandingPayables;
  final List<PosCollectionEntry> posCollectionsByMethod;
}

/// #11 Staff.
class StaffSalesEntry {
  StaffSalesEntry({required this.userId, required this.email, required this.orderCount, required this.salesTotal});

  factory StaffSalesEntry.fromJson(Map<String, dynamic> json) => StaffSalesEntry(
        userId: json['user_id'] as String,
        email: json['email'] as String,
        orderCount: json['order_count'] as int,
        salesTotal: _num(json['sales_total']),
      );

  final String userId;
  final String email;
  final int orderCount;
  final double salesTotal;
}

class StaffReport {
  StaffReport({required this.currency, required this.entries});

  factory StaffReport.fromJson(Map<String, dynamic> json) => StaffReport(
        currency: json['currency'] as String,
        entries:
            (json['entries'] as List).map((e) => StaffSalesEntry.fromJson(e as Map<String, dynamic>)).toList(),
      );

  final String currency;
  final List<StaffSalesEntry> entries;
}

/// #12 Campaign performance.
class CampaignPerformanceEntry {
  CampaignPerformanceEntry({
    required this.id,
    required this.reportedOn,
    required this.amountSpent,
    required this.leads,
    required this.conversions,
    required this.attributedRevenue,
    required this.roas,
  });

  factory CampaignPerformanceEntry.fromJson(Map<String, dynamic> json) => CampaignPerformanceEntry(
        id: json['id'] as String,
        reportedOn: DateTime.parse(json['reported_on'] as String),
        amountSpent: _num(json['amount_spent']),
        leads: json['leads'] as int,
        conversions: json['conversions'] as int,
        attributedRevenue: _num(json['attributed_revenue']),
        roas: _numOrNull(json['roas']),
      );

  final String id;
  final DateTime reportedOn;
  final double amountSpent;
  final int leads;
  final int conversions;
  final double attributedRevenue;
  final double? roas;
}

class CampaignPerformanceList {
  CampaignPerformanceList({
    required this.currency,
    required this.totalSpent,
    required this.totalAttributedRevenue,
    required this.overallRoas,
    required this.entries,
  });

  factory CampaignPerformanceList.fromJson(Map<String, dynamic> json) => CampaignPerformanceList(
        currency: json['currency'] as String,
        totalSpent: _num(json['total_spent']),
        totalAttributedRevenue: _num(json['total_attributed_revenue']),
        overallRoas: _numOrNull(json['overall_roas']),
        entries: (json['entries'] as List)
            .map((e) => CampaignPerformanceEntry.fromJson(e as Map<String, dynamic>))
            .toList(),
      );

  final String currency;
  final double totalSpent;
  final double totalAttributedRevenue;
  final double? overallRoas;
  final List<CampaignPerformanceEntry> entries;
}

/// #13 AI Business Insights.
class BusinessInsight {
  BusinessInsight({required this.kind, required this.title, required this.detail, required this.dateRangeNote});

  factory BusinessInsight.fromJson(Map<String, dynamic> json) => BusinessInsight(
        kind: json['kind'] as String,
        title: json['title'] as String,
        detail: json['detail'] as String,
        dateRangeNote: json['date_range_note'] as String,
      );

  final String kind;
  final String title;
  final String detail;
  final String dateRangeNote;
}

class BusinessInsightsReport {
  BusinessInsightsReport({required this.insights});

  factory BusinessInsightsReport.fromJson(Map<String, dynamic> json) => BusinessInsightsReport(
        insights:
            (json['insights'] as List).map((e) => BusinessInsight.fromJson(e as Map<String, dynamic>)).toList(),
      );

  final List<BusinessInsight> insights;
}

/// Wraps every `/reports/...`, `/expenses`, and `/campaigns/{id}/performance`
/// route from the SQL reporting round. Every figure is a deterministic SQL
/// aggregate scoped to the caller's own store - the same service methods the
/// owner-chat AI tools call, so a number shown here can never disagree with
/// what the assistant quotes.
class BusinessReportApi {
  BusinessReportApi(this._client);

  final ApiClient _client;

  Map<String, dynamic> _range(DateTime? start, DateTime? end) => {
        if (start != null) 'start': start.toIso8601String(),
        if (end != null) 'end': end.toIso8601String(),
      };

  Future<ExecutiveOverview> overview({DateTime? start, DateTime? end}) async {
    final data = await _client.get('/reports/overview', query: _range(start, end));
    return ExecutiveOverview.fromJson(data as Map<String, dynamic>);
  }

  Future<ProductPerformanceReport> productsPerformance({
    DateTime? start,
    DateTime? end,
    int limit = 25,
  }) async {
    final data = await _client.get(
      '/reports/products/performance',
      query: {..._range(start, end), 'limit': limit},
    );
    return ProductPerformanceReport.fromJson(data as Map<String, dynamic>);
  }

  Future<SlowMoversReport> slowMovers({int idleDays = 30, int limit = 25}) async {
    final data = await _client.get(
      '/reports/products/slow-movers',
      query: {'idle_days': idleDays, 'limit': limit},
    );
    return SlowMoversReport.fromJson(data as Map<String, dynamic>);
  }

  Future<ForecastReport> forecast() async {
    final data = await _client.get('/reports/inventory/forecast');
    return ForecastReport.fromJson(data as Map<String, dynamic>);
  }

  Future<CustomersReport> customers({DateTime? start, DateTime? end, int limit = 25}) async {
    final data = await _client.get(
      '/reports/customers',
      query: {..._range(start, end), 'limit': limit},
    );
    return CustomersReport.fromJson(data as Map<String, dynamic>);
  }

  Future<ExpensesReport> expenses({
    DateTime? start,
    DateTime? end,
    String? category,
    int limit = 25,
  }) async {
    final data = await _client.get(
      '/expenses',
      query: {..._range(start, end), if (category != null) 'category': category, 'limit': limit},
    );
    return ExpensesReport.fromJson(data as Map<String, dynamic>);
  }

  Future<ExpenseEntry> createExpense({
    required String category,
    String? description,
    required double amount,
    required DateTime expenseDate,
    bool isRecurring = false,
  }) async {
    final data = await _client.post('/expenses', body: {
      'category': category,
      if (description != null && description.isNotEmpty) 'description': description,
      'amount': amount,
      'expense_date': expenseDate.toIso8601String().substring(0, 10),
      'is_recurring': isRecurring,
    });
    return ExpenseEntry.fromJson(data as Map<String, dynamic>);
  }

  Future<void> deleteExpense(String id) => _client.delete('/expenses/$id');

  Future<ProfitAndLoss> profitAndLoss({DateTime? start, DateTime? end}) async {
    final data = await _client.get('/reports/profit-and-loss', query: _range(start, end));
    return ProfitAndLoss.fromJson(data as Map<String, dynamic>);
  }

  Future<PaymentsReport> payments({DateTime? start, DateTime? end}) async {
    final data = await _client.get('/reports/payments', query: _range(start, end));
    return PaymentsReport.fromJson(data as Map<String, dynamic>);
  }

  Future<StaffReport> staff({DateTime? start, DateTime? end}) async {
    final data = await _client.get('/reports/staff', query: _range(start, end));
    return StaffReport.fromJson(data as Map<String, dynamic>);
  }

  Future<CampaignPerformanceList> campaignPerformance(String campaignId) async {
    final data = await _client.get('/campaigns/$campaignId/performance');
    return CampaignPerformanceList.fromJson(data as Map<String, dynamic>);
  }

  Future<CampaignPerformanceEntry> recordCampaignPerformance(
    String campaignId, {
    required DateTime reportedOn,
    required double amountSpent,
    int leads = 0,
    int conversions = 0,
    double attributedRevenue = 0,
  }) async {
    final data = await _client.post('/campaigns/$campaignId/performance', body: {
      'reported_on': reportedOn.toIso8601String().substring(0, 10),
      'amount_spent': amountSpent,
      'leads': leads,
      'conversions': conversions,
      'attributed_revenue': attributedRevenue,
    });
    return CampaignPerformanceEntry.fromJson(data as Map<String, dynamic>);
  }

  Future<BusinessInsightsReport> insights() async {
    final data = await _client.get('/reports/insights');
    return BusinessInsightsReport.fromJson(data as Map<String, dynamic>);
  }
}
