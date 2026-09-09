import 'package:flutter/material.dart';
import 'package:fluttertoast/fluttertoast.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/api/report_api.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/components/revenue_chart.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/l10n/app_strings.dart';
import 'package:mr_sales/platform/open_url.dart';
import 'package:mr_sales/state/auth_state.dart';
import 'package:mr_sales/store/store_orders_screen.dart' show statusLabel;
import 'package:mr_sales/theme.dart';

enum _RangePreset { last7, last30, last90 }

extension on _RangePreset {
  String labelFor(BuildContext context) => switch (this) {
    _RangePreset.last7 => context.tr('reports.days7'),
    _RangePreset.last30 => context.tr('reports.days30'),
    _RangePreset.last90 => context.tr('reports.days90'),
  };

  int get days => switch (this) {
    _RangePreset.last7 => 7,
    _RangePreset.last30 => 30,
    _RangePreset.last90 => 90,
  };
}

/// Store Reports tab: the real sales dashboard (Section 50) - revenue,
/// order-status breakdown, top products, distinct customers, a daily-revenue
/// chart, and CSV export - all real SQL aggregates scoped to the caller's
/// own store.
class StoreReportsScreen extends StatefulWidget {
  const StoreReportsScreen({
    super.key,
    required this.storeName,
    required this.onOpenDrawer,
  });

  final String storeName;
  final VoidCallback onOpenDrawer;

  @override
  State<StoreReportsScreen> createState() => _StoreReportsScreenState();
}

class _StoreReportsScreenState extends State<StoreReportsScreen> {
  ReportApi? _api;
  _RangePreset _range = _RangePreset.last30;
  DateTimeRange? _customRange;
  Future<(SalesDashboard, List<RevenuePoint>)>? _future;
  bool _exporting = false;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _api ??= ReportApi(context.read<AuthState>().client);
    _future ??= _load();
  }

  (DateTime, DateTime) _window() {
    final custom = _customRange;
    if (custom != null) {
      // Include the whole end day (the picker gives midnight of that day).
      final end = DateTime(custom.end.year, custom.end.month, custom.end.day, 23, 59, 59).toUtc();
      final start = DateTime(custom.start.year, custom.start.month, custom.start.day).toUtc();
      return (start, end);
    }
    final end = DateTime.now().toUtc();
    final start = end.subtract(Duration(days: _range.days));
    return (start, end);
  }

  Future<(SalesDashboard, List<RevenuePoint>)> _load() async {
    final (start, end) = _window();
    final dashboard = await _api!.salesDashboard(start: start, end: end);
    final series = await _api!.salesTimeseries(start: start, end: end);
    return (dashboard, series);
  }

  Future<void> _reload() {
    final future = _load();
    setState(() {
      _future = future;
    });
    return future;
  }

  void _selectRange(_RangePreset preset) {
    if (preset == _range && _customRange == null) return;
    setState(() {
      _range = preset;
      _customRange = null;
    });
    _reload();
  }

  Future<void> _pickCustomRange() async {
    final now = DateTime.now();
    final initial = _customRange ??
        DateTimeRange(start: now.subtract(Duration(days: _range.days)), end: now);
    final picked = await showDateRangePicker(
      context: context,
      firstDate: DateTime(now.year - 3),
      lastDate: now,
      initialDateRange: initial,
    );
    if (picked == null) return;
    setState(() => _customRange = picked);
    _reload();
  }

  Future<void> _export() async {
    setState(() => _exporting = true);
    try {
      final (start, end) = _window();
      final url = await _api!.exportOrdersCsvUrl(start: start, end: end);
      openUrlInNewTab(url);
    } catch (e) {
      if (mounted) {
        Fluttertoast.showToast(msg: context.trOnce('reports.exportFailed'));
      }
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
    final inkFaint = isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

    return SafeArea(
      child: Scaffold(
        backgroundColor: Colors.transparent,
        body: Column(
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
                      Text(context.tr('reports.title').toUpperCase(),
                          style: TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: inkFaint, letterSpacing: 0.4)),
                      Text(widget.storeName, style: AppTheme.headlineSmall.copyWith(color: ink, fontSize: 16)),
                    ],
                  ),
                ),
                IconButton(
                  onPressed: _exporting ? null : _export,
                  icon: _exporting
                      ? const SizedBox(
                          width: 18,
                          height: 18,
                          child: CircularProgressIndicator(strokeWidth: 2),
                        )
                      : Icon(Icons.file_download_outlined, size: 20, color: ink),
                  tooltip: context.tr('reports.exportCsv'),
                ),
              ],
            ),
          ),
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 20.0),
            child: SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              child: Row(
                children: [
                  for (final preset in _RangePreset.values) ...[
                    ChoiceChip(
                      label: Text(preset.labelFor(context)),
                      selected: _customRange == null && _range == preset,
                      onSelected: (_) => _selectRange(preset),
                      selectedColor: ColorConstant.accentSoft,
                      labelStyle: TextStyle(
                        fontSize: 12.5,
                        fontWeight: FontWeight.w600,
                        color: _customRange == null && _range == preset ? ColorConstant.accent : inkFaint,
                      ),
                      side: BorderSide(color: line),
                      backgroundColor: surface,
                    ),
                    const SizedBox(width: 8),
                  ],
                  ChoiceChip(
                    avatar: Icon(Icons.calendar_month_outlined,
                        size: 15, color: _customRange != null ? ColorConstant.accent : inkFaint),
                    label: Text(_customRange == null
                        ? context.tr('reports.customRange')
                        : '${_customRange!.start.toString().substring(0, 10)} → '
                            '${_customRange!.end.toString().substring(0, 10)}'),
                    selected: _customRange != null,
                    onSelected: (_) => _pickCustomRange(),
                    selectedColor: ColorConstant.accentSoft,
                    labelStyle: TextStyle(
                      fontSize: 12.5,
                      fontWeight: FontWeight.w600,
                      color: _customRange != null ? ColorConstant.accent : inkFaint,
                    ),
                    side: BorderSide(color: line),
                    backgroundColor: surface,
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 8),
          Expanded(
            child: RefreshIndicator(
              onRefresh: _reload,
              child: FutureBuilder<(SalesDashboard, List<RevenuePoint>)>(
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
                              Text(context.tr('reports.loadFailed'), style: TextStyle(color: inkFaint)),
                              const SizedBox(height: 12),
                              OutlinedButton(onPressed: _reload, child: Text(context.tr('common.retry'))),
                            ],
                          ),
                        ),
                      ],
                    );
                  }
                  final (dashboard, series) = snapshot.data!;
                  final currency = dashboard.summary.currency;
                  return ListView(
                    padding: const EdgeInsets.fromLTRB(20, 4, 20, 24),
                    children: [
                      Row(
                        children: [
                          Expanded(
                            child: _KpiCard(
                              label: context.tr('reports.revenue'),
                              value: '${dashboard.summary.revenue.toStringAsFixed(2)} $currency',
                              surface: surface,
                              line: line,
                              ink: ink,
                              inkFaint: inkFaint,
                            ),
                          ),
                          const SizedBox(width: 10),
                          Expanded(
                            child: _KpiCard(
                              label: context.tr('reports.ordersKpi'),
                              value: '${dashboard.summary.orderCount}',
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
                              label: context.tr('reports.customers'),
                              value: '${dashboard.distinctCustomers}',
                              surface: surface,
                              line: line,
                              ink: ink,
                              inkFaint: inkFaint,
                            ),
                          ),
                          const SizedBox(width: 10),
                          Expanded(
                            child: _KpiCard(
                              label: context.tr('reports.discountsGiven'),
                              value: '${dashboard.summary.discountTotal.toStringAsFixed(2)} $currency',
                              surface: surface,
                              line: line,
                              ink: ink,
                              inkFaint: inkFaint,
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 22),
                      Text(context.tr('reports.inStoreSales'),
                          style: AppTheme.headlineSmall.copyWith(color: ink, fontSize: 16)),
                      const SizedBox(height: 4),
                      Text(context.tr('reports.inStoreSalesSub'),
                          style: TextStyle(fontSize: 12, color: inkFaint)),
                      const SizedBox(height: 12),
                      Row(
                        children: [
                          Expanded(
                            child: _KpiCard(
                              label: context.tr('reports.posRevenue'),
                              value:
                                  '${dashboard.pos.revenue.toStringAsFixed(2)} ${dashboard.pos.currency}',
                              surface: surface,
                              line: line,
                              ink: ink,
                              inkFaint: inkFaint,
                            ),
                          ),
                          const SizedBox(width: 10),
                          Expanded(
                            child: _KpiCard(
                              label: context.tr('reports.posOrders'),
                              value: '${dashboard.pos.orderCount}',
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
                              label: context.tr('reports.cashPoolAllTime'),
                              value:
                                  '${dashboard.pos.cashPoolBalance.toStringAsFixed(2)} ${dashboard.pos.currency}',
                              surface: surface,
                              line: line,
                              ink: ink,
                              inkFaint: inkFaint,
                            ),
                          ),
                          const SizedBox(width: 10),
                          Expanded(
                            child: _KpiCard(
                              label: context.tr('reports.voidedThisRange'),
                              value:
                                  '${dashboard.pos.voidedCount} · ${dashboard.pos.voidedTotal.toStringAsFixed(2)} ${dashboard.pos.currency}',
                              surface: surface,
                              line: line,
                              ink: ink,
                              inkFaint: inkFaint,
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 22),
                      Text(context.tr('reports.revenue'), style: AppTheme.headlineSmall.copyWith(color: ink, fontSize: 16)),
                      const SizedBox(height: 12),
                      Container(
                        padding: const EdgeInsets.all(14),
                        decoration: BoxDecoration(
                          color: surface,
                          border: Border.all(color: line),
                          borderRadius: BorderRadius.circular(18),
                        ),
                        child: RevenueChart(points: series, currency: currency),
                      ),
                      const SizedBox(height: 22),
                      Text(context.tr('reports.orderStatus'), style: AppTheme.headlineSmall.copyWith(color: ink, fontSize: 16)),
                      const SizedBox(height: 12),
                      if (dashboard.statusBreakdown.isEmpty)
                        Text(context.tr('reports.noOrdersRange'), style: TextStyle(color: inkFaint))
                      else
                        Container(
                          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 4),
                          decoration: BoxDecoration(
                            color: surface,
                            border: Border.all(color: line),
                            borderRadius: BorderRadius.circular(18),
                          ),
                          child: Column(
                            children: [
                              for (final entry in dashboard.statusBreakdown)
                                Padding(
                                  padding: const EdgeInsets.symmetric(vertical: 10),
                                  child: Row(
                                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                    children: [
                                      Text(statusLabel(context, entry.status),
                                          style: TextStyle(fontSize: 13.5, color: ink)),
                                      Text('${entry.orderCount}',
                                          style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.w700, color: ink)),
                                    ],
                                  ),
                                ),
                            ],
                          ),
                        ),
                      const SizedBox(height: 22),
                      Text(context.tr('reports.topProducts'), style: AppTheme.headlineSmall.copyWith(color: ink, fontSize: 16)),
                      const SizedBox(height: 12),
                      if (dashboard.topProducts.isEmpty)
                        Text(context.tr('reports.noSalesRange'), style: TextStyle(color: inkFaint))
                      else
                        for (final product in dashboard.topProducts)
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
                                            style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.w700, color: ink),
                                            maxLines: 1,
                                            overflow: TextOverflow.ellipsis),
                                        const SizedBox(height: 2),
                                        Text('${product.unitsSold} ${context.tr('reports.sold')}',
                                            style: TextStyle(fontSize: 12, color: inkFaint)),
                                      ],
                                    ),
                                  ),
                                  Text(
                                    '${product.revenue.toStringAsFixed(2)} $currency',
                                    style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.w700, color: ColorConstant.accent),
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
          ),
        ],
        ),
      ),
    );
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
          Text(label, style: TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: inkFaint)),
          const SizedBox(height: 4),
          Text(value, style: AppTheme.headlineSmall.copyWith(color: ink, fontSize: 20)),
        ],
      ),
    );
  }
}
