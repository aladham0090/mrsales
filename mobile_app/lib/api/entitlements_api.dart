import 'package:mr_sales/api/api_client.dart';

/// Stable store-feature keys, mirroring `app/core/entitlements.py`'s
/// `StoreFeature`. The store drawer maps each tile to one of these.
class StoreFeature {
  static const products = 'products';
  static const discounts = 'discounts';
  static const locations = 'locations';
  static const subscription = 'subscription';
  static const storeProfile = 'store_profile';
  static const campaigns = 'campaigns';
  static const assistant = 'assistant';
  static const inventory = 'inventory';
  static const suppliers = 'suppliers';
  static const purchaseOrders = 'purchase_orders';
  static const staff = 'staff';
  static const posOrders = 'pos_orders';
  static const connectors = 'connectors';
  static const hr = 'hr';
}

/// The store's subscription tier and the set of drawer features it unlocks.
/// `GET /stores/me/entitlements` is the authority; this only drives which
/// tiles the drawer shows — the endpoints enforce the same list server-side.
class StoreEntitlements {
  StoreEntitlements({required this.tier, required this.features});

  factory StoreEntitlements.fromJson(Map<String, dynamic> json) =>
      StoreEntitlements(
        tier: json['tier'] as String? ?? 'FREE',
        features: ((json['features'] as List?) ?? const [])
            .map((e) => e.toString())
            .toSet(),
      );

  /// Safe default before the first fetch (and if the call fails): the
  /// free-tier feature set, so paid tiles stay hidden until we know better.
  factory StoreEntitlements.freeFallback() => StoreEntitlements(
        tier: 'FREE',
        features: {
          StoreFeature.products,
          StoreFeature.discounts,
          StoreFeature.locations,
          StoreFeature.subscription,
          StoreFeature.storeProfile,
        },
      );

  final String tier;
  final Set<String> features;

  bool get isPaid => tier == 'PAID';

  bool can(String feature) => features.contains(feature);
}

class EntitlementsApi {
  EntitlementsApi(this._client);

  final ApiClient _client;

  Future<StoreEntitlements> fetch() async {
    final data = await _client.get('/stores/me/entitlements');
    return StoreEntitlements.fromJson(data as Map<String, dynamic>);
  }
}
