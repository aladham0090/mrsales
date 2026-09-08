import 'package:flutter/material.dart';
import 'package:fluttertoast/fluttertoast.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/api/order_api.dart';
import 'package:mr_sales/api/store_order_api.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/l10n/app_strings.dart';
import 'package:mr_sales/state/auth_state.dart';
import 'package:mr_sales/theme.dart';

const _allowedTransitions = {
  'PENDING': ['CONFIRMED', 'CANCELLED'],
  'CONFIRMED': ['PROCESSING', 'CANCELLED'],
  'PROCESSING': ['OUT_FOR_DELIVERY', 'CANCELLED'],
  'OUT_FOR_DELIVERY': ['DELIVERED', 'FAILED'],
};

/// Maps a backend order status to a translated label via the shared
/// `status.*` keys.
String statusLabel(BuildContext context, String status) {
  const keys = {
    'PENDING': 'status.pending',
    'CONFIRMED': 'status.confirmed',
    'PROCESSING': 'status.processing',
    'OUT_FOR_DELIVERY': 'status.outForDelivery',
    'DELIVERED': 'status.delivered',
    'CANCELLED': 'status.cancelled',
    'FAILED': 'status.failed',
    'COMPLETED': 'status.completed',
    'VOIDED': 'status.voided',
  };
  final key = keys[status];
  return key == null ? status : context.tr(key);
}

/// Store Orders tab: real orders for the caller's own store (Section 47),
/// with status-advance actions restricted to the server's state machine.
class StoreOrdersScreen extends StatefulWidget {
  const StoreOrdersScreen({
    super.key,
    required this.storeName,
    required this.onOpenDrawer,
  });

  final String storeName;
  final VoidCallback onOpenDrawer;

  @override
  State<StoreOrdersScreen> createState() => _StoreOrdersScreenState();
}

class _StoreOrdersScreenState extends State<StoreOrdersScreen> {
  StoreOrderApi? _api;
  Future<List<Order>>? _future;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _api ??= StoreOrderApi(context.read<AuthState>().client);
    _future ??= _api!.list();
  }

  Future<void> _reload() {
    final future = _api!.list();
    setState(() {
      _future = future;
    });
    return future;
  }

  Future<void> _advance(Order order, String newStatus) async {
    final okMsg =
        '${context.trOnce('orders.updatedTo')} · ${statusLabel(context, newStatus)}';
    final failMsg = context.trOnce('orders.updateFailed');
    try {
      await _api!.updateStatus(order.id, newStatus);
      await _reload();
      Fluttertoast.showToast(msg: okMsg);
    } catch (e) {
      Fluttertoast.showToast(msg: failMsg);
    }
  }

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final surface = isDark ? ColorConstant.bgDark2 : ColorConstant.surface;
    final line = isDark ? ColorConstant.bgDark2 : ColorConstant.line;
    final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;
    final inkFaint = isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

    return SafeArea(
      child: Column(
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 6, 16, 6),
            child: Row(
              children: [
                InkWell(
                  borderRadius: BorderRadius.circular(12),
                  onTap: widget.onOpenDrawer,
                  child: Container(
                    width: 38,
                    height: 38,
                    decoration: BoxDecoration(
                      color: surface,
                      border: Border.all(color: line),
                      borderRadius: BorderRadius.circular(12),
                    ),
                    child: Icon(Icons.menu_rounded, size: 18, color: ink),
                  ),
                ),
                Expanded(
                  child: Column(
                    children: [
                      Text(context.tr('orders.title').toUpperCase(),
                          style: TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: inkFaint, letterSpacing: 0.4)),
                      Text(widget.storeName, style: AppTheme.headlineSmall.copyWith(color: ink, fontSize: 16)),
                    ],
                  ),
                ),
                const SizedBox(width: 38),
              ],
            ),
          ),
          Expanded(
            child: RefreshIndicator(
              onRefresh: _reload,
              child: FutureBuilder<List<Order>>(
                future: _future,
                builder: (context, snapshot) {
                  if (snapshot.connectionState == ConnectionState.waiting) {
                    return const Center(child: CircularProgressIndicator());
                  }
                  if (snapshot.hasError) {
                    return ListView(
                      children: [
                        const SizedBox(height: 60),
                        Center(
                          child: Column(
                            children: [
                              Text(context.tr('orders.loadFailed'), style: TextStyle(color: inkFaint)),
                              const SizedBox(height: 12),
                              OutlinedButton(onPressed: _reload, child: Text(context.tr('common.retry'))),
                            ],
                          ),
                        ),
                      ],
                    );
                  }
                  final orders = snapshot.data ?? const [];
                  if (orders.isEmpty) {
                    return ListView(
                      children: [
                        const SizedBox(height: 60),
                        Center(
                          child: Text(context.tr('orders.none'), style: TextStyle(color: inkFaint)),
                        ),
                      ],
                    );
                  }
                  return ListView(
                    padding: const EdgeInsets.fromLTRB(20, 12, 20, 20),
                    children: [
                      for (final order in orders)
                        Padding(
                          padding: const EdgeInsets.only(bottom: 10),
                          child: _OrderTile(
                            order: order,
                            surface: surface,
                            line: line,
                            ink: ink,
                            inkFaint: inkFaint,
                            onAdvance: (status) => _advance(order, status),
                          ),
                        ),
                    ],
                  );
                },
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _OrderTile extends StatelessWidget {
  const _OrderTile({
    required this.order,
    required this.surface,
    required this.line,
    required this.ink,
    required this.inkFaint,
    required this.onAdvance,
  });

  final Order order;
  final Color surface;
  final Color line;
  final Color ink;
  final Color inkFaint;
  final void Function(String status) onAdvance;

  @override
  Widget build(BuildContext context) {
    final nextStatuses = _allowedTransitions[order.status] ?? const [];
    final n = order.items.length;
    final unit = n == 1 ? context.tr('orders.itemCount') : context.tr('orders.itemsCount');
    final itemsSummary = '$n $unit · ${order.formattedTotal}';

    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: surface,
        border: Border.all(color: line),
        borderRadius: BorderRadius.circular(18),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Container(
                width: 42,
                height: 42,
                decoration: BoxDecoration(color: ColorConstant.surface2, borderRadius: BorderRadius.circular(12)),
                alignment: Alignment.center,
                child: Icon(Icons.receipt_long_outlined, size: 18, color: inkFaint),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text('${context.tr('orders.order')} #${order.id.substring(0, 8)}',
                        style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.w700, color: ink)),
                    const SizedBox(height: 1),
                    Text(itemsSummary, style: TextStyle(fontSize: 12, color: inkFaint)),
                  ],
                ),
              ),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
                decoration: BoxDecoration(color: ColorConstant.accentSoft, borderRadius: BorderRadius.circular(100)),
                child: Text(
                  statusLabel(context, order.status),
                  style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: ColorConstant.accent),
                ),
              ),
            ],
          ),
          if (nextStatuses.isNotEmpty) ...[
            const SizedBox(height: 12),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                for (final status in nextStatuses)
                  OutlinedButton(
                    onPressed: () => onAdvance(status),
                    style: OutlinedButton.styleFrom(
                      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                      minimumSize: Size.zero,
                      tapTargetSize: MaterialTapTargetSize.shrinkWrap,
                    ),
                    child: Text(
                      status == 'CANCELLED' || status == 'FAILED'
                          ? statusLabel(context, status)
                          : '${context.tr('orders.mark')} ${statusLabel(context, status)}',
                      style: const TextStyle(fontSize: 12),
                    ),
                  ),
              ],
            ),
          ],
        ],
      ),
    );
  }
}
