import 'package:flutter/material.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/theme.dart';

/// Store Orders tab: the day-to-day operational view - KPIs, an entry
/// point into the AI assistant for store-side questions, and pending
/// orders. UI-only for this pass.
class StoreOrdersScreen extends StatelessWidget {
  const StoreOrdersScreen({
    super.key,
    required this.storeName,
    required this.onOpenDrawer,
  });

  final String storeName;
  final VoidCallback onOpenDrawer;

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
                  onTap: onOpenDrawer,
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
                      Text('ORDERS · TODAY',
                          style: TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: inkFaint, letterSpacing: 0.4)),
                      Text(storeName, style: AppTheme.headlineSmall.copyWith(color: ink, fontSize: 16)),
                    ],
                  ),
                ),
                Container(
                  width: 38,
                  height: 38,
                  decoration: BoxDecoration(
                    color: surface,
                    border: Border.all(color: line),
                    borderRadius: BorderRadius.circular(12),
                  ),
                  child: Icon(Icons.notifications_none_rounded, size: 17, color: inkFaint),
                ),
              ],
            ),
          ),
          Expanded(
            child: ListView(
              padding: const EdgeInsets.fromLTRB(20, 12, 20, 20),
              children: [
                Row(
                  children: [
                    Expanded(
                      child: _KpiCard(
                        label: "Today's Revenue",
                        value: '4,280 EGP',
                        delta: '+12.4%',
                        deltaColor: ColorConstant.good,
                        surface: surface,
                        line: line,
                        ink: ink,
                        inkFaint: inkFaint,
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: _KpiCard(
                        label: 'New Orders',
                        value: '7',
                        delta: '3 pending',
                        deltaColor: ColorConstant.accent,
                        surface: surface,
                        line: line,
                        ink: ink,
                        inkFaint: inkFaint,
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 14),
                Container(
                  padding: const EdgeInsets.all(20),
                  decoration: BoxDecoration(
                    gradient: const LinearGradient(
                      begin: Alignment.topLeft,
                      end: Alignment.bottomRight,
                      colors: [Color(0xff3a3128), Color(0xff211d19)],
                    ),
                    borderRadius: BorderRadius.circular(22),
                  ),
                  child: Row(
                    children: [
                      Container(
                        width: 46,
                        height: 46,
                        decoration: BoxDecoration(
                          color: const Color(0xff463c30),
                          borderRadius: BorderRadius.circular(16),
                        ),
                        child: const Icon(Icons.chat_bubble_outline_rounded, size: 20, color: ColorConstant.inkOnDark),
                      ),
                      const SizedBox(width: 14),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: const [
                            Text('Ask Mr.Sales about your store',
                                style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.w600, color: ColorConstant.inkOnDark)),
                            SizedBox(height: 2),
                            Text('"How did I do this week?"',
                                style: TextStyle(fontSize: 12, color: ColorConstant.inkOnDarkSoft)),
                          ],
                        ),
                      ),
                      const Icon(Icons.chevron_right_rounded, size: 18, color: ColorConstant.inkOnDarkSoft),
                    ],
                  ),
                ),
                const SizedBox(height: 22),
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    Text('Pending orders', style: AppTheme.headlineSmall.copyWith(color: ink, fontSize: 17)),
                    Text('View all', style: TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600, color: ColorConstant.accent)),
                  ],
                ),
                const SizedBox(height: 12),
                _PendingOrderTile(
                  orderId: '#4471',
                  customer: 'Sara M.',
                  summary: '2 items · 340 EGP',
                  surface: surface,
                  line: line,
                  ink: ink,
                  inkFaint: inkFaint,
                ),
                const SizedBox(height: 10),
                _PendingOrderTile(
                  orderId: '#4470',
                  customer: 'Omar K.',
                  summary: '1 item · 120 EGP',
                  surface: surface,
                  line: line,
                  ink: ink,
                  inkFaint: inkFaint,
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _KpiCard extends StatelessWidget {
  const _KpiCard({
    required this.label,
    required this.value,
    required this.delta,
    required this.deltaColor,
    required this.surface,
    required this.line,
    required this.ink,
    required this.inkFaint,
  });

  final String label;
  final String value;
  final String delta;
  final Color deltaColor;
  final Color surface;
  final Color line;
  final Color ink;
  final Color inkFaint;

  @override
  Widget build(BuildContext context) {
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
          Text(label, style: TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: inkFaint)),
          const SizedBox(height: 4),
          Text(value, style: AppTheme.headlineSmall.copyWith(color: ink, fontSize: 20)),
          const SizedBox(height: 2),
          Text(delta, style: TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: deltaColor)),
        ],
      ),
    );
  }
}

class _PendingOrderTile extends StatelessWidget {
  const _PendingOrderTile({
    required this.orderId,
    required this.customer,
    required this.summary,
    required this.surface,
    required this.line,
    required this.ink,
    required this.inkFaint,
  });

  final String orderId;
  final String customer;
  final String summary;
  final Color surface;
  final Color line;
  final Color ink;
  final Color inkFaint;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: surface,
        border: Border.all(color: line),
        borderRadius: BorderRadius.circular(18),
      ),
      child: Row(
        children: [
          Container(
            width: 42,
            height: 42,
            decoration: BoxDecoration(color: ColorConstant.surface2, borderRadius: BorderRadius.circular(12)),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('Order $orderId · $customer', style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.w700, color: ink)),
                const SizedBox(height: 1),
                Text(summary, style: TextStyle(fontSize: 12, color: inkFaint)),
              ],
            ),
          ),
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
            decoration: BoxDecoration(color: ColorConstant.accentSoft, borderRadius: BorderRadius.circular(100)),
            child: const Text('Pending', style: TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: ColorConstant.accent)),
          ),
        ],
      ),
    );
  }
}
