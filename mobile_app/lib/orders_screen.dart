import 'package:flutter/material.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/theme.dart';

/// Customer order-history placeholder. Not wired to the backend orders API
/// yet - static content for this UI pass.
class OrdersScreen extends StatelessWidget {
  const OrdersScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final surface = isDark ? ColorConstant.bgDark2 : ColorConstant.surface;
    final line = isDark ? ColorConstant.bgDark2 : ColorConstant.line;
    final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;
    final inkFaint = isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

    final orders = [
      (id: '#4471', status: 'Out for delivery', total: '340 EGP'),
      (id: '#4402', status: 'Delivered', total: '120 EGP'),
      (id: '#4389', status: 'Delivered', total: '85 EGP'),
    ];

    return SafeArea(
      child: ListView(
        padding: const EdgeInsets.fromLTRB(20, 16, 20, 24),
        children: [
          Text('Your orders', style: AppTheme.headlineMedium.copyWith(color: ink)),
          const SizedBox(height: 18),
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
                child: Row(
                  children: [
                    Container(
                      width: 44,
                      height: 44,
                      decoration: BoxDecoration(
                        color: ColorConstant.surface2.withValues(alpha: isDark ? 0.15 : 1),
                        borderRadius: BorderRadius.circular(12),
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text('Order ${order.id}', style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.w700, color: ink)),
                          const SizedBox(height: 2),
                          Text(order.status, style: TextStyle(fontSize: 12, color: inkFaint)),
                        ],
                      ),
                    ),
                    Text(order.total, style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.w700, color: ColorConstant.accent)),
                  ],
                ),
              ),
            ),
        ],
      ),
    );
  }
}
