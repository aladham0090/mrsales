import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/api/api_exception.dart';
import 'package:mr_sales/api/pos_shift_api.dart';
import 'package:mr_sales/components/custom_appbar.dart';
import 'package:mr_sales/state/auth_state.dart';
import 'package:mr_sales/store/store_shift_detail_screen.dart';

/// Lists the store's employee POS shifts (open + closed) and drills into one
/// shift's report. Needs `report:read` server-side (owner / manager) to list;
/// an employee can still open their own report from the Create Order screen.
class StoreShiftsScreen extends StatefulWidget {
  const StoreShiftsScreen({super.key});

  @override
  State<StoreShiftsScreen> createState() => _StoreShiftsScreenState();
}

class _StoreShiftsScreenState extends State<StoreShiftsScreen> {
  late final PosShiftApi _api;
  Future<List<PosShift>>? _future;

  @override
  void initState() {
    super.initState();
    _api = PosShiftApi(context.read<AuthState>().client);
    _reload();
  }

  void _reload() {
    setState(() {
      _future = _api.list(limit: 100);
    });
  }

  static String _two(int n) => n.toString().padLeft(2, '0');
  static String _fmt(DateTime d) {
    final l = d.toLocal();
    return '${l.year}-${_two(l.month)}-${_two(l.day)} '
        '${_two(l.hour)}:${_two(l.minute)}';
  }

  String _duration(PosShift s) {
    final end = (s.endedAt ?? DateTime.now()).toLocal();
    final d = end.difference(s.startedAt.toLocal());
    return '${_two(d.inHours)}:${_two(d.inMinutes % 60)}';
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: const CustomAppBar(title: 'Shifts'),
      body: RefreshIndicator(
        onRefresh: () async => _reload(),
        child: FutureBuilder<List<PosShift>>(
          future: _future,
          builder: (context, snap) {
            if (snap.connectionState == ConnectionState.waiting) {
              return const Center(child: CircularProgressIndicator());
            }
            if (snap.hasError) {
              return ListView(children: [
                const SizedBox(height: 80),
                Center(
                  child: Text(
                    snap.error is ApiException
                        ? (snap.error as ApiException).message
                        : "Couldn't load shifts.",
                  ),
                ),
              ]);
            }
            final shifts = snap.data!;
            if (shifts.isEmpty) {
              return ListView(children: const [
                SizedBox(height: 60),
                Center(child: Text('No shifts yet.')),
              ]);
            }
            return ListView(
              padding: const EdgeInsets.all(12),
              children: shifts.map(_shiftCard).toList(),
            );
          },
        ),
      ),
    );
  }

  Widget _shiftCard(PosShift s) {
    return Card(
      child: ListTile(
        leading: Icon(
          s.isRunning ? Icons.play_circle_fill : Icons.check_circle,
          color: s.isRunning ? Colors.green : Colors.grey,
        ),
        title: Text(s.isRunning ? 'Running — started ${_fmt(s.startedAt)}'
            : '${_fmt(s.startedAt)} → ${_fmt(s.endedAt!)}'),
        subtitle: Text(
          'Duration ${_duration(s)} · '
          '${s.ordersCompleted} completed · ${s.ordersVoided} cancelled · '
          'net ${s.netSales.toStringAsFixed(2)} ${s.currency}',
        ),
        onTap: () => _openReport(s),
      ),
    );
  }

  Future<void> _openReport(PosShift s) async {
    showDialog<void>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text('Shift ${_fmt(s.startedAt)}'),
        content: FutureBuilder<PosShiftReport>(
          future: _api.report(s.id),
          builder: (context, snap) {
            if (!snap.hasData) {
              return const SizedBox(
                height: 80,
                child: Center(child: CircularProgressIndicator()),
              );
            }
            final r = snap.data!;
            return SingleChildScrollView(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  _row('Shift owner', r.employeeName ?? '—'),
                  _row('Status', r.shift.status),
                  _row('Total orders', '${r.shift.ordersTotal}'),
                  _row('Completed', '${r.shift.ordersCompleted}'),
                  _row('Cancelled', '${r.shift.ordersVoided}'),
                  _row('Gross', '${r.shift.grossSales.toStringAsFixed(2)} ${r.shift.currency}'),
                  _row('Net', '${r.shift.netSales.toStringAsFixed(2)} ${r.shift.currency}'),
                  const Divider(),
                  if (r.orders.isEmpty)
                    const Text('No orders in this shift.',
                        style: TextStyle(color: Colors.grey))
                  else
                    ...r.orders.map((o) => Padding(
                          padding: const EdgeInsets.symmetric(vertical: 3),
                          child: Text(
                            '#${o.receiptNumber ?? '—'} · ${o.status} · '
                            '${o.paymentMethod} · ${o.total.toStringAsFixed(2)}',
                            style: const TextStyle(fontSize: 12.5),
                          ),
                        )),
                ],
              ),
            );
          },
        ),
        actions: [
          TextButton(
            onPressed: () {
              Navigator.pop(ctx);
              Navigator.push(
                context,
                MaterialPageRoute(builder: (_) => StoreShiftDetailScreen(shiftId: s.id)),
              );
            },
            child: const Text('Shift details'),
          ),
          TextButton(
            onPressed: () => Navigator.pop(ctx),
            child: const Text('Close'),
          ),
        ],
      ),
    );
  }

  Widget _row(String label, String value) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 3),
        child: Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            Text(label, style: const TextStyle(fontWeight: FontWeight.w600)),
            const SizedBox(width: 16),
            Flexible(child: Text(value, textAlign: TextAlign.right)),
          ],
        ),
      );
}
