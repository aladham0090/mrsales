import 'package:mr_sales/api/api_client.dart';

/// One employee POS shift. Mirrors `PosShiftResponse` in
/// `app/schemas/pos_shift.py`.
class PosShift {
  PosShift({
    required this.id,
    required this.status,
    required this.startedAt,
    required this.endedAt,
    required this.ordersTotal,
    required this.ordersCompleted,
    required this.ordersVoided,
    required this.grossSales,
    required this.netSales,
    required this.currency,
  });

  factory PosShift.fromJson(Map<String, dynamic> j) => PosShift(
        id: j['id'] as String,
        status: j['status'] as String,
        startedAt: DateTime.parse(j['started_at'] as String),
        endedAt: j['ended_at'] == null
            ? null
            : DateTime.parse(j['ended_at'] as String),
        ordersTotal: j['orders_total'] as int,
        ordersCompleted: j['orders_completed'] as int,
        ordersVoided: j['orders_voided'] as int,
        grossSales: double.parse(j['gross_sales'].toString()),
        netSales: double.parse(j['net_sales'].toString()),
        currency: j['currency'] as String,
      );

  final String id;
  final String status;
  final DateTime startedAt;
  final DateTime? endedAt;
  final int ordersTotal;
  final int ordersCompleted;
  final int ordersVoided;
  final double grossSales;
  final double netSales;
  final String currency;

  bool get isRunning => status == 'RUNNING';
}

class PosShiftOrderLine {
  PosShiftOrderLine({
    required this.id,
    required this.receiptNumber,
    required this.status,
    required this.paymentMethod,
    required this.total,
    required this.createdAt,
  });

  factory PosShiftOrderLine.fromJson(Map<String, dynamic> j) => PosShiftOrderLine(
        id: j['id'] as String,
        receiptNumber: j['receipt_number'] as int?,
        status: j['status'] as String,
        paymentMethod: j['payment_method'] as String,
        total: double.parse(j['total'].toString()),
        createdAt: DateTime.parse(j['created_at'] as String),
      );

  final String id;
  final int? receiptNumber;
  final String status;
  final String paymentMethod;
  final double total;
  final DateTime createdAt;
}

class PosShiftReport {
  PosShiftReport({
    required this.shift,
    required this.employeeName,
    required this.orders,
  });

  factory PosShiftReport.fromJson(Map<String, dynamic> j) => PosShiftReport(
        shift: PosShift.fromJson(j['shift'] as Map<String, dynamic>),
        employeeName: j['employee_name'] as String?,
        orders: ((j['orders'] as List?) ?? const [])
            .map((e) => PosShiftOrderLine.fromJson(e as Map<String, dynamic>))
            .toList(),
      );

  final PosShift shift;
  final String? employeeName;
  final List<PosShiftOrderLine> orders;
}

/// Wraps `app/api/v1/pos_shift_routes.py`. Opening / closing / reading your
/// own shift needs `pos_shift:manage` (cashier tier) + a paid subscription;
/// listing every shift needs `report:read`.
class PosShiftApi {
  PosShiftApi(this._client);

  final ApiClient _client;

  /// The caller's currently open shift, or null.
  Future<PosShift?> current() async {
    final data = await _client.get('/stores/me/pos-shifts/current');
    if (data == null) return null;
    return PosShift.fromJson(data as Map<String, dynamic>);
  }

  Future<PosShift> open() async {
    final data = await _client.post('/stores/me/pos-shifts');
    return PosShift.fromJson(data as Map<String, dynamic>);
  }

  Future<PosShift> close(String shiftId) async {
    final data = await _client.post('/stores/me/pos-shifts/$shiftId/close');
    return PosShift.fromJson(data as Map<String, dynamic>);
  }

  Future<PosShiftReport> report(String shiftId) async {
    final data = await _client.get('/stores/me/pos-shifts/$shiftId/report');
    return PosShiftReport.fromJson(data as Map<String, dynamic>);
  }

  Future<List<PosShift>> list({
    int limit = 50,
    int offset = 0,
    String? status,
  }) async {
    final data = await _client.get(
      '/stores/me/pos-shifts',
      query: {
        'limit': limit,
        'offset': offset,
        if (status != null) 'shift_status': status,
      },
    );
    final items = (data as Map<String, dynamic>)['items'] as List;
    return items
        .map((e) => PosShift.fromJson(e as Map<String, dynamic>))
        .toList();
  }
}
