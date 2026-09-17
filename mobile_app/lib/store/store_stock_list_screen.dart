import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/api/inventory_report_api.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/components/custom_appbar.dart';
import 'package:mr_sales/components/report_export_sheet.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/l10n/app_strings.dart';
import 'package:mr_sales/state/auth_state.dart';

/// The report behind tapping an inventory dashboard tile (Enhance.txt item
/// 5): every product matching one stock filter — in stock, low stock, or out
/// of stock — a plain SQL filter, no stock value shown.
class StoreStockListScreen extends StatefulWidget {
  const StoreStockListScreen({super.key, required this.filter});

  final StockFilter filter;

  @override
  State<StoreStockListScreen> createState() => _StoreStockListScreenState();
}

class _StoreStockListScreenState extends State<StoreStockListScreen> {
  InventoryReportApi? _api;
  Future<ProductStockList>? _future;

  String _title(BuildContext context) => switch (widget.filter) {
        StockFilter.inStock => context.tr('inventory.unitsInStock'),
        StockFilter.lowStock => context.tr('inventory.lowStock'),
        StockFilter.outOfStock => context.tr('inventory.outOfStock'),
      };

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _api ??= InventoryReportApi(context.read<AuthState>().client);
    _future ??= _api!.stockByFilter(widget.filter, limit: 200);
  }

  Future<void> _reload() {
    final future = _api!.stockByFilter(widget.filter, limit: 200);
    setState(() => _future = future);
    return future;
  }

  Future<void> _export() => showReportDownloadSheet(
        context,
        client: context.read<AuthState>().client,
        path: '/reports/export/inventory/stock',
        filenameStem: 'inventory-${widget.filter.value.toLowerCase()}',
        query: {'stock_filter': widget.filter.value},
      );

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final surface = isDark ? ColorConstant.bgDark2 : ColorConstant.surface;
    final line = isDark ? ColorConstant.bgDark2 : ColorConstant.line;
    final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;
    final inkFaint = isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

    return Scaffold(
      appBar: CustomAppBar(
        title: _title(context),
        actions: [
          IconButton(
            onPressed: _export,
            icon: Icon(Icons.file_download_outlined, size: 20, color: ink),
            tooltip: context.tr('reports.downloadReport'),
          ),
        ],
      ),
      body: RefreshIndicator(
        onRefresh: _reload,
        child: FutureBuilder<ProductStockList>(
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
                        Text(context.tr('inventory.loadFailed'), style: TextStyle(color: inkFaint)),
                        const SizedBox(height: 12),
                        OutlinedButton(onPressed: _reload, child: Text(context.tr('common.retry'))),
                      ],
                    ),
                  ),
                ],
              );
            }
            final list = snapshot.data!;
            if (list.items.isEmpty) {
              return ListView(
                children: [
                  const SizedBox(height: 60),
                  Center(
                    child: Text(context.tr('inventory.noProductsInFilter'),
                        style: TextStyle(color: inkFaint), textAlign: TextAlign.center),
                  ),
                ],
              );
            }
            return ListView(
              padding: const EdgeInsets.fromLTRB(20, 16, 20, 24),
              children: [
                Text(
                  context.tr('inventory.productCount').replaceFirst('{n}', '${list.total}'),
                  style: TextStyle(fontSize: 12.5, color: inkFaint),
                ),
                const SizedBox(height: 12),
                for (final entry in list.items)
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
                                Text(entry.productName,
                                    style: TextStyle(
                                        fontSize: 13.5, fontWeight: FontWeight.w700, color: ink),
                                    maxLines: 1,
                                    overflow: TextOverflow.ellipsis),
                                if (entry.sku != null && entry.sku!.isNotEmpty) ...[
                                  const SizedBox(height: 2),
                                  Text('SKU ${entry.sku}',
                                      style: TextStyle(fontSize: 11.5, color: inkFaint)),
                                ],
                              ],
                            ),
                          ),
                          Text(
                            entry.stockQuantity.toStringAsFixed(0),
                            style: TextStyle(
                                fontSize: 15,
                                fontWeight: FontWeight.w700,
                                color: entry.isOutOfStock ? ColorConstant.accent : ink),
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
}
