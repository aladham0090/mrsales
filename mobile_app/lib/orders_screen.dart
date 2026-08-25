import 'package:flutter/material.dart';
import 'package:fluttertoast/fluttertoast.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/api/api_exception.dart';
import 'package:mr_sales/api/order_api.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/state/auth_state.dart';
import 'package:mr_sales/theme.dart';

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

  Future<void> _confirmCancel(Order order) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Cancel this order?'),
        content: Text(
          'Order #${order.id.substring(0, 8)} will be cancelled and any '
          'stock it held will be released.',
        ),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(context, false),
              child: const Text('Keep it')),
          TextButton(
              onPressed: () => Navigator.pop(context, true),
              child: const Text('Cancel order')),
        ],
      ),
    );
    if (confirmed != true) return;
    try {
      await _api!.cancelOwn(order.id);
      Fluttertoast.showToast(msg: 'Order cancelled');
      await _reload();
    } on ApiException catch (e) {
      Fluttertoast.showToast(msg: e.message);
    } on ApiConnectionException catch (e) {
      Fluttertoast.showToast(msg: e.message);
    } catch (e) {
      Fluttertoast.showToast(msg: "Couldn't cancel that order.");
    }
  }

  String _statusLabel(String status) {
    switch (status) {
      case 'PENDING':
        return 'Pending';
      case 'CONFIRMED':
        return 'Confirmed';
      case 'PROCESSING':
        return 'Processing';
      case 'OUT_FOR_DELIVERY':
        return 'Out for delivery';
      case 'DELIVERED':
        return 'Delivered';
      case 'CANCELLED':
        return 'Cancelled';
      case 'FAILED':
        return 'Failed';
      default:
        return status;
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
      child: RefreshIndicator(
        onRefresh: _reload,
        child: ListView(
          padding: const EdgeInsets.fromLTRB(20, 16, 20, 24),
          children: [
            Text('Your orders', style: AppTheme.headlineMedium.copyWith(color: ink)),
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
                        Text("Couldn't load your orders.", style: TextStyle(color: inkFaint)),
                        const SizedBox(height: 12.0),
                        OutlinedButton(onPressed: _reload, child: const Text('Retry')),
                      ],
                    ),
                  );
                }
                final orders = snapshot.data ?? const [];
                if (orders.isEmpty) {
                  return Padding(
                    padding: const EdgeInsets.symmetric(vertical: 40.0),
                    child: Center(
                      child: Text('No orders yet.', style: TextStyle(color: inkFaint)),
                    ),
                  );
                }
                return Column(
                  children: [
                    for (final order in orders)
                      Padding(
                        padding: const EdgeInsets.only(bottom: 10),
                        child: Container(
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
                                        Text(_statusLabel(order.status), style: TextStyle(fontSize: 12, color: inkFaint)),
                                      ],
                                    ),
                                  ),
                                  Text(
                                    order.formattedTotal,
                                    style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.w700, color: ColorConstant.accent),
                                  ),
                                ],
                              ),
                              if (order.isCancellableByCustomer) ...[
                                const SizedBox(height: 10),
                                Align(
                                  alignment: Alignment.centerRight,
                                  child: OutlinedButton(
                                    onPressed: () => _confirmCancel(order),
                                    child: const Text('Cancel order'),
                                  ),
                                ),
                              ],
                            ],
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
