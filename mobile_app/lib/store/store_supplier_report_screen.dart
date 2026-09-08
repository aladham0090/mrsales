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

String _paymentStatusLabel(String status) {
  switch (status) {
    case 'UNPAID':
      return 'Unpaid';
    case 'PARTIALLY_PAID':
      return 'Partially paid';
    case 'PAID':
      return 'Paid';
    case 'OVERDUE':
      return 'Overdue';
    default:
      return status;
  }
}

/// Supplier report: what the store spends per supplier and what it still owes,
/// soonest due date first. Cancelled purchase orders are excluded - they never
/// represented real spend.
class StoreSupplierReportScreen extends StatefulWidget {
  const StoreSupplierReportScreen({super.key});

  @override
  State<StoreSupplierReportScreen> createState() =>
      _StoreSupplierReportScreenState();
}

class _StoreSupplierReportScreenState extends State<StoreSupplierReportScreen> {
  InventoryReportApi? _api;
  Future<SupplierSpend>? _future;
  bool _exporting = false;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _api ??= InventoryReportApi(context.read<AuthState>().client);
    _future ??= _api!.supplierSpend();
  }

  Future<void> _reload() {
    final future = _api!.supplierSpend();
    setState(() {
      _future = future;
    });
    return future;
  }

  Future<void> _export() async {
    setState(() => _exporting = true);
    try {
      openUrlInNewTab(await _api!.exportPurchaseOrdersCsvUrl());
    } catch (e) {
      Fluttertoast.showToast(msg: "Couldn't export purchase orders.");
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
        title: context.tr('suppliers.report'),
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
        child: FutureBuilder<SupplierSpend>(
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
                        Text(context.tr('suppliers.loadFailed'),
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
            final spend = snapshot.data!;
            final currency = spend.currency;
            return ListView(
              padding: const EdgeInsets.fromLTRB(20, 16, 20, 24),
              children: [
                Row(
                  children: [
                    Expanded(
                      child: _KpiCard(
                        label: 'Total spend',
                        value:
                            '${spend.totalCost.toStringAsFixed(2)} $currency',
                        surface: surface,
                        line: line,
                        ink: ink,
                        inkFaint: inkFaint,
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: _KpiCard(
                        label: 'Still owed',
                        value:
                            '${spend.remainingAmount.toStringAsFixed(2)} $currency',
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
                        label: 'Paid',
                        value:
                            '${spend.amountPaid.toStringAsFixed(2)} $currency',
                        surface: surface,
                        line: line,
                        ink: ink,
                        inkFaint: inkFaint,
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: _KpiCard(
                        label: 'Purchase orders',
                        value: '${spend.purchaseOrderCount}',
                        surface: surface,
                        line: line,
                        ink: ink,
                        inkFaint: inkFaint,
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 22),
                Text('Spend by supplier',
                    style:
                        AppTheme.headlineSmall.copyWith(color: ink, fontSize: 16)),
                const SizedBox(height: 12),
                if (spend.bySupplier.isEmpty)
                  Text(context.tr('suppliers.none'), style: TextStyle(color: inkFaint))
                else
                  for (final entry in spend.bySupplier)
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
                                  Text(entry.supplierName,
                                      style: TextStyle(
                                          fontSize: 13.5,
                                          fontWeight: FontWeight.w700,
                                          color: ink),
                                      maxLines: 1,
                                      overflow: TextOverflow.ellipsis),
                                  const SizedBox(height: 2),
                                  Text(
                                    '${entry.purchaseOrderCount} orders · '
                                    '${entry.remainingAmount.toStringAsFixed(2)} $currency owed',
                                    style:
                                        TextStyle(fontSize: 12, color: inkFaint),
                                  ),
                                ],
                              ),
                            ),
                            Text(
                              '${entry.totalCost.toStringAsFixed(2)} $currency',
                              style: TextStyle(
                                  fontSize: 13.5,
                                  fontWeight: FontWeight.w700,
                                  color: ColorConstant.accent),
                            ),
                          ],
                        ),
                      ),
                    ),
                const SizedBox(height: 22),
                Text('Outstanding payments',
                    style:
                        AppTheme.headlineSmall.copyWith(color: ink, fontSize: 16)),
                const SizedBox(height: 12),
                if (spend.outstanding.isEmpty)
                  Text('Nothing outstanding.', style: TextStyle(color: inkFaint))
                else
                  for (final po in spend.outstanding)
                    Padding(
                      padding: const EdgeInsets.only(bottom: 10),
                      child: Container(
                        padding: const EdgeInsets.all(14),
                        decoration: BoxDecoration(
                          color: surface,
                          border: Border.all(
                              color: po.isOverdue ? ColorConstant.accent : line),
                          borderRadius: BorderRadius.circular(18),
                        ),
                        child: Row(
                          children: [
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text('${po.poNumber} · ${po.supplierName}',
                                      style: TextStyle(
                                          fontSize: 13.5,
                                          fontWeight: FontWeight.w700,
                                          color: ink),
                                      maxLines: 1,
                                      overflow: TextOverflow.ellipsis),
                                  const SizedBox(height: 2),
                                  Text(
                                    _dueLabel(po),
                                    style: TextStyle(
                                        fontSize: 12,
                                        color: po.isOverdue
                                            ? ColorConstant.accent
                                            : inkFaint),
                                  ),
                                ],
                              ),
                            ),
                            Text(
                              '${po.remainingAmount.toStringAsFixed(2)} $currency',
                              style: TextStyle(
                                  fontSize: 13.5,
                                  fontWeight: FontWeight.w700,
                                  color: po.isOverdue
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

  static String _dueLabel(OutstandingPurchaseOrder po) {
    final status = _paymentStatusLabel(po.paymentStatus);
    if (po.dueDate == null) return '$status · no due date';
    final due = po.dueDate!;
    final formatted =
        '${due.year}-${due.month.toString().padLeft(2, '0')}-${due.day.toString().padLeft(2, '0')}';
    return '$status · due $formatted';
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
