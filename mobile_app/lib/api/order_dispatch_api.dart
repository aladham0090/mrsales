import 'package:mr_sales/api/api_client.dart';

/// Delivery dispatch statuses. Values match `DispatchStatus` in
/// `app/core/enums.py`.
class DispatchStatusValue {
  static const pending = 'PENDING';
  static const claimed = 'CLAIMED';
  static const pickedUp = 'PICKED_UP';
  static const delivered = 'DELIVERED';
  static const cancelled = 'CANCELLED';
}

class OrderDispatch {
  OrderDispatch({
    required this.id,
    required this.orderId,
    required this.status,
    required this.assignedUserId,
    required this.shippingAddress,
    required this.claimedAt,
    required this.pickedUpAt,
    required this.deliveredAt,
  });

  factory OrderDispatch.fromJson(Map<String, dynamic> j) => OrderDispatch(
        id: j['id'] as String,
        orderId: j['order_id'] as String,
        status: j['status'] as String,
        assignedUserId: j['assigned_user_id'] as String?,
        shippingAddress: j['shipping_address'] as String?,
        claimedAt: j['claimed_at'] == null
            ? null
            : DateTime.parse(j['claimed_at'] as String),
        pickedUpAt: j['picked_up_at'] == null
            ? null
            : DateTime.parse(j['picked_up_at'] as String),
        deliveredAt: j['delivered_at'] == null
            ? null
            : DateTime.parse(j['delivered_at'] as String),
      );

  final String id;
  final String orderId;
  final String status;
  final String? assignedUserId;
  final String? shippingAddress;
  final DateTime? claimedAt;
  final DateTime? pickedUpAt;
  final DateTime? deliveredAt;

  bool get isPending => status == DispatchStatusValue.pending;
  bool get isClaimed => status == DispatchStatusValue.claimed;
  bool get isPickedUp => status == DispatchStatusValue.pickedUp;
}

class DispatchOrderSummary {
  DispatchOrderSummary({
    required this.orderId,
    required this.orderStatus,
    required this.total,
    required this.currency,
    required this.itemCount,
    required this.shippingAddress,
  });

  factory DispatchOrderSummary.fromJson(Map<String, dynamic> j) =>
      DispatchOrderSummary(
        orderId: j['order_id'] as String,
        orderStatus: j['order_status'] as String,
        total: double.parse(j['total'].toString()),
        currency: j['currency'] as String,
        itemCount: j['item_count'] as int,
        shippingAddress: j['shipping_address'] as String?,
      );

  final String orderId;
  final String orderStatus;
  final double total;
  final String currency;
  final int itemCount;
  final String? shippingAddress;
}

class DispatchWithOrder {
  DispatchWithOrder({required this.dispatch, required this.order});

  factory DispatchWithOrder.fromJson(Map<String, dynamic> j) => DispatchWithOrder(
        dispatch:
            OrderDispatch.fromJson(j['dispatch'] as Map<String, dynamic>),
        order: DispatchOrderSummary.fromJson(
          j['order'] as Map<String, dynamic>,
        ),
      );

  final OrderDispatch dispatch;
  final DispatchOrderSummary order;
}

/// Wraps `app/api/v1/order_dispatch_routes.py`. Every call requires
/// `delivery_dispatch:handle` server-side (the STORE_DELIVERY_AGENT role or
/// a manager/owner).
class OrderDispatchApi {
  OrderDispatchApi(this._client);

  final ApiClient _client;

  Future<List<DispatchWithOrder>> queue() async {
    final data = await _client.get('/stores/me/dispatches/queue');
    return (data as List)
        .map((e) => DispatchWithOrder.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  Future<List<DispatchWithOrder>> mine({bool includeDone = false}) async {
    final data = await _client.get(
      '/stores/me/dispatches/mine',
      query: {'include_done': includeDone},
    );
    return (data as List)
        .map((e) => DispatchWithOrder.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  Future<DispatchWithOrder> claim(String dispatchId) async {
    final data =
        await _client.post('/stores/me/dispatches/$dispatchId/claim');
    return DispatchWithOrder.fromJson(data as Map<String, dynamic>);
  }

  Future<DispatchWithOrder> advance(String dispatchId, String toStatus) async {
    final data = await _client.post(
      '/stores/me/dispatches/$dispatchId/advance',
      body: {'to_status': toStatus},
    );
    return DispatchWithOrder.fromJson(data as Map<String, dynamic>);
  }
}
