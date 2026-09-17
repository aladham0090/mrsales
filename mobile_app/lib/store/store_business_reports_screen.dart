import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:fluttertoast/fluttertoast.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/api/api_exception.dart';
import 'package:mr_sales/api/business_report_api.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/components/custom_appbar.dart';
import 'package:mr_sales/components/labeled_bar_chart.dart';
import 'package:mr_sales/components/report_export_sheet.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/l10n/app_strings.dart';
import 'package:mr_sales/state/auth_state.dart';
import 'package:mr_sales/theme.dart';

enum _ReportTab {
  overview,
  products,
  customers,
  expenses,
  profitAndLoss,
  payments,
  staff,
  insights,
}

/// Business Reports hub (SQL reporting round): the 8 reports here that don't
/// already have a home elsewhere in the app - Sales/Purchase/Inventory/
/// Suppliers already have their own screens (Reports tab, Inventory,
/// Suppliers), and Campaigns performance lives on the campaign detail screen
/// next to the campaign it belongs to.
///
/// Every figure is a real SQL aggregate scoped to the caller's own store -
/// the same service methods the owner-chat AI tools call. Expenses/Profit &
/// Loss/Payments are gated server-side to the store owner
/// (`FINANCE_REPORT_READ`); a non-owner sees a locked state instead of a
/// raw 403, matching this app's existing server-side-only gating pattern
/// (there is no client-side role concept anywhere else in the app either).
class StoreBusinessReportsScreen extends StatefulWidget {
  const StoreBusinessReportsScreen({super.key});

  @override
  State<StoreBusinessReportsScreen> createState() => _StoreBusinessReportsScreenState();
}

class _StoreBusinessReportsScreenState extends State<StoreBusinessReportsScreen> {
  BusinessReportApi? _api;
  _ReportTab _tab = _ReportTab.overview;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _api ??= BusinessReportApi(context.read<AuthState>().client);
  }

  String _tabLabel(BuildContext context, _ReportTab tab) => switch (tab) {
        _ReportTab.overview => context.tr('bizReports.tabOverview'),
        _ReportTab.products => context.tr('bizReports.tabProducts'),
        _ReportTab.customers => context.tr('bizReports.tabCustomers'),
        _ReportTab.expenses => context.tr('bizReports.tabExpenses'),
        _ReportTab.profitAndLoss => context.tr('bizReports.tabProfitAndLoss'),
        _ReportTab.payments => context.tr('bizReports.tabPayments'),
        _ReportTab.staff => context.tr('bizReports.tabStaff'),
        _ReportTab.insights => context.tr('bizReports.tabInsights'),
      };

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final surface = isDark ? ColorConstant.bgDark2 : ColorConstant.surface;
    final line = isDark ? ColorConstant.bgDark2 : ColorConstant.line;
    final inkFaint = isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

    return Scaffold(
      appBar: CustomAppBar(title: context.tr('bizReports.title')),
      body: Column(
        children: [
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 16),
            child: SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              child: Row(
                children: [
                  for (final tab in _ReportTab.values) ...[
                    ChoiceChip(
                      label: Text(_tabLabel(context, tab)),
                      selected: _tab == tab,
                      onSelected: (_) => setState(() => _tab = tab),
                      selectedColor: ColorConstant.accentSoft,
                      labelStyle: TextStyle(
                        fontSize: 12.5,
                        fontWeight: FontWeight.w600,
                        color: _tab == tab ? ColorConstant.accent : inkFaint,
                      ),
                      side: BorderSide(color: line),
                      backgroundColor: surface,
                    ),
                    const SizedBox(width: 8),
                  ],
                ],
              ),
            ),
          ),
          const SizedBox(height: 8),
          Expanded(
            child: switch (_tab) {
              _ReportTab.overview => _OverviewTab(api: _api!),
              _ReportTab.products => _ProductsTab(api: _api!),
              _ReportTab.customers => _CustomersTab(api: _api!),
              _ReportTab.expenses => _ExpensesTab(api: _api!),
              _ReportTab.profitAndLoss => _ProfitAndLossTab(api: _api!),
              _ReportTab.payments => _PaymentsTab(api: _api!),
              _ReportTab.staff => _StaffTab(api: _api!),
              _ReportTab.insights => _InsightsTab(api: _api!),
            },
          ),
        ],
      ),
    );
  }
}

// ---------------------------------------------------------------------------
// Shared building blocks
// ---------------------------------------------------------------------------

class _Kpi extends StatelessWidget {
  const _Kpi({required this.label, required this.value});

  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final surface = isDark ? ColorConstant.bgDark2 : ColorConstant.surface;
    final line = isDark ? ColorConstant.bgDark2 : ColorConstant.line;
    final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;
    final inkFaint = isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;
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
          Text(value, style: AppTheme.headlineSmall.copyWith(color: ink, fontSize: 18)),
        ],
      ),
    );
  }
}

class _KpiRow extends StatelessWidget {
  const _KpiRow(this.kpis);

  final List<_Kpi> kpis;

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        for (var i = 0; i < kpis.length; i++) ...[
          if (i > 0) const SizedBox(width: 10),
          Expanded(child: kpis[i]),
        ],
      ],
    );
  }
}

class _SectionTitle extends StatelessWidget {
  const _SectionTitle(this.text);

  final String text;

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;
    return Text(text, style: AppTheme.headlineSmall.copyWith(color: ink, fontSize: 15));
  }
}

class _Card extends StatelessWidget {
  const _Card({required this.child});

  final Widget child;

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final surface = isDark ? ColorConstant.bgDark2 : ColorConstant.surface;
    final line = isDark ? ColorConstant.bgDark2 : ColorConstant.line;
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: surface,
        border: Border.all(color: line),
        borderRadius: BorderRadius.circular(18),
      ),
      child: child,
    );
  }
}

class _RowLimitPicker extends StatelessWidget {
  const _RowLimitPicker({required this.value, required this.onChanged});

  final int value;
  final ValueChanged<int> onChanged;

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final inkFaint = isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;
    return Row(
      children: [
        Text(context.tr('bizReports.showRows'), style: TextStyle(fontSize: 12, color: inkFaint)),
        const SizedBox(width: 8),
        for (final n in const [10, 25, 100]) ...[
          ChoiceChip(
            label: Text('$n'),
            selected: value == n,
            onSelected: (_) => onChanged(n),
            visualDensity: VisualDensity.compact,
            labelStyle: TextStyle(
              fontSize: 11.5,
              fontWeight: FontWeight.w600,
              color: value == n ? ColorConstant.accent : inkFaint,
            ),
            selectedColor: ColorConstant.accentSoft,
          ),
          const SizedBox(width: 6),
        ],
      ],
    );
  }
}

class _TruncatedNotice extends StatelessWidget {
  const _TruncatedNotice({required this.total, required this.shown, required this.onDownload});

  final int total;
  final int shown;
  final VoidCallback onDownload;

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final inkFaint = isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;
    return Padding(
      padding: const EdgeInsets.only(top: 10),
      child: Row(
        children: [
          Expanded(
            child: Text(
              context
                  .tr('bizReports.truncatedNotice')
                  .replaceFirst('{shown}', '$shown')
                  .replaceFirst('{total}', '$total'),
              style: TextStyle(fontSize: 11.5, color: inkFaint),
            ),
          ),
          TextButton.icon(
            onPressed: onDownload,
            icon: const Icon(Icons.file_download_outlined, size: 16),
            label: Text(context.tr('reports.downloadReport')),
          ),
        ],
      ),
    );
  }
}

/// `CASH` / `WALLET_INSTAPAY` -> `Cash` / `Wallet Instapay`. The backend
/// returns raw enum values (`app.core.enums.PaymentMethod`); this is display
/// formatting only, not a translation - method names are brand/product terms
/// (Instapay, Vodafone Cash) that read the same in Arabic UI.
String _humanizePaymentMethod(String raw) => raw
    .split('_')
    .map((w) => w.isEmpty ? w : '${w[0]}${w.substring(1).toLowerCase()}')
    .join(' ');

Widget _loadFailed(BuildContext context, VoidCallback onRetry, {String? forbiddenMessage}) {
  final isDark = context.theme.brightness == Brightness.dark;
  final inkFaint = isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;
  return ListView(
    children: [
      const SizedBox(height: 60),
      Center(
        child: Column(
          children: [
            if (forbiddenMessage != null) ...[
              Icon(Icons.lock_outline_rounded, size: 34, color: inkFaint),
              const SizedBox(height: 10),
              Padding(
                padding: const EdgeInsets.symmetric(horizontal: 32),
                child: Text(forbiddenMessage, style: TextStyle(color: inkFaint), textAlign: TextAlign.center),
              ),
            ] else ...[
              Text(context.tr('bizReports.loadFailed'), style: TextStyle(color: inkFaint)),
              const SizedBox(height: 12),
              OutlinedButton(onPressed: onRetry, child: Text(context.tr('common.retry'))),
            ],
          ],
        ),
      ),
    ],
  );
}

/// Wraps a finance-report tab's FutureBuilder error branch: a 403 renders as
/// a locked state (owner-only), anything else as a normal retry-able error.
Widget financeAwareError(BuildContext context, Object? error, VoidCallback onRetry) {
  if (error is ApiException && error.isForbidden) {
    return _loadFailed(context, onRetry, forbiddenMessage: context.tr('bizReports.ownerOnly'));
  }
  return _loadFailed(context, onRetry);
}

// ---------------------------------------------------------------------------
// #1 Executive Overview
// ---------------------------------------------------------------------------

class _OverviewTab extends StatefulWidget {
  const _OverviewTab({required this.api});

  final BusinessReportApi api;

  @override
  State<_OverviewTab> createState() => _OverviewTabState();
}

class _OverviewTabState extends State<_OverviewTab> {
  Future<ExecutiveOverview>? _future;

  @override
  void initState() {
    super.initState();
    _future = widget.api.overview();
  }

  Future<void> _reload() {
    final future = widget.api.overview();
    setState(() => _future = future);
    return future;
  }

  @override
  Widget build(BuildContext context) {
    return RefreshIndicator(
      onRefresh: _reload,
      child: FutureBuilder<ExecutiveOverview>(
        future: _future,
        builder: (context, snapshot) {
          if (snapshot.connectionState == ConnectionState.waiting) {
            return const Center(child: CircularProgressIndicator());
          }
          if (snapshot.hasError) return _loadFailed(context, _reload);
          final o = snapshot.data!;
          return ListView(
            padding: const EdgeInsets.fromLTRB(16, 4, 16, 24),
            children: [
              _KpiRow([
                _Kpi(label: context.tr('bizReports.totalRevenue'), value: '${o.totalRevenue.toStringAsFixed(2)} ${o.currency}'),
                _Kpi(label: context.tr('bizReports.unitsSold'), value: '${o.unitsSold}'),
              ]),
              const SizedBox(height: 10),
              _KpiRow([
                _Kpi(label: context.tr('bizReports.onlineRevenue'), value: '${o.onlineRevenue.toStringAsFixed(2)} ${o.currency} · ${o.onlineOrderCount}'),
                _Kpi(label: context.tr('bizReports.posRevenue'), value: '${o.posRevenue.toStringAsFixed(2)} ${o.currency} · ${o.posOrderCount}'),
              ]),
              const SizedBox(height: 10),
              _KpiRow([
                _Kpi(label: context.tr('bizReports.stockValue'), value: '${o.stockValue.toStringAsFixed(2)} ${o.currency}'),
                _Kpi(label: context.tr('bizReports.outstandingPayables'), value: '${o.outstandingPayables.toStringAsFixed(2)} ${o.currency}'),
              ]),
              const SizedBox(height: 12),
              Text(o.stockValueBasis, style: TextStyle(fontSize: 11, color: ColorConstant.inkFaint, fontStyle: FontStyle.italic)),
            ],
          );
        },
      ),
    );
  }
}

// ---------------------------------------------------------------------------
// #6 Products performance + slow movers
// ---------------------------------------------------------------------------

class _ProductsTab extends StatefulWidget {
  const _ProductsTab({required this.api});

  final BusinessReportApi api;

  @override
  State<_ProductsTab> createState() => _ProductsTabState();
}

class _ProductsTabState extends State<_ProductsTab> {
  int _limit = 25;
  Future<(ProductPerformanceReport, SlowMoversReport)>? _future;

  @override
  void initState() {
    super.initState();
    _future = _load();
  }

  Future<(ProductPerformanceReport, SlowMoversReport)> _load() async {
    final perf = await widget.api.productsPerformance(limit: _limit);
    final slow = await widget.api.slowMovers(limit: _limit);
    return (perf, slow);
  }

  Future<void> _reload() {
    final future = _load();
    setState(() => _future = future);
    return future;
  }

  Future<void> _export() => showReportDownloadSheet(
        context,
        client: context.read<AuthState>().client,
        path: '/reports/export/products/performance',
        filenameStem: 'products-performance',
      );

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;
    final inkFaint = isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

    return RefreshIndicator(
      onRefresh: _reload,
      child: FutureBuilder<(ProductPerformanceReport, SlowMoversReport)>(
        future: _future,
        builder: (context, snapshot) {
          if (snapshot.connectionState == ConnectionState.waiting) {
            return const Center(child: CircularProgressIndicator());
          }
          if (snapshot.hasError) return _loadFailed(context, _reload);
          final (perf, slow) = snapshot.data!;
          final top = perf.items.take(8).toList();
          return ListView(
            padding: const EdgeInsets.fromLTRB(16, 4, 16, 24),
            children: [
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  _SectionTitle(context.tr('bizReports.productPerformance')),
                  IconButton(
                    onPressed: _export,
                    icon: Icon(Icons.file_download_outlined, size: 20, color: ink),
                    tooltip: context.tr('reports.downloadReport'),
                  ),
                ],
              ),
              const SizedBox(height: 4),
              _RowLimitPicker(value: _limit, onChanged: (n) {
                setState(() => _limit = n);
                _reload();
              }),
              const SizedBox(height: 12),
              if (top.isNotEmpty)
                _Card(
                  child: LabeledBarChart(
                    values: top.map((e) => e.revenue).toList(),
                    labels: top.map((e) => e.productName).toList(),
                    valueSuffix: ' ${perf.currency}',
                  ),
                ),
              const SizedBox(height: 12),
              for (final item in perf.items)
                Padding(
                  padding: const EdgeInsets.only(bottom: 8),
                  child: _Card(
                    child: Row(
                      children: [
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(item.productName,
                                  style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.w700, color: ink),
                                  maxLines: 1,
                                  overflow: TextOverflow.ellipsis),
                              const SizedBox(height: 2),
                              Text('${item.unitsSold} ${context.tr('reports.sold')} · ${context.tr('bizReports.grossProfit')}: ${item.grossProfit.toStringAsFixed(2)} ${perf.currency}',
                                  style: TextStyle(fontSize: 11.5, color: inkFaint)),
                            ],
                          ),
                        ),
                        Text('${item.revenue.toStringAsFixed(2)} ${perf.currency}',
                            style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.w700, color: ColorConstant.accent)),
                      ],
                    ),
                  ),
                ),
              if (perf.truncated)
                _TruncatedNotice(total: perf.total, shown: perf.items.length, onDownload: _export),
              const SizedBox(height: 22),
              _SectionTitle(context.tr('bizReports.slowMovers')),
              const SizedBox(height: 4),
              Text(context.tr('bizReports.slowMoversHint'), style: TextStyle(fontSize: 11.5, color: inkFaint)),
              const SizedBox(height: 12),
              if (slow.items.isEmpty)
                Text(context.tr('bizReports.noSlowMovers'), style: TextStyle(color: inkFaint))
              else
                for (final item in slow.items)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 8),
                    child: _Card(
                      child: Row(
                        children: [
                          Expanded(
                            child: Text(item.productName,
                                style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: ink),
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis),
                          ),
                          Text(item.stockQuantity.toStringAsFixed(0),
                              style: TextStyle(fontSize: 13, fontWeight: FontWeight.w700, color: inkFaint)),
                        ],
                      ),
                    ),
                  ),
            ],
          );
        },
      ),
    );
  }
}

// ---------------------------------------------------------------------------
// #7 Customers
// ---------------------------------------------------------------------------

class _CustomersTab extends StatefulWidget {
  const _CustomersTab({required this.api});

  final BusinessReportApi api;

  @override
  State<_CustomersTab> createState() => _CustomersTabState();
}

class _CustomersTabState extends State<_CustomersTab> {
  int _limit = 25;
  Future<CustomersReport>? _future;

  @override
  void initState() {
    super.initState();
    _future = widget.api.customers(limit: _limit);
  }

  Future<void> _reload() {
    final future = widget.api.customers(limit: _limit);
    setState(() => _future = future);
    return future;
  }

  Future<void> _export() => showReportDownloadSheet(
        context,
        client: context.read<AuthState>().client,
        path: '/reports/export/customers',
        filenameStem: 'customers',
      );

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;
    final inkFaint = isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

    return RefreshIndicator(
      onRefresh: _reload,
      child: FutureBuilder<CustomersReport>(
        future: _future,
        builder: (context, snapshot) {
          if (snapshot.connectionState == ConnectionState.waiting) {
            return const Center(child: CircularProgressIndicator());
          }
          if (snapshot.hasError) return _loadFailed(context, _reload);
          final r = snapshot.data!;
          return ListView(
            padding: const EdgeInsets.fromLTRB(16, 4, 16, 24),
            children: [
              _KpiRow([
                _Kpi(label: context.tr('bizReports.customersKpi'), value: '${r.customerCount}'),
                _Kpi(label: context.tr('bizReports.repeatRate'), value: '${(r.repeatPurchaseRate * 100).toStringAsFixed(1)}%'),
              ]),
              const SizedBox(height: 10),
              _KpiRow([
                _Kpi(label: context.tr('bizReports.newCustomers'), value: '${r.newCustomerCount}'),
                _Kpi(label: context.tr('bizReports.returningCustomers'), value: '${r.returningCustomerCount}'),
              ]),
              const SizedBox(height: 10),
              _KpiRow([
                _Kpi(label: context.tr('bizReports.avgOrderValue'), value: '${r.averageOrderValue.toStringAsFixed(2)} ${r.currency}'),
                _Kpi(label: context.tr('bizReports.ordersKpi2'), value: '${r.orderCount}'),
              ]),
              const SizedBox(height: 22),
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  _SectionTitle(context.tr('bizReports.topCustomers')),
                  IconButton(
                    onPressed: _export,
                    icon: Icon(Icons.file_download_outlined, size: 20, color: ink),
                    tooltip: context.tr('reports.downloadReport'),
                  ),
                ],
              ),
              const SizedBox(height: 4),
              _RowLimitPicker(value: _limit, onChanged: (n) {
                setState(() => _limit = n);
                _reload();
              }),
              const SizedBox(height: 12),
              for (final c in r.topCustomers)
                Padding(
                  padding: const EdgeInsets.only(bottom: 8),
                  child: _Card(
                    child: Row(
                      children: [
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(c.customerName,
                                  style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.w700, color: ink),
                                  maxLines: 1,
                                  overflow: TextOverflow.ellipsis),
                              Text('${c.orderCount} ${context.tr('bizReports.ordersKpi2').toLowerCase()}',
                                  style: TextStyle(fontSize: 11.5, color: inkFaint)),
                            ],
                          ),
                        ),
                        Text('${c.revenue.toStringAsFixed(2)} ${r.currency}',
                            style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.w700, color: ColorConstant.accent)),
                      ],
                    ),
                  ),
                ),
              const SizedBox(height: 12),
              Text(context.tr('bizReports.noReceivablesNote'),
                  style: TextStyle(fontSize: 11, color: inkFaint, fontStyle: FontStyle.italic)),
            ],
          );
        },
      ),
    );
  }
}

// ---------------------------------------------------------------------------
// #8 Expenses (report + CRUD)
// ---------------------------------------------------------------------------

class _ExpensesTab extends StatefulWidget {
  const _ExpensesTab({required this.api});

  final BusinessReportApi api;

  @override
  State<_ExpensesTab> createState() => _ExpensesTabState();
}

class _ExpensesTabState extends State<_ExpensesTab> {
  int _limit = 25;
  Future<ExpensesReport>? _future;

  @override
  void initState() {
    super.initState();
    _future = widget.api.expenses(limit: _limit);
  }

  Future<void> _reload() {
    final future = widget.api.expenses(limit: _limit);
    setState(() => _future = future);
    return future;
  }

  Future<void> _export() => showReportDownloadSheet(
        context,
        client: context.read<AuthState>().client,
        path: '/expenses/export',
        filenameStem: 'expenses',
      );

  Future<void> _addExpense() async {
    final addedMsg = context.trOnce('bizReports.expenseAdded');
    final saved = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (_) => _AddExpenseSheet(api: widget.api),
    );
    if (saved == true) {
      Fluttertoast.showToast(msg: addedMsg);
      if (!mounted) return;
      await _reload();
    }
  }

  Future<void> _deleteExpense(ExpenseEntry expense) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(context.tr('bizReports.deleteExpenseTitle')),
        content: Text(context.tr('bizReports.deleteExpenseBody')),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: Text(context.tr('common.cancel'))),
          FilledButton(
            style: FilledButton.styleFrom(backgroundColor: Colors.redAccent),
            onPressed: () => Navigator.pop(ctx, true),
            child: Text(context.tr('common.delete')),
          ),
        ],
      ),
    );
    if (confirmed != true) return;
    try {
      await widget.api.deleteExpense(expense.id);
      if (!mounted) return;
      Fluttertoast.showToast(msg: context.trOnce('bizReports.expenseDeleted'));
      await _reload();
    } on ApiException catch (e) {
      Fluttertoast.showToast(msg: e.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;
    final inkFaint = isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

    return Stack(
      children: [
        RefreshIndicator(
          onRefresh: _reload,
          child: FutureBuilder<ExpensesReport>(
            future: _future,
            builder: (context, snapshot) {
              if (snapshot.connectionState == ConnectionState.waiting) {
                return const Center(child: CircularProgressIndicator());
              }
              if (snapshot.hasError) return financeAwareError(context, snapshot.error, _reload);
              final r = snapshot.data!;
              return ListView(
                padding: const EdgeInsets.fromLTRB(16, 4, 16, 96),
                children: [
                  _KpiRow([
                    _Kpi(label: context.tr('bizReports.totalExpenses'), value: '${r.totalAmount.toStringAsFixed(2)} ${r.currency}'),
                    _Kpi(label: context.tr('bizReports.expenseCount'), value: '${r.expenseCount}'),
                  ]),
                  const SizedBox(height: 22),
                  if (r.byCategory.isNotEmpty) ...[
                    _SectionTitle(context.tr('bizReports.byCategory')),
                    const SizedBox(height: 12),
                    _Card(
                      child: LabeledBarChart(
                        values: r.byCategory.map((e) => e.totalAmount).toList(),
                        labels: r.byCategory.map((e) => e.category).toList(),
                      ),
                    ),
                    const SizedBox(height: 22),
                  ],
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      _SectionTitle(context.tr('bizReports.expenseLedger')),
                      IconButton(
                        onPressed: _export,
                        icon: Icon(Icons.file_download_outlined, size: 20, color: ink),
                        tooltip: context.tr('reports.downloadReport'),
                      ),
                    ],
                  ),
                  const SizedBox(height: 4),
                  _RowLimitPicker(value: _limit, onChanged: (n) {
                    setState(() => _limit = n);
                    _reload();
                  }),
                  const SizedBox(height: 12),
                  if (r.items.isEmpty)
                    Text(context.tr('bizReports.noExpenses'), style: TextStyle(color: inkFaint))
                  else
                    for (final e in r.items)
                      Padding(
                        padding: const EdgeInsets.only(bottom: 8),
                        child: Dismissible(
                          key: ValueKey(e.id),
                          direction: DismissDirection.endToStart,
                          background: Container(
                            alignment: Alignment.centerRight,
                            padding: const EdgeInsets.only(right: 18),
                            decoration: BoxDecoration(color: Colors.redAccent.withValues(alpha: 0.15), borderRadius: BorderRadius.circular(18)),
                            child: const Icon(Icons.delete_outline, color: Colors.redAccent),
                          ),
                          confirmDismiss: (_) async {
                            await _deleteExpense(e);
                            return false;
                          },
                          child: _Card(
                            child: Row(
                              children: [
                                Expanded(
                                  child: Column(
                                    crossAxisAlignment: CrossAxisAlignment.start,
                                    children: [
                                      Text(e.category, style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.w700, color: ink)),
                                      if (e.description != null && e.description!.isNotEmpty)
                                        Text(e.description!, style: TextStyle(fontSize: 11.5, color: inkFaint), maxLines: 1, overflow: TextOverflow.ellipsis),
                                    ],
                                  ),
                                ),
                                Text('${e.amount.toStringAsFixed(2)} ${e.currency}',
                                    style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.w700, color: ink)),
                              ],
                            ),
                          ),
                        ),
                      ),
                  if (r.truncated) _TruncatedNotice(total: r.total, shown: r.items.length, onDownload: _export),
                ],
              );
            },
          ),
        ),
        Positioned(
          right: 16,
          bottom: 16,
          child: FloatingActionButton.extended(
            onPressed: _addExpense,
            backgroundColor: ColorConstant.accent,
            icon: const Icon(Icons.add, color: Colors.white, size: 18),
            label: Text(context.tr('bizReports.addExpense'), style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w700)),
          ),
        ),
      ],
    );
  }
}

class _AddExpenseSheet extends StatefulWidget {
  const _AddExpenseSheet({required this.api});

  final BusinessReportApi api;

  @override
  State<_AddExpenseSheet> createState() => _AddExpenseSheetState();
}

class _AddExpenseSheetState extends State<_AddExpenseSheet> {
  final _formKey = GlobalKey<FormState>();
  final _categoryCtrl = TextEditingController();
  final _descriptionCtrl = TextEditingController();
  final _amountCtrl = TextEditingController();
  DateTime _date = DateTime.now();
  bool _isRecurring = false;
  bool _submitting = false;

  @override
  void dispose() {
    _categoryCtrl.dispose();
    _descriptionCtrl.dispose();
    _amountCtrl.dispose();
    super.dispose();
  }

  Future<void> _pickDate() async {
    final picked = await showDatePicker(
      context: context,
      initialDate: _date,
      firstDate: DateTime(DateTime.now().year - 3),
      lastDate: DateTime.now(),
    );
    if (picked != null) setState(() => _date = picked);
  }

  Future<void> _submit() async {
    if (!_formKey.currentState!.validate()) return;
    setState(() => _submitting = true);
    try {
      await widget.api.createExpense(
        category: _categoryCtrl.text.trim(),
        description: _descriptionCtrl.text.trim(),
        amount: double.parse(_amountCtrl.text.trim()),
        expenseDate: _date,
        isRecurring: _isRecurring,
      );
      if (!mounted) return;
      Navigator.pop(context, true);
    } on ApiException catch (e) {
      Fluttertoast.showToast(msg: e.message);
    } catch (_) {
      Fluttertoast.showToast(msg: context.trOnce('bizReports.expenseSaveFailed'));
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final inkFaint = isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.of(context).viewInsets.bottom),
      child: Container(
        constraints: BoxConstraints(maxHeight: MediaQuery.of(context).size.height * 0.9),
        decoration: BoxDecoration(
          color: context.theme.scaffoldBackgroundColor,
          borderRadius: const BorderRadius.vertical(top: Radius.circular(24)),
        ),
        padding: const EdgeInsets.fromLTRB(20, 18, 20, 24),
        child: SingleChildScrollView(
          child: Form(
            key: _formKey,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(context.tr('bizReports.addExpense'), style: context.headlineSmall),
                const SizedBox(height: 16),
                TextFormField(
                  controller: _categoryCtrl,
                  decoration: InputDecoration(labelText: context.tr('bizReports.category')),
                  validator: (v) => (v == null || v.trim().isEmpty) ? context.trOnce('auth.fieldRequired') : null,
                ),
                const SizedBox(height: 12),
                TextFormField(
                  controller: _descriptionCtrl,
                  decoration: InputDecoration(labelText: context.tr('bizReports.descriptionOptional')),
                ),
                const SizedBox(height: 12),
                TextFormField(
                  controller: _amountCtrl,
                  keyboardType: const TextInputType.numberWithOptions(decimal: true),
                  inputFormatters: [FilteringTextInputFormatter.allow(RegExp(r'[0-9.]'))],
                  decoration: InputDecoration(labelText: context.tr('bizReports.amount')),
                  validator: (v) {
                    final n = double.tryParse((v ?? '').trim());
                    if (n == null || n <= 0) return context.trOnce('hr.invalidAmount');
                    return null;
                  },
                ),
                const SizedBox(height: 12),
                InkWell(
                  onTap: _pickDate,
                  child: InputDecorator(
                    decoration: InputDecoration(labelText: context.tr('bizReports.expenseDate')),
                    child: Text('${_date.year}-${_date.month.toString().padLeft(2, '0')}-${_date.day.toString().padLeft(2, '0')}'),
                  ),
                ),
                const SizedBox(height: 4),
                CheckboxListTile(
                  value: _isRecurring,
                  onChanged: (v) => setState(() => _isRecurring = v ?? false),
                  controlAffinity: ListTileControlAffinity.leading,
                  contentPadding: EdgeInsets.zero,
                  dense: true,
                  activeColor: ColorConstant.accent,
                  title: Text(context.tr('bizReports.isRecurring'), style: TextStyle(fontSize: 13, color: inkFaint)),
                ),
                const SizedBox(height: 12),
                SizedBox(
                  width: double.infinity,
                  child: FilledButton(
                    onPressed: _submitting ? null : _submit,
                    style: FilledButton.styleFrom(backgroundColor: ColorConstant.accent, padding: const EdgeInsets.symmetric(vertical: 14)),
                    child: _submitting
                        ? const SizedBox(height: 18, width: 18, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
                        : Text(context.tr('common.save'), style: const TextStyle(fontWeight: FontWeight.w700, color: Colors.white)),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

// ---------------------------------------------------------------------------
// #9 Profit & Loss
// ---------------------------------------------------------------------------

class _ProfitAndLossTab extends StatefulWidget {
  const _ProfitAndLossTab({required this.api});

  final BusinessReportApi api;

  @override
  State<_ProfitAndLossTab> createState() => _ProfitAndLossTabState();
}

class _ProfitAndLossTabState extends State<_ProfitAndLossTab> {
  Future<ProfitAndLoss>? _future;

  @override
  void initState() {
    super.initState();
    _future = widget.api.profitAndLoss();
  }

  Future<void> _reload() {
    final future = widget.api.profitAndLoss();
    setState(() => _future = future);
    return future;
  }

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;
    final inkFaint = isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

    return RefreshIndicator(
      onRefresh: _reload,
      child: FutureBuilder<ProfitAndLoss>(
        future: _future,
        builder: (context, snapshot) {
          if (snapshot.connectionState == ConnectionState.waiting) {
            return const Center(child: CircularProgressIndicator());
          }
          if (snapshot.hasError) return financeAwareError(context, snapshot.error, _reload);
          final p = snapshot.data!;
          Widget row(String label, String value, {bool bold = false, Color? color}) => Padding(
                padding: const EdgeInsets.symmetric(vertical: 8),
                child: Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    Text(label, style: TextStyle(fontSize: 13.5, fontWeight: bold ? FontWeight.w800 : FontWeight.w600, color: ink)),
                    Text(value, style: TextStyle(fontSize: 13.5, fontWeight: bold ? FontWeight.w800 : FontWeight.w600, color: color ?? ink)),
                  ],
                ),
              );
          return ListView(
            padding: const EdgeInsets.fromLTRB(16, 4, 16, 24),
            children: [
              _Card(
                child: Column(
                  children: [
                    row(context.tr('bizReports.plRevenue'), '${p.revenue.toStringAsFixed(2)} ${p.currency}'),
                    row(context.tr('bizReports.plCogs'), '-${p.cogs.toStringAsFixed(2)} ${p.currency}'),
                    const Divider(),
                    row(context.tr('bizReports.plGrossProfit'),
                        '${p.grossProfit.toStringAsFixed(2)} ${p.currency}${p.grossMargin != null ? ' (${(p.grossMargin! * 100).toStringAsFixed(1)}%)' : ''}',
                        bold: true),
                    row(context.tr('bizReports.plExpenses'), '-${p.expensesTotal.toStringAsFixed(2)} ${p.currency}'),
                    const Divider(),
                    row(context.tr('bizReports.plNetProfit'), '${p.netProfit.toStringAsFixed(2)} ${p.currency}',
                        bold: true, color: p.netProfit >= 0 ? ColorConstant.good : Colors.redAccent),
                  ],
                ),
              ),
              const SizedBox(height: 16),
              if (p.linesMissingCost > 0)
                Text(
                  context
                      .tr('bizReports.plMissingCostNote')
                      .replaceFirst('{missing}', '${p.linesMissingCost}')
                      .replaceFirst('{total}', '${p.totalLines}'),
                  style: TextStyle(fontSize: 11.5, color: inkFaint, fontStyle: FontStyle.italic),
                ),
            ],
          );
        },
      ),
    );
  }
}

// ---------------------------------------------------------------------------
// #10 Payments
// ---------------------------------------------------------------------------

class _PaymentsTab extends StatefulWidget {
  const _PaymentsTab({required this.api});

  final BusinessReportApi api;

  @override
  State<_PaymentsTab> createState() => _PaymentsTabState();
}

class _PaymentsTabState extends State<_PaymentsTab> {
  Future<PaymentsReport>? _future;

  @override
  void initState() {
    super.initState();
    _future = widget.api.payments();
  }

  Future<void> _reload() {
    final future = widget.api.payments();
    setState(() => _future = future);
    return future;
  }

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;
    final inkFaint = isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

    return RefreshIndicator(
      onRefresh: _reload,
      child: FutureBuilder<PaymentsReport>(
        future: _future,
        builder: (context, snapshot) {
          if (snapshot.connectionState == ConnectionState.waiting) {
            return const Center(child: CircularProgressIndicator());
          }
          if (snapshot.hasError) return financeAwareError(context, snapshot.error, _reload);
          final r = snapshot.data!;
          return ListView(
            padding: const EdgeInsets.fromLTRB(16, 4, 16, 24),
            children: [
              _KpiRow([
                _Kpi(label: context.tr('bizReports.paidToSuppliers'), value: '${r.payablesAmountPaid.toStringAsFixed(2)} ${r.currency}'),
                _Kpi(label: context.tr('bizReports.outstandingPayables'), value: '${r.outstandingPayables.toStringAsFixed(2)} ${r.currency}'),
              ]),
              const SizedBox(height: 22),
              _SectionTitle(context.tr('bizReports.posCollections')),
              const SizedBox(height: 12),
              if (r.posCollectionsByMethod.isEmpty)
                Text(context.tr('bizReports.noCollections'), style: TextStyle(color: inkFaint))
              else
                for (final e in r.posCollectionsByMethod)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 8),
                    child: _Card(
                      child: Row(
                        children: [
                          Expanded(
                            child: Text(_humanizePaymentMethod(e.paymentMethod), style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.w700, color: ink)),
                          ),
                          Text('${e.orderCount} · ${e.amount.toStringAsFixed(2)} ${r.currency}',
                              style: TextStyle(fontSize: 12.5, color: inkFaint)),
                        ],
                      ),
                    ),
                  ),
              const SizedBox(height: 16),
              Text(context.tr('bizReports.noReceivablesNote'),
                  style: TextStyle(fontSize: 11, color: inkFaint, fontStyle: FontStyle.italic)),
            ],
          );
        },
      ),
    );
  }
}

// ---------------------------------------------------------------------------
// #11 Staff
// ---------------------------------------------------------------------------

class _StaffTab extends StatefulWidget {
  const _StaffTab({required this.api});

  final BusinessReportApi api;

  @override
  State<_StaffTab> createState() => _StaffTabState();
}

class _StaffTabState extends State<_StaffTab> {
  Future<StaffReport>? _future;

  @override
  void initState() {
    super.initState();
    _future = widget.api.staff();
  }

  Future<void> _reload() {
    final future = widget.api.staff();
    setState(() => _future = future);
    return future;
  }

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;
    final inkFaint = isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

    return RefreshIndicator(
      onRefresh: _reload,
      child: FutureBuilder<StaffReport>(
        future: _future,
        builder: (context, snapshot) {
          if (snapshot.connectionState == ConnectionState.waiting) {
            return const Center(child: CircularProgressIndicator());
          }
          if (snapshot.hasError) return _loadFailed(context, _reload);
          final r = snapshot.data!;
          return ListView(
            padding: const EdgeInsets.fromLTRB(16, 4, 16, 24),
            children: [
              if (r.entries.isEmpty)
                Text(context.tr('bizReports.noStaffSales'), style: TextStyle(color: inkFaint))
              else
                for (final e in r.entries)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 8),
                    child: _Card(
                      child: Row(
                        children: [
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(e.email, style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.w700, color: ink), maxLines: 1, overflow: TextOverflow.ellipsis),
                                Text('${e.orderCount} ${context.tr('bizReports.ordersKpi2').toLowerCase()}', style: TextStyle(fontSize: 11.5, color: inkFaint)),
                              ],
                            ),
                          ),
                          Text('${e.salesTotal.toStringAsFixed(2)} ${r.currency}',
                              style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.w700, color: ColorConstant.accent)),
                        ],
                      ),
                    ),
                  ),
              const SizedBox(height: 12),
              Text(context.tr('bizReports.staffAttributionNote'),
                  style: TextStyle(fontSize: 11, color: inkFaint, fontStyle: FontStyle.italic)),
            ],
          );
        },
      ),
    );
  }
}

// ---------------------------------------------------------------------------
// #13 AI Business Insights
// ---------------------------------------------------------------------------

class _InsightsTab extends StatefulWidget {
  const _InsightsTab({required this.api});

  final BusinessReportApi api;

  @override
  State<_InsightsTab> createState() => _InsightsTabState();
}

class _InsightsTabState extends State<_InsightsTab> {
  Future<BusinessInsightsReport>? _future;

  @override
  void initState() {
    super.initState();
    _future = widget.api.insights();
  }

  Future<void> _reload() {
    final future = widget.api.insights();
    setState(() => _future = future);
    return future;
  }

  IconData _iconFor(String kind) => switch (kind) {
        'inventory_risk' => Icons.warning_amber_rounded,
        'supplier_cost_increase' => Icons.trending_up_rounded,
        'overdue_payable' => Icons.schedule_rounded,
        _ => Icons.info_outline_rounded,
      };

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;
    final inkFaint = isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

    return RefreshIndicator(
      onRefresh: _reload,
      child: FutureBuilder<BusinessInsightsReport>(
        future: _future,
        builder: (context, snapshot) {
          if (snapshot.connectionState == ConnectionState.waiting) {
            return const Center(child: CircularProgressIndicator());
          }
          if (snapshot.hasError) return _loadFailed(context, _reload);
          final insights = snapshot.data!.insights;
          if (insights.isEmpty) {
            return ListView(
              children: [
                const SizedBox(height: 60),
                Center(
                  child: Column(
                    children: [
                      Icon(Icons.check_circle_outline_rounded, size: 40, color: ColorConstant.good),
                      const SizedBox(height: 12),
                      Text(context.tr('bizReports.noInsights'), style: TextStyle(color: inkFaint), textAlign: TextAlign.center),
                    ],
                  ),
                ),
              ],
            );
          }
          return ListView(
            padding: const EdgeInsets.fromLTRB(16, 4, 16, 24),
            children: [
              for (final insight in insights)
                Padding(
                  padding: const EdgeInsets.only(bottom: 10),
                  child: Container(
                    padding: const EdgeInsets.all(14),
                    decoration: BoxDecoration(
                      color: ColorConstant.accentSoft.withValues(alpha: 0.35),
                      border: Border(left: BorderSide(color: ColorConstant.accent, width: 4)),
                      borderRadius: BorderRadius.circular(12),
                    ),
                    child: Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Icon(_iconFor(insight.kind), size: 20, color: ColorConstant.accent),
                        const SizedBox(width: 12),
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(insight.title, style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.w700, color: ink)),
                              const SizedBox(height: 4),
                              Text(insight.detail, style: TextStyle(fontSize: 12.5, color: ink, height: 1.4)),
                              const SizedBox(height: 6),
                              Text(insight.dateRangeNote, style: TextStyle(fontSize: 10.5, color: inkFaint)),
                            ],
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
            ],
          );
        },
      ),
    );
  }
}
