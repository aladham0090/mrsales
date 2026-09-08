import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/api/api_exception.dart';
import 'package:mr_sales/api/pos_order_api.dart';
import 'package:mr_sales/components/custom_appbar.dart';
import 'package:mr_sales/l10n/app_strings.dart';
import 'package:mr_sales/state/auth_state.dart';
import 'package:mr_sales/store/store_orders_screen.dart' show statusLabel;

/// Lists the store's in-store POS sales (`pos_orders`) — the walk-in orders
/// rung up on the Create Order screen. These never appear on the customer
/// "Orders" screen because a POS sale has no customer; this is where the
/// store owner reviews them. A completed sale can be voided here (reverses
/// stock + the cash pool, server-side).
class StorePosHistoryScreen extends StatefulWidget {
  const StorePosHistoryScreen({super.key});

  @override
  State<StorePosHistoryScreen> createState() => _StorePosHistoryScreenState();
}

class _StorePosHistoryScreenState extends State<StorePosHistoryScreen> {
  late final PosOrderApi _api;
  Future<(List<PosOrder>, PosCashSummary?)>? _future;
  bool _busy = false;
  String? _statusFilter; // null = all

  @override
  void initState() {
    super.initState();
    _api = PosOrderApi(context.read<AuthState>().client);
    _reload();
  }

  void _reload() {
    setState(() {
      _future = _load();
    });
  }

  Future<(List<PosOrder>, PosCashSummary?)> _load() async {
    final orders = await _api.list(limit: 100, status: _statusFilter);
    PosCashSummary? summary;
    try {
      summary = await _api.summary();
    } catch (_) {
      /* non-fatal */
    }
    return (orders, summary);
  }

  Future<void> _void(PosOrder o) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(
            '${context.tr('posHistory.voidQuestion')} #${o.receiptNumber ?? '—'}'),
        content: Text(context.tr('posHistory.voidBody')),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx, false),
            child: Text(context.tr('common.cancel')),
          ),
          FilledButton(
            style: FilledButton.styleFrom(backgroundColor: Colors.redAccent),
            onPressed: () => Navigator.pop(ctx, true),
            child: Text(context.tr('posHistory.void')),
          ),
        ],
      ),
    );
    if (ok != true) return;
    setState(() => _busy = true);
    try {
      await _api.voidOrder(o.id);
      _reload();
    } on ApiException catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(e.message)));
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: CustomAppBar(title: context.tr('posHistory.title')),
      body: RefreshIndicator(
        onRefresh: () async => _reload(),
        child: FutureBuilder<(List<PosOrder>, PosCashSummary?)>(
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
                        : context.tr('posHistory.loadFailed'),
                  ),
                ),
              ]);
            }
            final (orders, summary) = snap.data!;
            return ListView(
              padding: const EdgeInsets.all(12),
              children: [
                if (summary != null)
                  Card(
                    child: Padding(
                      padding: const EdgeInsets.all(14),
                      child: Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          _stat(context.tr('posHistory.cashPool'),
                              '${summary.poolBalance.toStringAsFixed(2)} ${summary.currency}'),
                          _stat(context.tr('posHistory.today'),
                              '${summary.completedOrdersToday} · ${summary.totalTakenToday.toStringAsFixed(0)}'),
                        ],
                      ),
                    ),
                  ),
                const SizedBox(height: 4),
                Wrap(
                  spacing: 8,
                  children: [
                    _filterChip(context.tr('posHistory.all'), null),
                    _filterChip(context.tr('posHistory.completed'), 'COMPLETED'),
                    _filterChip(context.tr('posHistory.pending'), 'PENDING'),
                    _filterChip(context.tr('posHistory.voided'), 'VOIDED'),
                  ],
                ),
                const SizedBox(height: 8),
                if (orders.isEmpty)
                  Padding(
                    padding: const EdgeInsets.symmetric(vertical: 40),
                    child: Center(child: Text(context.tr('posHistory.none'))),
                  )
                else
                  ...orders.map((o) => _orderCard(context, o)),
              ],
            );
          },
        ),
      ),
    );
  }

  Widget _stat(String label, String value) => Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(label,
              style: const TextStyle(fontSize: 11, color: Colors.grey)),
          const SizedBox(height: 2),
          Text(value,
              style: const TextStyle(
                  fontSize: 15, fontWeight: FontWeight.w700)),
        ],
      );

  Widget _filterChip(String label, String? value) => ChoiceChip(
        label: Text(label),
        selected: _statusFilter == value,
        onSelected: (_) {
          setState(() => _statusFilter = value);
          _reload();
        },
      );

  Widget _orderCard(BuildContext context, PosOrder o) {
    final when = o.completedAt ?? o.voidedAt;
    return Card(
      child: ListTile(
        title: Text(
          '${context.tr('posHistory.receiptNo')}${o.receiptNumber ?? '—'} · '
          '${o.total.toStringAsFixed(2)} ${o.currency}',
        ),
        subtitle: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              '${statusLabel(context, o.status)} · ${o.paymentMethod}'
              '${when != null ? ' · ${when.toLocal().toString().substring(0, 16)}' : ''}',
            ),
            const SizedBox(height: 2),
            Text(
              o.items
                  .map((i) => '${i.name} ×${i.quantity}')
                  .join(', '),
              style: const TextStyle(fontSize: 12, color: Colors.grey),
              maxLines: 2,
              overflow: TextOverflow.ellipsis,
            ),
          ],
        ),
        trailing: o.isCompleted
            ? TextButton(
                onPressed: _busy ? null : () => _void(o),
                child: Text(context.tr('posHistory.void')),
              )
            : null,
        isThreeLine: true,
      ),
    );
  }
}
