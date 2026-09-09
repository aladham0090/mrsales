import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/api/api_exception.dart';
import 'package:mr_sales/api/pos_shift_api.dart';
import 'package:mr_sales/components/custom_appbar.dart';
import 'package:mr_sales/l10n/app_strings.dart';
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
      appBar: CustomAppBar(title: context.tr('shifts.title')),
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
                        : context.tr('shifts.loadFailed'),
                  ),
                ),
              ]);
            }
            final shifts = snap.data!;
            if (shifts.isEmpty) {
              return ListView(children: [
                const SizedBox(height: 60),
                Center(child: Text(context.tr('shifts.none'))),
              ]);
            }
            return ListView(
              padding: const EdgeInsets.all(12),
              children: shifts.map((s) => _shiftCard(context, s)).toList(),
            );
          },
        ),
      ),
    );
  }

  Widget _shiftCard(BuildContext context, PosShift s) {
    return Card(
      child: ListTile(
        leading: Icon(
          s.isRunning ? Icons.play_circle_fill : Icons.check_circle,
          color: s.isRunning ? Colors.green : Colors.grey,
        ),
        title: Text(s.isRunning
            ? '${context.tr('shifts.runningStarted')} ${_fmt(s.startedAt)}'
            : '${_fmt(s.startedAt)} → ${_fmt(s.endedAt!)}'),
        subtitle: Text(
          '${context.tr('shifts.duration')} ${_duration(s)} · '
          '${s.ordersCompleted} ${context.tr('shifts.completed')} · '
          '${s.ordersVoided} ${context.tr('shifts.cancelled')} · '
          '${context.tr('shifts.net')} ${s.netSales.toStringAsFixed(2)} ${s.currency}',
        ),
        onTap: () => _openReport(s),
      ),
    );
  }

  Future<void> _openReport(PosShift s) async {
    showDialog<void>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text('${context.tr('shifts.shift')} ${_fmt(s.startedAt)}'),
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
                  _row(context.tr('shifts.shiftOwner'), r.employeeName ?? '—'),
                  _row(context.tr('shifts.status'), r.shift.status),
                  _row(context.tr('shifts.totalOrders'), '${r.shift.ordersTotal}'),
                  _row(context.tr('shifts.completedLabel'), '${r.shift.ordersCompleted}'),
                  _row(context.tr('shifts.cancelledLabel'), '${r.shift.ordersVoided}'),
                  _row(context.tr('shifts.gross'),
                      '${r.shift.grossSales.toStringAsFixed(2)} ${r.shift.currency}'),
                  _row(context.tr('shifts.netLabel'),
                      '${r.shift.netSales.toStringAsFixed(2)} ${r.shift.currency}'),
                  const Divider(),
                  if (r.orders.isEmpty)
                    Text(context.tr('shifts.noOrdersInShift'),
                        style: const TextStyle(color: Colors.grey))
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
            child: Text(context.tr('shifts.shiftDetails')),
          ),
          TextButton(
            onPressed: () => Navigator.pop(ctx),
            child: Text(context.tr('common.close')),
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
