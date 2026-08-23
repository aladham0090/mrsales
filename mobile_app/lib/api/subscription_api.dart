import 'package:mr_sales/api/api_client.dart';

class SubscriptionPlan {
  SubscriptionPlan({
    required this.id,
    required this.code,
    required this.name,
    required this.description,
    required this.price,
    required this.currency,
    required this.billingPeriodDays,
  });

  factory SubscriptionPlan.fromJson(Map<String, dynamic> json) => SubscriptionPlan(
    id: json['id'] as String,
    code: json['code'] as String,
    name: json['name'] as String,
    description: json['description'] as String?,
    price: double.parse(json['price'].toString()),
    currency: json['currency'] as String,
    billingPeriodDays: json['billing_period_days'] as int,
  );

  final String id;
  final String code;
  final String name;
  final String? description;
  final double price;
  final String currency;
  final int billingPeriodDays;

  /// Enterprise has no fixed price in the catalogue - the mobile screen shows
  /// a Contact Sales action for it instead of a Subscribe button.
  bool get isContactSales => code == 'enterprise';
}

class StoreSubscription {
  StoreSubscription({
    required this.id,
    required this.storeId,
    required this.planId,
    required this.planCode,
    required this.planName,
    required this.planPrice,
    required this.planCurrency,
    required this.status,
    required this.startAt,
    required this.endAt,
    required this.renewalAt,
  });

  factory StoreSubscription.fromJson(Map<String, dynamic> json) => StoreSubscription(
    id: json['id'] as String,
    storeId: json['store_id'] as String,
    planId: json['plan_id'] as String,
    planCode: json['plan_code'] as String,
    planName: json['plan_name'] as String,
    planPrice: double.parse(json['plan_price'].toString()),
    planCurrency: json['plan_currency'] as String,
    status: json['status'] as String,
    startAt: DateTime.parse(json['start_at'] as String),
    endAt: json['end_at'] == null ? null : DateTime.parse(json['end_at'] as String),
    renewalAt: json['renewal_at'] == null ? null : DateTime.parse(json['renewal_at'] as String),
  );

  final String id;
  final String storeId;
  final String planId;
  final String planCode;
  final String planName;
  final double planPrice;
  final String planCurrency;
  final String status;
  final DateTime startAt;
  final DateTime? endAt;
  final DateTime? renewalAt;

  bool get isLive => status == 'ACTIVE' || status == 'TRIALING';
}

/// Wraps the subscription endpoints (Section 17). Plan pricing always comes
/// from the plan catalogue server-side; the client only ever sends a code.
class SubscriptionApi {
  SubscriptionApi(this._client);

  final ApiClient _client;

  Future<List<SubscriptionPlan>> listPlans() async {
    final data = await _client.get('/subscriptions/plans', authorized: false);
    final items = data as List;
    return items.map((e) => SubscriptionPlan.fromJson(e as Map<String, dynamic>)).toList();
  }

  Future<StoreSubscription?> getCurrent() async {
    final data = await _client.get('/subscriptions/current');
    if (data == null) return null;
    return StoreSubscription.fromJson(data as Map<String, dynamic>);
  }

  Future<List<StoreSubscription>> listHistory({int limit = 50, int offset = 0}) async {
    final data = await _client.get(
      '/subscriptions',
      query: {'limit': limit, 'offset': offset},
    );
    final items = data as List;
    return items.map((e) => StoreSubscription.fromJson(e as Map<String, dynamic>)).toList();
  }

  Future<StoreSubscription> subscribe(String planCode) async {
    final data = await _client.post(
      '/subscriptions',
      body: {'plan_code': planCode},
    );
    return StoreSubscription.fromJson(data as Map<String, dynamic>);
  }

  Future<StoreSubscription> cancel(String subscriptionId) async {
    final data = await _client.post('/subscriptions/$subscriptionId/cancel');
    return StoreSubscription.fromJson(data as Map<String, dynamic>);
  }
}
