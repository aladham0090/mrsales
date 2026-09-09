import 'package:flutter/material.dart';
import 'package:fluttertoast/fluttertoast.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/api/api_exception.dart';
import 'package:mr_sales/api/order_api.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/components/custom_appbar.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/l10n/app_strings.dart';
import 'package:mr_sales/state/auth_state.dart';
import 'package:mr_sales/theme.dart';

/// Translated label for a backend order status. Shared by the customer
/// orders screen and product/order tiles elsewhere.
String orderStatusLabel(BuildContext context, String status) {
  const keys = {
    'PENDING': 'status.pending',
    'CONFIRMED': 'status.confirmed',
    'PROCESSING': 'status.processing',
    'OUT_FOR_DELIVERY': 'status.outForDelivery',
    'DELIVERED': 'status.delivered',
    'CANCELLED': 'status.cancelled',
    'FAILED': 'status.failed',
  };
  final key = keys[status];
  return key == null ? status : context.tr(key);
}

/// Customer order-history screen, wired to GET /orders (Section 16). Each
/// order is scoped to the caller's own customer_id server-side.
class OrdersScreen extends StatefulWidget {
  const OrdersScreen({super.key});

  @override
  State<OrdersScreen> createState() => _OrdersScreenState();
}

class _OrdersScreenState extends State<OrdersScreen> {
  OrderApi? _api;
  Future<List<Order>>? _future;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _api ??= OrderApi(context.read<AuthState>().client);
    _future ??= _api!.listOwn();
  }

  Future<void> _reload() {
    final future = _api!.listOwn();
    setState(() {
      _future = future;
    });
    return future;
  }

  /// Always reloads on return - the detail screen may have cancelled the
  /// order, and a cheap extra list fetch is worth never showing stale data.
  Future<void> _openDetail(Order order) async {
    await Navigator.push(
      context,
      MaterialPageRoute(builder: (_) => OrderDetailScreen(orderId: order.id)),
    );
    await _reload();
  }

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final surface = isDark ? ColorConstant.bgDark2 : ColorConstant.surface;
    final line = isDark ? ColorConstant.bgDark2 : ColorConstant.line;
    final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;
    final inkFaint = isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

    return SafeArea(
      child: RefreshIndicator(
        onRefresh: _reload,
        child: ListView(
          padding: const EdgeInsets.fromLTRB(20, 16, 20, 24),
          children: [
            Text(context.tr('custOrders.title'), style: AppTheme.headlineMedium.copyWith(color: ink)),
            const SizedBox(height: 18),
            FutureBuilder<List<Order>>(
              future: _future,
              builder: (context, snapshot) {
                if (snapshot.connectionState == ConnectionState.waiting) {
                  return const Padding(
                    padding: EdgeInsets.symmetric(vertical: 60.0),
                    child: Center(child: CircularProgressIndicator()),
                  );
                }
                if (snapshot.hasError) {
                  return Padding(
                    padding: const EdgeInsets.symmetric(vertical: 40.0),
                    child: Column(
                      children: [
                        Text(context.tr('custOrders.loadFailed'), style: TextStyle(color: inkFaint)),
                        const SizedBox(height: 12.0),
                        OutlinedButton(onPressed: _reload, child: Text(context.tr('common.retry'))),
                      ],
                    ),
                  );
                }
                final orders = snapshot.data ?? const [];
                if (orders.isEmpty) {
                  return Padding(
                    padding: const EdgeInsets.symmetric(vertical: 40.0),
                    child: Center(
                      child: Text(context.tr('custOrders.none'), style: TextStyle(color: inkFaint)),
                    ),
                  );
                }
                return Column(
                  children: [
                    for (final order in orders)
                      Padding(
                        padding: const EdgeInsets.only(bottom: 10),
                        child: Material(
                          color: surface,
                          borderRadius: BorderRadius.circular(18),
                          child: InkWell(
                            borderRadius: BorderRadius.circular(18),
                            onTap: () => _openDetail(order),
                            child: Container(
                              padding: const EdgeInsets.all(14),
                              decoration: BoxDecoration(
                                border: Border.all(color: line),
                                borderRadius: BorderRadius.circular(18),
                              ),
                              child: Row(
                                children: [
                                  Container(
                                    width: 44,
                                    height: 44,
                                    decoration: BoxDecoration(
                                      color: ColorConstant.surface2.withValues(alpha: isDark ? 0.15 : 1),
                                      borderRadius: BorderRadius.circular(12),
                                    ),
                                    alignment: Alignment.center,
                                    child: Icon(Icons.receipt_long_outlined, size: 20, color: inkFaint),
                                  ),
                                  const SizedBox(width: 12),
                                  Expanded(
                                    child: Column(
                                      crossAxisAlignment: CrossAxisAlignment.start,
                                      children: [
                                        Text(
                                          'Order #${order.id.substring(0, 8)}',
                                          style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.w700, color: ink),
                                        ),
                                        const SizedBox(height: 2),
                                        Text(orderStatusLabel(context, order.status), style: TextStyle(fontSize: 12, color: inkFaint)),
                                      ],
                                    ),
                                  ),
                                  Text(
                                    order.formattedTotal,
                                    style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.w700, color: ColorConstant.accent),
                                  ),
                                  const SizedBox(width: 6),
                                  Icon(Icons.chevron_right_rounded, size: 20, color: inkFaint),
                                ],
                              ),
                            ),
                          ),
                        ),
                      ),
                  ],
                );
              },
            ),
          ],
        ),
      ),
    );
  }
}

/// Order detail: quantity/product/total per line, with a single way back.
/// The cancel action only appears while the order is still cancellable
/// (PENDING/CONFIRMED) and calls the exact same [OrderApi.cancelOwn] the
/// list screen uses.
class OrderDetailScreen extends StatefulWidget {
  const OrderDetailScreen({super.key, required this.orderId});

  final String orderId;

  @override
  State<OrderDetailScreen> createState() => _OrderDetailScreenState();
}

class _OrderDetailScreenState extends State<OrderDetailScreen> {
  OrderApi? _api;
  late Future<Order> _future;
  bool _busy = false;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (_api == null) {
      _api = OrderApi(context.read<AuthState>().client);
      _future = _api!.getOwn(widget.orderId);
    }
  }

  void _refresh() {
    setState(() {
      _future = _api!.getOwn(widget.orderId);
    });
  }

  Future<void> _confirmCancel(Order order) async {
    final okMsg = context.trOnce('custOrders.cancelled');
    final failMsg = context.trOnce('custOrders.cancelFailed');
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(context.tr('custOrders.cancelQuestion')),
        content: Text('#${order.id.substring(0, 8)}'),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(context, false),
              child: Text(context.tr('custOrders.keepIt'))),
          TextButton(
              onPressed: () => Navigator.pop(context, true),
              child: Text(context.tr('custOrders.cancelOrder'))),
        ],
      ),
    );
    if (confirmed != true || _busy) return;
    setState(() => _busy = true);
    try {
      await _api!.cancelOwn(order.id);
      Fluttertoast.showToast(msg: okMsg);
      _refresh();
    } on ApiException catch (e) {
      Fluttertoast.showToast(msg: e.message);
    } on ApiConnectionException catch (e) {
      Fluttertoast.showToast(msg: e.message);
    } catch (e) {
      Fluttertoast.showToast(msg: failMsg);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final surface = isDark ? ColorConstant.bgDark2 : ColorConstant.surface;
    final line = isDark ? ColorConstant.bgDark2 : ColorConstant.line;
    final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;
    final inkFaint = isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

    return Scaffold(
      appBar: CustomAppBar(title: context.tr('custOrders.detailTitle')),
      body: FutureBuilder<Order>(
        future: _future,
        builder: (context, snapshot) {
          if (snapshot.connectionState == ConnectionState.waiting) {
            return const Center(child: CircularProgressIndicator());
          }
          if (snapshot.hasError) {
            return Center(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Text(context.tr('custOrders.detailLoadFailed'), style: TextStyle(color: inkFaint)),
                  const SizedBox(height: 12),
                  OutlinedButton(onPressed: _refresh, child: Text(context.tr('common.retry'))),
                ],
              ),
            );
          }
          final order = snapshot.data!;
          return ListView(
            padding: const EdgeInsets.fromLTRB(20, 16, 20, 32),
            children: [
              Row(
                children: [
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text('Order #${order.id.substring(0, 8)}',
                            style: AppTheme.headlineSmall.copyWith(color: ink, fontSize: 20)),
                        const SizedBox(height: 2),
                        Text(
                          '${order.createdAt.year}-${order.createdAt.month.toString().padLeft(2, '0')}-'
                          '${order.createdAt.day.toString().padLeft(2, '0')}',
                          style: TextStyle(fontSize: 13, color: inkFaint),
                        ),
                      ],
                    ),
                  ),
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
                    decoration: BoxDecoration(
                      color: ColorConstant.accent.withValues(alpha: 0.14),
                      borderRadius: BorderRadius.circular(8),
                    ),
                    child: Text(
                      orderStatusLabel(context, order.status),
                      style: const TextStyle(
                          fontSize: 11, fontWeight: FontWeight.w700, color: ColorConstant.accent),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 18),
              Container(
                padding: const EdgeInsets.all(16),
                decoration: BoxDecoration(
                  color: surface,
                  border: Border.all(color: line),
                  borderRadius: BorderRadius.circular(18),
                ),
                child: Column(
                  children: [
                    _moneyRow(context.tr('custOrders.subtotal'), order.subtotal, order.currency, inkFaint, ink),
                    if (order.discountTotal > 0)
                      _moneyRow(context.tr('custOrders.discount'), -order.discountTotal, order.currency, inkFaint, ColorConstant.good),
                    if (order.deliveryFee > 0)
                      _moneyRow(context.tr('custOrders.delivery'), order.deliveryFee, order.currency, inkFaint, ink),
                    const Divider(height: 18),
                    _moneyRow(context.tr('custOrders.total'), order.total, order.currency, ink, ColorConstant.accent, emphasise: true),
                  ],
                ),
              ),
              if (order.shippingAddress != null && order.shippingAddress!.isNotEmpty) ...[
                const SizedBox(height: 18),
                Text(context.tr('custOrders.deliveryAddress'),
                    style: AppTheme.headlineSmall.copyWith(color: ink, fontSize: 15)),
                const SizedBox(height: 6),
                Text(order.shippingAddress!, style: TextStyle(color: inkFaint)),
              ],
              const SizedBox(height: 22),
              Text(context.tr('custOrders.items'), style: AppTheme.headlineSmall.copyWith(color: ink, fontSize: 15)),
              const SizedBox(height: 12),
              for (final item in order.items)
                Padding(
                  padding: const EdgeInsets.only(bottom: 10),
                  child: Container(
                    padding: const EdgeInsets.all(14),
                    decoration: BoxDecoration(
                      color: surface,
                      border: Border.all(color: line),
                      borderRadius: BorderRadius.circular(18),
                    ),
                    child: Row(
                      children: [
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(item.productNameSnapshot,
                                  style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.w700, color: ink),
                                  maxLines: 1,
                                  overflow: TextOverflow.ellipsis),
                              const SizedBox(height: 2),
                              Text(
                                '${item.quantity} x ${item.unitPriceSnapshot.toStringAsFixed(2)} ${order.currency}',
                                style: TextStyle(fontSize: 12, color: inkFaint),
                              ),
                            ],
                          ),
                        ),
                        Text(
                          '${item.lineTotal.toStringAsFixed(2)} ${order.currency}',
                          style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.w700, color: ink),
                        ),
                      ],
                    ),
                  ),
                ),
              const SizedBox(height: 12),
              if (order.isCancellableByCustomer)
                SizedBox(
                  width: double.infinity,
                  height: 48,
                  child: OutlinedButton(
                    onPressed: _busy ? null : () => _confirmCancel(order),
                    child: Text(_busy ? 'Cancelling...' : 'Cancel order'),
                  ),
                ),
            ],
          );
        },
      ),
    );
  }

  Widget _moneyRow(
    String label,
    double amount,
    String currency,
    Color labelColor,
    Color valueColor, {
    bool emphasise = false,
  }) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 3),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Text(label,
              style: TextStyle(
                  fontSize: emphasise ? 14 : 12.5,
                  fontWeight: emphasise ? FontWeight.w700 : FontWeight.w500,
                  color: labelColor)),
          Text('${amount.toStringAsFixed(2)} $currency',
              style: TextStyle(
                  fontSize: emphasise ? 15 : 12.5,
                  fontWeight: emphasise ? FontWeight.w700 : FontWeight.w600,
                  color: valueColor)),
        ],
      ),
    );
  }
}
