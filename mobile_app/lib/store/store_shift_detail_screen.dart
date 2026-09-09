import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/api/pos_order_api.dart';
import 'package:mr_sales/api/pos_shift_api.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/components/custom_appbar.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/l10n/app_strings.dart';
import 'package:mr_sales/state/auth_state.dart';

/// Full list of every order rung up during one POS shift, each row tappable
/// to a receipt-level breakdown (line items, quantities, discounts). Reached
/// from the "Shift details" button on the shift summary dialog in
/// StoreShiftsScreen.
class StoreShiftDetailScreen extends StatefulWidget {
  const StoreShiftDetailScreen({super.key, required this.shiftId});

  final String shiftId;

  @override
  State<StoreShiftDetailScreen> createState() => _StoreShiftDetailScreenState();
}

class _StoreShiftDetailScreenState extends State<StoreShiftDetailScreen> {
  late final PosShiftApi _shiftApi;
  late final PosOrderApi _orderApi;
  Future<PosShiftReport>? _future;

  @override
  void initState() {
    super.initState();
    final client = context.read<AuthState>().client;
    _shiftApi = PosShiftApi(client);
    _orderApi = PosOrderApi(client);
    _reload();
  }

  void _reload() {
    setState(() => _future = _shiftApi.report(widget.shiftId));
  }

  static String _two(int n) => n.toString().padLeft(2, '0');
  static String _fmt(DateTime d) {
    final l = d.toLocal();
    return '${l.year}-${_two(l.month)}-${_two(l.day)} ${_two(l.hour)}:${_two(l.minute)}';
  }

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final inkFaint = isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

    return Scaffold(
      appBar: CustomAppBar(title: context.tr('shifts.shiftDetails')),
      body: RefreshIndicator(
        onRefresh: () async => _reload(),
        child: FutureBuilder<PosShiftReport>(
          future: _future,
          builder: (context, snap) {
            if (snap.connectionState == ConnectionState.waiting) {
              return const Center(child: CircularProgressIndicator());
            }
            if (snap.hasError) {
              return ListView(children: [
                const SizedBox(height: 80),
                Center(child: Text(context.tr('shifts.couldNotLoadShift'), style: TextStyle(color: inkFaint))),
              ]);
            }
            final report = snap.data!;
            final s = report.shift;
            return ListView(
              padding: const EdgeInsets.all(16),
              children: [
                Card(
                  child: Padding(
                    padding: const EdgeInsets.all(14),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          s.isRunning
                              ? '${context.tr('shifts.runningStarted')} ${_fmt(s.startedAt)}'
                              : '${_fmt(s.startedAt)} → ${_fmt(s.endedAt!)}',
                          style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 14),
                        ),
                        const SizedBox(height: 4),
                        Text('${context.tr('shifts.shiftOwner')}: ${report.employeeName ?? '—'}',
                            style: TextStyle(fontSize: 12.5, color: inkFaint)),
                        const SizedBox(height: 8),
                        Wrap(
                          spacing: 16,
                          runSpacing: 6,
                          children: [
                            _stat(context.tr('shifts.total'), '${s.ordersTotal}', inkFaint),
                            _stat(context.tr('shifts.completedLabel'), '${s.ordersCompleted}', inkFaint),
                            _stat(context.tr('shifts.cancelledLabel'), '${s.ordersVoided}', inkFaint),
                            _stat(context.tr('shifts.gross'),
                                '${s.grossSales.toStringAsFixed(2)} ${s.currency}', inkFaint),
                            _stat(context.tr('shifts.netLabel'),
                                '${s.netSales.toStringAsFixed(2)} ${s.currency}', inkFaint),
                          ],
                        ),
                      ],
                    ),
                  ),
                ),
                const SizedBox(height: 12),
                Text(context.tr('shifts.ordersInShift'),
                    style: TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: inkFaint, letterSpacing: 0.5)),
                const SizedBox(height: 8),
                if (report.orders.isEmpty)
                  Padding(
                    padding: const EdgeInsets.symmetric(vertical: 40),
                    child: Center(child: Text(context.tr('shifts.noOrdersInShift'), style: TextStyle(color: inkFaint))),
                  )
                else
                  ...report.orders.map((o) => _orderCard(o, inkFaint)),
              ],
            );
          },
        ),
      ),
    );
  }

  Widget _stat(String label, String value, Color inkFaint) => Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(label, style: TextStyle(fontSize: 10.5, color: inkFaint)),
          Text(value, style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w700)),
        ],
      );

  Widget _orderCard(PosShiftOrderLine o, Color inkFaint) {
    return Card(
      margin: const EdgeInsets.only(bottom: 8),
      child: ListTile(
        title: Text('${context.tr('shifts.receipt')} #${o.receiptNumber ?? '—'} · ${o.total.toStringAsFixed(2)}'),
        subtitle: Text('${o.status} · ${o.paymentMethod} · ${_fmt(o.createdAt)}'),
        trailing: const Icon(Icons.chevron_right_rounded),
        onTap: () => _openOrderDetail(o),
      ),
    );
  }

  Future<void> _openOrderDetail(PosShiftOrderLine o) async {
    showDialog<void>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text('${context.tr('shifts.receipt')} #${o.receiptNumber ?? '—'}'),
        content: FutureBuilder<PosReceipt>(
          future: _orderApi.receipt(o.id),
          builder: (context, snap) {
            if (!snap.hasData) {
              return const SizedBox(height: 80, child: Center(child: CircularProgressIndicator()));
            }
            if (snap.hasError) {
              return Text(context.tr('shifts.couldNotLoadOrder'));
            }
            final r = snap.data!;
            return SingleChildScrollView(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('${r.status} · ${r.paymentMethod}', style: const TextStyle(fontWeight: FontWeight.w600)),
                  if (r.issuedAt != null)
                    Text(_fmt(r.issuedAt!), style: const TextStyle(fontSize: 12, color: Colors.grey)),
                  const Divider(),
                  for (final line in r.lines)
                    Padding(
                      padding: const EdgeInsets.symmetric(vertical: 3),
                      child: Row(
                        children: [
                          Expanded(child: Text('${line.name} ×${line.quantity}')),
                          Text(line.lineTotal.toStringAsFixed(2)),
                        ],
                      ),
                    ),
                  const Divider(),
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Text(context.tr('shifts.subtotal')),
                      Text(r.subtotal.toStringAsFixed(2)),
                    ],
                  ),
                  if (r.discountTotal > 0)
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        Text(context.tr('shifts.discount')),
                        Text('-${r.discountTotal.toStringAsFixed(2)}'),
                      ],
                    ),
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Text(context.tr('shifts.total'),
                          style: const TextStyle(fontWeight: FontWeight.w700)),
                      Text('${r.total.toStringAsFixed(2)} ${r.currency}',
                          style: const TextStyle(fontWeight: FontWeight.w700)),
                    ],
                  ),
                ],
              ),
            );
          },
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx), child: Text(context.tr('common.close'))),
        ],
      ),
    );
  }
}
