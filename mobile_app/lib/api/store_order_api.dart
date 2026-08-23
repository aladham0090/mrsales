import 'package:mr_sales/api/api_client.dart';
import 'package:mr_sales/api/order_api.dart';

/// Wraps the store-side order endpoints (Sections 16, 47). Every call is
/// scoped to the authenticated store user's own store_id server-side.
class StoreOrderApi {
  StoreOrderApi(this._client);

  final ApiClient _client;

  Future<List<Order>> list({
    int limit = 50,
    int offset = 0,
    String? status,
  }) async {
    final data = await _client.get(
      '/stores/me/orders',
      query: {
        'limit': limit,
        'offset': offset,
        if (status != null) 'order_status': status,
      },
    );
    final items = (data as Map<String, dynamic>)['items'] as List;
    return items.map((e) => Order.fromJson(e as Map<String, dynamic>)).toList();
  }

  Future<Order> get(String orderId) async {
    final data = await _client.get('/stores/me/orders/$orderId');
    return Order.fromJson(data as Map<String, dynamic>);
  }

  Future<Order> updateStatus(String orderId, String status) async {
    final data = await _client.patch(
      '/stores/me/orders/$orderId/status',
      body: {'status': status},
    );
    return Order.fromJson(data as Map<String, dynamic>);
  }
}
