import 'package:flutter/material.dart';
import 'package:fluttertoast/fluttertoast.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/api/inventory_report_api.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/components/custom_appbar.dart';
import 'package:mr_sales/l10n/app_strings.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/platform/open_url.dart';
import 'package:mr_sales/state/auth_state.dart';
import 'package:mr_sales/theme.dart';

/// Inventory report: stock on hand, what is out of stock or running low, and
/// what the stock is worth at supplier cost. Every figure is a real SQL
/// aggregate scoped to the caller's own store.
class StoreInventoryReportScreen extends StatefulWidget {
  const StoreInventoryReportScreen({super.key});

  @override
  State<StoreInventoryReportScreen> createState() =>
      _StoreInventoryReportScreenState();
}

class _StoreInventoryReportScreenState
    extends State<StoreInventoryReportScreen> {
  InventoryReportApi? _api;
  Future<InventoryDashboard>? _future;
  bool _exporting = false;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _api ??= InventoryReportApi(context.read<AuthState>().client);
    _future ??= _api!.inventoryDashboard();
  }

  Future<void> _reload() {
    final future = _api!.inventoryDashboard();
    setState(() {
      _future = future;
    });
    return future;
  }

  Future<void> _export() async {
    setState(() => _exporting = true);
    try {
      openUrlInNewTab(await _api!.exportInventoryCsvUrl());
    } catch (e) {
      Fluttertoast.showToast(msg: "Couldn't export inventory.");
    } finally {
      if (mounted) setState(() => _exporting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final surface = isDark ? ColorConstant.bgDark2 : ColorConstant.surface;
    final line = isDark ? ColorConstant.bgDark2 : ColorConstant.line;
    final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;
    final inkFaint =
        isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

    return Scaffold(
      appBar: CustomAppBar(
        title: context.tr('inventory.title'),
        actions: [
          IconButton(
            onPressed: _exporting ? null : _export,
            icon: _exporting
                ? const SizedBox(
                    width: 18,
                    height: 18,
                    child: CircularProgressIndicator(strokeWidth: 2),
                  )
                : Icon(Icons.file_download_outlined, size: 20, color: ink),
            tooltip: 'Export CSV',
          ),
        ],
      ),
      body: RefreshIndicator(
        onRefresh: _reload,
        child: FutureBuilder<InventoryDashboard>(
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
                        Text(context.tr('inventory.loadFailed'),
                            style: TextStyle(color: inkFaint)),
                        const SizedBox(height: 12),
                        OutlinedButton(
                            onPressed: _reload, child: Text(context.tr('common.retry'))),
                      ],
                    ),
                  ),
                ],
              );
            }
            final dashboard = snapshot.data!;
            final summary = dashboard.summary;
            return ListView(
              padding: const EdgeInsets.fromLTRB(20, 16, 20, 24),
              children: [
                Row(
                  children: [
                    Expanded(
                      child: _KpiCard(
                        label: 'Units in stock',
                        value: summary.totalUnits.toStringAsFixed(0),
                        surface: surface,
                        line: line,
                        ink: ink,
                        inkFaint: inkFaint,
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: _KpiCard(
                        label: 'Stock value',
                        value:
                            '${summary.stockValue.toStringAsFixed(2)} ${summary.currency}',
                        surface: surface,
                        line: line,
                        ink: ink,
                        inkFaint: inkFaint,
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 10),
                Row(
                  children: [
                    Expanded(
                      child: _KpiCard(
                        label: 'Out of stock',
                        value: '${summary.outOfStockCount}',
                        surface: surface,
                        line: line,
                        ink: ink,
                        inkFaint: inkFaint,
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: _KpiCard(
                        label: 'Low stock',
                        value: '${summary.lowStockCount}',
                        surface: surface,
                        line: line,
                        ink: ink,
                        inkFaint: inkFaint,
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 10),
                _KpiCard(
                  label: 'Tracked products',
                  value: '${summary.trackedProducts}',
                  surface: surface,
                  line: line,
                  ink: ink,
                  inkFaint: inkFaint,
                ),
                const SizedBox(height: 22),
                Text('Needs attention',
                    style:
                        AppTheme.headlineSmall.copyWith(color: ink, fontSize: 16)),
                const SizedBox(height: 12),
                if (dashboard.attentionProducts.isEmpty)
                  Text('Every tracked product is above its threshold.',
                      style: TextStyle(color: inkFaint))
                else
                  for (final product in dashboard.attentionProducts)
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
                                  Text(product.productName,
                                      style: TextStyle(
                                          fontSize: 13.5,
                                          fontWeight: FontWeight.w700,
                                          color: ink),
                                      maxLines: 1,
                                      overflow: TextOverflow.ellipsis),
                                  const SizedBox(height: 2),
                                  Text(
                                    _attentionLabel(product),
                                    style: TextStyle(
                                        fontSize: 12,
                                        color: product.isOutOfStock
                                            ? ColorConstant.accent
                                            : inkFaint),
                                  ),
                                ],
                              ),
                            ),
                            Text(
                              product.stockQuantity.toStringAsFixed(0),
                              style: TextStyle(
                                  fontSize: 15,
                                  fontWeight: FontWeight.w700,
                                  color: product.isOutOfStock
                                      ? ColorConstant.accent
                                      : ink),
                            ),
                          ],
                        ),
                      ),
                    ),
              ],
            );
          },
        ),
      ),
    );
  }

  static String _attentionLabel(ProductStockEntry product) {
    if (product.isOutOfStock) return 'Out of stock';
    if (product.needsReorder) return 'At reorder point';
    return 'Low stock';
  }
}

class _KpiCard extends StatelessWidget {
  const _KpiCard({
    required this.label,
    required this.value,
    required this.surface,
    required this.line,
    required this.ink,
    required this.inkFaint,
  });

  final String label;
  final String value;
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
          Text(label,
              style: TextStyle(
                  fontSize: 11, fontWeight: FontWeight.w600, color: inkFaint)),
          const SizedBox(height: 4),
          Text(value,
              style: AppTheme.headlineSmall.copyWith(color: ink, fontSize: 20)),
        ],
      ),
    );
  }
}
