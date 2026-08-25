import 'package:flutter/material.dart';
import 'package:fluttertoast/fluttertoast.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/api/api_exception.dart';
import 'package:mr_sales/api/purchase_order_api.dart';
import 'package:mr_sales/api/store_product_api.dart';
import 'package:mr_sales/api/supplier_api.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/components/custom_appbar.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/state/auth_state.dart';
import 'package:mr_sales/store/import_result_sheet.dart';
import 'package:mr_sales/theme.dart';

String purchaseOrderStatusLabel(String status) => switch (status) {
  'DRAFT' => 'Draft',
  'SENT' => 'Sent',
  'PARTIALLY_RECEIVED' => 'Partly received',
  'RECEIVED' => 'Received',
  'CANCELLED' => 'Cancelled',
  _ => status,
};

Color purchaseOrderStatusColor(String status) => switch (status) {
  'DRAFT' => ColorConstant.inkFaint,
  'SENT' => const Color(0xff3f7fb8),
  'PARTIALLY_RECEIVED' => ColorConstant.accent,
  'RECEIVED' => ColorConstant.good,
  'CANCELLED' => const Color(0xffa33b3b),
  _ => ColorConstant.inkFaint,
};

String paymentStatusLabel(String status) => switch (status) {
  'UNPAID' => 'Unpaid',
  'PARTIALLY_PAID' => 'Partly paid',
  'PAID' => 'Paid',
  'OVERDUE' => 'Overdue',
  _ => status,
};

Color paymentStatusColor(String status) => switch (status) {
  'UNPAID' => ColorConstant.inkFaint,
  'PARTIALLY_PAID' => ColorConstant.accent,
  'PAID' => ColorConstant.good,
  'OVERDUE' => const Color(0xffa33b3b),
  _ => ColorConstant.inkFaint,
};

String formatDate(DateTime? date) {
  if (date == null) return '-';
  return '${date.year}-${date.month.toString().padLeft(2, '0')}-'
      '${date.day.toString().padLeft(2, '0')}';
}

/// Trims a trailing ".000" so quantities read as "100" not "100.000", while
/// still showing real fractional quantities (kg, litres) accurately.
String formatQuantity(double value) {
  final text = value.toStringAsFixed(3);
  if (!text.contains('.')) return text;
  return text.replaceFirst(RegExp(r'\.?0+$'), '');
}

/// Purchase orders: the store's own orders TO its suppliers, with the money
/// lifecycle (total, paid, remaining, due date) and the receiving workflow
/// that is the only way stock goes up.
class StorePurchaseOrdersScreen extends StatefulWidget {
  const StorePurchaseOrdersScreen({super.key});

  @override
  State<StorePurchaseOrdersScreen> createState() =>
      _StorePurchaseOrdersScreenState();
}

class _StorePurchaseOrdersScreenState extends State<StorePurchaseOrdersScreen> {
  PurchaseOrderApi? _api;
  SupplierApi? _supplierApi;
  StoreProductApi? _productApi;
  Future<List<PurchaseOrder>>? _future;

  /// Supplier names are not on the PO payload (it carries `supplier_id` only),
  /// so they are resolved once here and shared by the list and detail views.
  Map<String, String> _supplierNames = const {};

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final client = context.read<AuthState>().client;
    _api ??= PurchaseOrderApi(client);
    _supplierApi ??= SupplierApi(client);
    _productApi ??= StoreProductApi(client);
    _future ??= _load();
  }

  Future<List<PurchaseOrder>> _load() async {
    final results = await Future.wait([
      _api!.list(),
      _supplierApi!.list().catchError((_) => <Supplier>[]),
    ]);
    final orders = results[0] as List<PurchaseOrder>;
    final suppliers = results[1] as List<Supplier>;
    if (mounted) {
      setState(() {
        _supplierNames = {for (final s in suppliers) s.id: s.name};
      });
    }
    return orders;
  }

  Future<void> _reload() {
    final future = _load();
    setState(() {
      _future = future;
    });
    return future;
  }

  String _supplierName(String supplierId) =>
      _supplierNames[supplierId] ?? 'Unknown supplier';

  Future<void> _openDetail(PurchaseOrder order) async {
    final changed = await Navigator.push<bool>(
      context,
      MaterialPageRoute(
        builder: (_) => PurchaseOrderDetailScreen(
          api: _api!,
          purchaseOrderId: order.id,
          supplierName: _supplierName(order.supplierId),
        ),
      ),
    );
    if (changed == true) await _reload();
  }

  Future<void> _openCreate() async {
    final created = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (_) => _PurchaseOrderFormSheet(
        api: _api!,
        supplierApi: _supplierApi!,
        productApi: _productApi!,
      ),
    );
    if (created == true) {
      Fluttertoast.showToast(msg: 'Purchase order created');
      await _reload();
    }
  }

  /// Bulk import needs a supplier first: the backend takes `supplier_id` as a
  /// form field alongside the file, and creates one draft PO for that supplier.
  Future<void> _openImport() async {
    final imported = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (_) => _PurchaseOrderImportSheet(
        api: _api!,
        supplierApi: _supplierApi!,
      ),
    );
    if (imported == true) await _reload();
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
        title: 'Purchase orders',
        actions: [
          IconButton(
            onPressed: _openImport,
            icon: Icon(Icons.upload_file_outlined, size: 20, color: ink),
            tooltip: 'Import from CSV or Excel',
          ),
        ],
      ),
      floatingActionButton: FloatingActionButton(
        onPressed: _openCreate,
        backgroundColor: ColorConstant.accent,
        child: const Icon(Icons.add, color: Colors.white),
      ),
      body: RefreshIndicator(
        onRefresh: _reload,
        child: FutureBuilder<List<PurchaseOrder>>(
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
                        Text("Couldn't load purchase orders.",
                            style: TextStyle(color: inkFaint)),
                        const SizedBox(height: 12),
                        OutlinedButton(
                            onPressed: _reload, child: const Text('Retry')),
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
                    child: Text(
                      'No purchase orders yet. Tap + to raise one,\n'
                      'or use Import to load a supplier quote.',
                      style: TextStyle(color: inkFaint),
                      textAlign: TextAlign.center,
                    ),
                  ),
                ],
              );
            }
            return ListView(
              padding: const EdgeInsets.fromLTRB(20, 16, 20, 90),
              children: [
                for (final order in orders)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 10),
                    child: _PurchaseOrderTile(
                      order: order,
                      supplierName: _supplierName(order.supplierId),
                      surface: surface,
                      line: line,
                      ink: ink,
                      inkFaint: inkFaint,
                      onTap: () => _openDetail(order),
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

class _PurchaseOrderTile extends StatelessWidget {
  const _PurchaseOrderTile({
    required this.order,
    required this.supplierName,
    required this.surface,
    required this.line,
    required this.ink,
    required this.inkFaint,
    required this.onTap,
  });

  final PurchaseOrder order;
  final String supplierName;
  final Color surface;
  final Color line;
  final Color ink;
  final Color inkFaint;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Material(
      color: surface,
      borderRadius: BorderRadius.circular(18),
      child: InkWell(
        borderRadius: BorderRadius.circular(18),
        onTap: onTap,
        child: Container(
          padding: const EdgeInsets.all(14),
          decoration: BoxDecoration(
            border: Border.all(color: line),
            borderRadius: BorderRadius.circular(18),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Expanded(
                    child: Text('${order.poNumber} · $supplierName',
                        style: TextStyle(
                            fontSize: 13.5,
                            fontWeight: FontWeight.w700,
                            color: ink),
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis),
                  ),
                  Text(order.totalCost.toStringAsFixed(2),
                      style: TextStyle(
                          fontSize: 13.5,
                          fontWeight: FontWeight.w700,
                          color: ColorConstant.accent)),
                ],
              ),
              const SizedBox(height: 8),
              Wrap(
                spacing: 6,
                runSpacing: 6,
                crossAxisAlignment: WrapCrossAlignment.center,
                children: [
                  StatusBadge(
                    label: purchaseOrderStatusLabel(order.status),
                    color: purchaseOrderStatusColor(order.status),
                  ),
                  StatusBadge(
                    label: paymentStatusLabel(order.paymentStatus),
                    color: paymentStatusColor(order.paymentStatus),
                  ),
                  if (order.remainingAmount > 0)
                    Text('${order.remainingAmount.toStringAsFixed(2)} owed',
                        style: TextStyle(fontSize: 12, color: inkFaint)),
                  if (order.dueDate != null)
                    Text('due ${formatDate(order.dueDate)}',
                        style: TextStyle(fontSize: 12, color: inkFaint)),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class StatusBadge extends StatelessWidget {
  const StatusBadge({super.key, required this.label, required this.color});

  final String label;
  final Color color;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.14),
        borderRadius: BorderRadius.circular(8),
      ),
      child: Text(
        label,
        style: TextStyle(
            fontSize: 11, fontWeight: FontWeight.w700, color: color),
      ),
    );
  }
}

/// Full purchase order: line items, payment ledger, and the actions that are
/// legal for its current status. Actions the backend would refuse are not
/// shown at all, so the owner never hits a confusing 4xx.
class PurchaseOrderDetailScreen extends StatefulWidget {
  const PurchaseOrderDetailScreen({
    super.key,
    required this.api,
    required this.purchaseOrderId,
    required this.supplierName,
  });

  final PurchaseOrderApi api;
  final String purchaseOrderId;
  final String supplierName;

  @override
  State<PurchaseOrderDetailScreen> createState() =>
      _PurchaseOrderDetailScreenState();
}

class _PurchaseOrderDetailScreenState extends State<PurchaseOrderDetailScreen> {
  late Future<PurchaseOrder> _future;
  Map<String, String> _productNames = const {};
  bool _busy = false;

  /// True when any action succeeded, so the list behind refreshes on pop.
  bool _changed = false;

  @override
  void initState() {
    super.initState();
    _future = widget.api.get(widget.purchaseOrderId);
    _loadProductNames();
  }

  /// Line items carry a product_id only, so names come from the product list.
  /// A failure here is non-fatal - the line falls back to a short id.
  Future<void> _loadProductNames() async {
    try {
      final products =
          await StoreProductApi(context.read<AuthState>().client).list();
      if (!mounted) return;
      setState(() {
        _productNames = {for (final p in products) p.id: p.name};
      });
    } catch (_) {
      // Non-fatal: the detail view still renders without product names.
    }
  }

  void _refresh() {
    setState(() {
      _future = widget.api.get(widget.purchaseOrderId);
    });
  }

  String _productName(String productId) =>
      _productNames[productId] ??
      'Product ${productId.substring(0, productId.length < 8 ? productId.length : 8)}';

  /// Every lifecycle action funnels through here so the busy flag, the error
  /// toast and the refresh behave identically for all of them.
  Future<void> _run(
    Future<PurchaseOrder> Function() action,
    String successMessage,
  ) async {
    if (_busy) return;
    setState(() => _busy = true);
    try {
      await action();
      _changed = true;
      Fluttertoast.showToast(msg: successMessage);
      if (mounted) _refresh();
    } on ApiException catch (e) {
      Fluttertoast.showToast(msg: e.message);
    } on ApiConnectionException catch (e) {
      Fluttertoast.showToast(msg: e.message);
    } catch (e) {
      Fluttertoast.showToast(msg: "That didn't work. Please try again.");
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _confirmCancel(PurchaseOrder order) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Cancel purchase order?'),
        content: Text('${order.poNumber} will be cancelled. This is final.'),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(context, false),
              child: const Text('Keep it')),
          TextButton(
              onPressed: () => Navigator.pop(context, true),
              child: const Text('Cancel PO')),
        ],
      ),
    );
    if (confirmed == true) {
      await _run(() => widget.api.cancel(order.id), 'Purchase order cancelled');
    }
  }

  Future<void> _openReceive(PurchaseOrder order) async {
    final lines = await showModalBottomSheet<Map<String, double>>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (_) => _ReceiveSheet(
        order: order,
        productName: _productName,
      ),
    );
    if (lines != null && lines.isNotEmpty) {
      await _run(
          () => widget.api.receive(order.id, lines), 'Delivery recorded');
    }
  }

  Future<void> _openPayment(PurchaseOrder order) async {
    final payment = await showModalBottomSheet<_PaymentDraft>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (_) => _PaymentSheet(order: order),
    );
    if (payment != null) {
      await _run(
        () => widget.api.recordPayment(
          order.id,
          amount: payment.amount,
          method: payment.method,
          notes: payment.notes,
        ),
        'Payment recorded',
      );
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

    return PopScope(
      canPop: true,
      onPopInvokedWithResult: (didPop, result) {},
      child: Scaffold(
        appBar: const CustomAppBar(title: 'Purchase order'),
        body: FutureBuilder<PurchaseOrder>(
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
                    Text("Couldn't load this purchase order.",
                        style: TextStyle(color: inkFaint)),
                    const SizedBox(height: 12),
                    OutlinedButton(
                        onPressed: _refresh, child: const Text('Retry')),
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
                          Text(order.poNumber,
                              style: AppTheme.headlineSmall
                                  .copyWith(color: ink, fontSize: 20)),
                          const SizedBox(height: 2),
                          Text(widget.supplierName,
                              style: TextStyle(fontSize: 13, color: inkFaint)),
                        ],
                      ),
                    ),
                    Column(
                      crossAxisAlignment: CrossAxisAlignment.end,
                      children: [
                        StatusBadge(
                          label: purchaseOrderStatusLabel(order.status),
                          color: purchaseOrderStatusColor(order.status),
                        ),
                        const SizedBox(height: 4),
                        StatusBadge(
                          label: paymentStatusLabel(order.paymentStatus),
                          color: paymentStatusColor(order.paymentStatus),
                        ),
                      ],
                    ),
                  ],
                ),
                const SizedBox(height: 18),
                _MoneyPanel(
                  order: order,
                  surface: surface,
                  line: line,
                  ink: ink,
                  inkFaint: inkFaint,
                ),
                const SizedBox(height: 18),
                _ActionBar(
                  order: order,
                  busy: _busy,
                  inkFaint: inkFaint,
                  onSend: () =>
                      _run(() => widget.api.send(order.id), 'Purchase order sent'),
                  onReceive: () => _openReceive(order),
                  onPay: () => _openPayment(order),
                  onCancel: () => _confirmCancel(order),
                ),
                const SizedBox(height: 22),
                Text('Line items',
                    style: AppTheme.headlineSmall
                        .copyWith(color: ink, fontSize: 16)),
                const SizedBox(height: 12),
                for (final item in order.items)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 10),
                    child: _LineItemCard(
                      item: item,
                      productName: _productName(item.productId),
                      surface: surface,
                      line: line,
                      ink: ink,
                      inkFaint: inkFaint,
                    ),
                  ),
                const SizedBox(height: 12),
                Text('Payments',
                    style: AppTheme.headlineSmall
                        .copyWith(color: ink, fontSize: 16)),
                const SizedBox(height: 12),
                if (order.payments.isEmpty)
                  Text('No payments recorded yet.',
                      style: TextStyle(color: inkFaint))
                else
                  for (final payment in order.payments)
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
                                  Text(formatDate(payment.paidAt),
                                      style: TextStyle(
                                          fontSize: 13,
                                          fontWeight: FontWeight.w700,
                                          color: ink)),
                                  if (payment.method != null ||
                                      payment.notes != null) ...[
                                    const SizedBox(height: 1),
                                    Text(
                                      [
                                        if (payment.method != null)
                                          payment.method!,
                                        if (payment.notes != null)
                                          payment.notes!,
                                      ].join(' · '),
                                      style: TextStyle(
                                          fontSize: 12, color: inkFaint),
                                      maxLines: 2,
                                      overflow: TextOverflow.ellipsis,
                                    ),
                                  ],
                                ],
                              ),
                            ),
                            Text(payment.amount.toStringAsFixed(2),
                                style: TextStyle(
                                    fontSize: 13.5,
                                    fontWeight: FontWeight.w700,
                                    color: ColorConstant.good)),
                          ],
                        ),
                      ),
                    ),
                if (order.notes != null && order.notes!.isNotEmpty) ...[
                  const SizedBox(height: 12),
                  Text('Notes',
                      style: AppTheme.headlineSmall
                          .copyWith(color: ink, fontSize: 16)),
                  const SizedBox(height: 8),
                  Text(order.notes!, style: TextStyle(color: inkFaint)),
                ],
              ],
            );
          },
        ),
      ),
    );
  }

  @override
  void dispose() {
    super.dispose();
  }

  /// Pops with whether anything changed, so the list refreshes.
  // ignore: unused_element
  bool get changed => _changed;
}

class _MoneyPanel extends StatelessWidget {
  const _MoneyPanel({
    required this.order,
    required this.surface,
    required this.line,
    required this.ink,
    required this.inkFaint,
  });

  final PurchaseOrder order;
  final Color surface;
  final Color line;
  final Color ink;
  final Color inkFaint;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: surface,
        border: Border.all(color: line),
        borderRadius: BorderRadius.circular(18),
      ),
      child: Column(
        children: [
          _row('Subtotal', order.subtotal.toStringAsFixed(2)),
          if (order.taxTotal > 0) _row('Tax', order.taxTotal.toStringAsFixed(2)),
          _row('Total', order.totalCost.toStringAsFixed(2), emphasise: true),
          _row('Paid', order.amountPaid.toStringAsFixed(2)),
          _row('Remaining', order.remainingAmount.toStringAsFixed(2),
              emphasise: order.remainingAmount > 0),
          const SizedBox(height: 6),
          Divider(height: 12, color: line),
          _row('Due date', formatDate(order.dueDate)),
          _row('Expected delivery', formatDate(order.expectedDeliveryDate)),
        ],
      ),
    );
  }

  Widget _row(String label, String value, {bool emphasise = false}) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 3),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Text(label, style: TextStyle(fontSize: 12.5, color: inkFaint)),
          Text(
            value,
            style: TextStyle(
              fontSize: emphasise ? 14 : 12.5,
              fontWeight: emphasise ? FontWeight.w700 : FontWeight.w600,
              color: emphasise ? ColorConstant.accent : ink,
            ),
          ),
        ],
      ),
    );
  }
}

/// Only the actions the PO's current status actually allows. A partially
/// received PO shows an explanatory line instead of a Cancel button it would
/// be refused for.
class _ActionBar extends StatelessWidget {
  const _ActionBar({
    required this.order,
    required this.busy,
    required this.inkFaint,
    required this.onSend,
    required this.onReceive,
    required this.onPay,
    required this.onCancel,
  });

  final PurchaseOrder order;
  final bool busy;
  final Color inkFaint;
  final VoidCallback onSend;
  final VoidCallback onReceive;
  final VoidCallback onPay;
  final VoidCallback onCancel;

  @override
  Widget build(BuildContext context) {
    if (order.isCancelled) {
      return Text(
        'This purchase order was cancelled. No further actions are available.',
        style: TextStyle(fontSize: 12.5, color: inkFaint),
      );
    }

    final buttons = <Widget>[
      if (order.isDraft)
        FilledButton.icon(
          onPressed: busy ? null : onSend,
          icon: const Icon(Icons.send_outlined, size: 17),
          label: const Text('Send'),
        ),
      if (order.canReceive)
        FilledButton.icon(
          onPressed: busy ? null : onReceive,
          icon: const Icon(Icons.inventory_outlined, size: 17),
          label: const Text('Receive'),
        ),
      if (order.canRecordPayment)
        OutlinedButton.icon(
          onPressed: busy ? null : onPay,
          icon: const Icon(Icons.payments_outlined, size: 17),
          label: const Text('Record payment'),
        ),
      if (order.canCancel)
        OutlinedButton.icon(
          onPressed: busy ? null : onCancel,
          icon: const Icon(Icons.block_outlined, size: 17),
          label: const Text('Cancel'),
        ),
    ];

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        if (buttons.isNotEmpty)
          Wrap(spacing: 8, runSpacing: 8, children: buttons),
        if (order.hasReceivedStock && !order.isReceived) ...[
          const SizedBox(height: 10),
          Text(
            "Part of this delivery has already arrived, so it can't be "
            'cancelled - receive the rest instead.',
            style: TextStyle(fontSize: 12, color: inkFaint),
          ),
        ],
        if (order.isReceived && order.remainingAmount <= 0) ...[
          const SizedBox(height: 10),
          Text('Fully received and fully paid.',
              style: TextStyle(fontSize: 12, color: inkFaint)),
        ],
      ],
    );
  }
}

class _LineItemCard extends StatelessWidget {
  const _LineItemCard({
    required this.item,
    required this.productName,
    required this.surface,
    required this.line,
    required this.ink,
    required this.inkFaint,
  });

  final PurchaseOrderItem item;
  final String productName;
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
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(productName,
                    style: TextStyle(
                        fontSize: 13.5,
                        fontWeight: FontWeight.w700,
                        color: ink),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis),
                const SizedBox(height: 2),
                Text(
                  '${formatQuantity(item.quantityReceived)} of '
                  '${formatQuantity(item.quantityOrdered)} received · '
                  '${item.unitCost.toStringAsFixed(2)} each',
                  style: TextStyle(fontSize: 12, color: inkFaint),
                ),
              ],
            ),
          ),
          Column(
            crossAxisAlignment: CrossAxisAlignment.end,
            children: [
              Text(item.lineTotal.toStringAsFixed(2),
                  style: TextStyle(
                      fontSize: 13.5,
                      fontWeight: FontWeight.w700,
                      color: ink)),
              if (item.isFullyReceived) ...[
                const SizedBox(height: 3),
                Icon(Icons.check_circle_outline,
                    size: 15, color: ColorConstant.good),
              ],
            ],
          ),
        ],
      ),
    );
  }
}

/// Receiving form: one quantity box per outstanding line. Lines already fully
/// received are shown but locked, so the owner sees the whole delivery.
class _ReceiveSheet extends StatefulWidget {
  const _ReceiveSheet({required this.order, required this.productName});

  final PurchaseOrder order;
  final String Function(String productId) productName;

  @override
  State<_ReceiveSheet> createState() => _ReceiveSheetState();
}

class _ReceiveSheetState extends State<_ReceiveSheet> {
  final formKey = GlobalKey<FormState>();
  final Map<String, TextEditingController> _controllers = {};

  @override
  void initState() {
    super.initState();
    for (final item in widget.order.items) {
      _controllers[item.id] = TextEditingController();
    }
  }

  @override
  void dispose() {
    for (final controller in _controllers.values) {
      controller.dispose();
    }
    super.dispose();
  }

  void _receiveAll() {
    setState(() {
      for (final item in widget.order.items) {
        if (!item.isFullyReceived) {
          _controllers[item.id]!.text = formatQuantity(item.quantityOutstanding);
        }
      }
    });
  }

  void _submit() {
    if (!formKey.currentState!.validate()) return;
    final lines = <String, double>{};
    for (final item in widget.order.items) {
      final text = _controllers[item.id]!.text.trim();
      if (text.isEmpty) continue;
      final value = double.tryParse(text);
      if (value != null && value > 0) lines[item.id] = value;
    }
    if (lines.isEmpty) {
      Fluttertoast.showToast(msg: 'Enter at least one received quantity');
      return;
    }
    Navigator.pop(context, lines);
  }

  @override
  Widget build(BuildContext context) {
    final outstanding =
        widget.order.items.where((i) => !i.isFullyReceived).toList();
    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.of(context).viewInsets.bottom),
      child: Container(
        decoration: BoxDecoration(
          color: context.theme.scaffoldBackgroundColor,
          borderRadius: const BorderRadius.vertical(top: Radius.circular(24)),
        ),
        padding: const EdgeInsets.fromLTRB(20, 20, 20, 24),
        child: SingleChildScrollView(
          child: Form(
            key: formKey,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Expanded(
                      child: Text('Record delivery',
                          style: context.headlineSmall),
                    ),
                    if (outstanding.isNotEmpty)
                      TextButton(
                          onPressed: _receiveAll,
                          child: const Text('Receive all')),
                  ],
                ),
                const SizedBox(height: 4),
                Text(
                  'Enter how much arrived now. Leave a line blank if none of '
                  'it came.',
                  style:
                      TextStyle(fontSize: 12.5, color: context.theme.hintColor),
                ),
                const SizedBox(height: 16),
                for (final item in widget.order.items)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 12),
                    child: Row(
                      children: [
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(widget.productName(item.productId),
                                  style: const TextStyle(
                                      fontSize: 13,
                                      fontWeight: FontWeight.w600),
                                  maxLines: 1,
                                  overflow: TextOverflow.ellipsis),
                              Text(
                                item.isFullyReceived
                                    ? 'Fully received'
                                    : '${formatQuantity(item.quantityOutstanding)} outstanding',
                                style: TextStyle(
                                    fontSize: 11.5,
                                    color: context.theme.hintColor),
                              ),
                            ],
                          ),
                        ),
                        const SizedBox(width: 12),
                        SizedBox(
                          width: 96,
                          child: TextFormField(
                            controller: _controllers[item.id],
                            enabled: !item.isFullyReceived,
                            decoration: const InputDecoration(labelText: 'Qty'),
                            keyboardType: const TextInputType.numberWithOptions(
                                decimal: true),
                            validator: (v) {
                              final text = v?.trim() ?? '';
                              if (text.isEmpty) return null;
                              final value = double.tryParse(text);
                              if (value == null) return 'Number';
                              if (value <= 0) return '> 0';
                              if (value > item.quantityOutstanding) {
                                return 'Max ${formatQuantity(item.quantityOutstanding)}';
                              }
                              return null;
                            },
                          ),
                        ),
                      ],
                    ),
                  ),
                const SizedBox(height: 8),
                SizedBox(
                  width: double.infinity,
                  height: 48,
                  child: FilledButton(
                    onPressed: _submit,
                    child: const Text('Record delivery'),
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

class _PaymentDraft {
  _PaymentDraft({required this.amount, this.method, this.notes});

  final double amount;
  final String? method;
  final String? notes;
}

class _PaymentSheet extends StatefulWidget {
  const _PaymentSheet({required this.order});

  final PurchaseOrder order;

  @override
  State<_PaymentSheet> createState() => _PaymentSheetState();
}

class _PaymentSheetState extends State<_PaymentSheet> {
  final formKey = GlobalKey<FormState>();
  late final TextEditingController amountCtrl;
  final methodCtrl = TextEditingController();
  final notesCtrl = TextEditingController();

  @override
  void initState() {
    super.initState();
    amountCtrl = TextEditingController(
        text: widget.order.remainingAmount.toStringAsFixed(2));
  }

  @override
  void dispose() {
    amountCtrl.dispose();
    methodCtrl.dispose();
    notesCtrl.dispose();
    super.dispose();
  }

  void _submit() {
    if (!formKey.currentState!.validate()) return;
    Navigator.pop(
      context,
      _PaymentDraft(
        amount: double.parse(amountCtrl.text.trim()),
        method: methodCtrl.text.trim().isEmpty ? null : methodCtrl.text.trim(),
        notes: notesCtrl.text.trim().isEmpty ? null : notesCtrl.text.trim(),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.of(context).viewInsets.bottom),
      child: Container(
        decoration: BoxDecoration(
          color: context.theme.scaffoldBackgroundColor,
          borderRadius: const BorderRadius.vertical(top: Radius.circular(24)),
        ),
        padding: const EdgeInsets.fromLTRB(20, 20, 20, 24),
        child: SingleChildScrollView(
          child: Form(
            key: formKey,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('Record payment', style: context.headlineSmall),
                const SizedBox(height: 4),
                Text(
                  '${widget.order.remainingAmount.toStringAsFixed(2)} still '
                  'owed on ${widget.order.poNumber}.',
                  style:
                      TextStyle(fontSize: 12.5, color: context.theme.hintColor),
                ),
                const SizedBox(height: 16),
                TextFormField(
                  controller: amountCtrl,
                  decoration: const InputDecoration(labelText: 'Amount'),
                  keyboardType:
                      const TextInputType.numberWithOptions(decimal: true),
                  validator: (v) {
                    final text = v?.trim() ?? '';
                    if (text.isEmpty) return 'Required';
                    final value = double.tryParse(text);
                    if (value == null) return 'Invalid number';
                    if (value <= 0) return 'Must be more than zero';
                    if (value > widget.order.remainingAmount) {
                      return 'More than the '
                          '${widget.order.remainingAmount.toStringAsFixed(2)} owed';
                    }
                    return null;
                  },
                ),
                const SizedBox(height: 12),
                TextFormField(
                  controller: methodCtrl,
                  decoration: const InputDecoration(
                      labelText: 'Method (e.g. cash, bank transfer)'),
                  maxLength: 32,
                ),
                const SizedBox(height: 4),
                TextFormField(
                  controller: notesCtrl,
                  decoration:
                      const InputDecoration(labelText: 'Notes (optional)'),
                  maxLines: 2,
                ),
                const SizedBox(height: 20),
                SizedBox(
                  width: double.infinity,
                  height: 48,
                  child: FilledButton(
                    onPressed: _submit,
                    child: const Text('Record payment'),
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

/// Create-PO form: pick a supplier, add lines, set dates. Totals are never
/// sent - the server computes them from the lines.
class _PurchaseOrderFormSheet extends StatefulWidget {
  const _PurchaseOrderFormSheet({
    required this.api,
    required this.supplierApi,
    required this.productApi,
  });

  final PurchaseOrderApi api;
  final SupplierApi supplierApi;
  final StoreProductApi productApi;

  @override
  State<_PurchaseOrderFormSheet> createState() =>
      _PurchaseOrderFormSheetState();
}

class _PurchaseOrderFormSheetState extends State<_PurchaseOrderFormSheet> {
  final formKey = GlobalKey<FormState>();
  final notesCtrl = TextEditingController();

  List<Supplier> _suppliers = const [];
  List<StoreOwnedProduct> _products = const [];
  String? _supplierId;
  DateTime? _dueDate;
  DateTime? _expectedDate;
  final List<PurchaseOrderLineDraft> _lines = [];
  bool _loading = true;
  bool _submitting = false;
  String? _loadError;

  @override
  void initState() {
    super.initState();
    _loadReferenceData();
  }

  @override
  void dispose() {
    notesCtrl.dispose();
    super.dispose();
  }

  Future<void> _loadReferenceData() async {
    try {
      final results = await Future.wait([
        widget.supplierApi.list(),
        widget.productApi.list(),
      ]);
      if (!mounted) return;
      setState(() {
        // Only active suppliers can take a new order.
        _suppliers =
            (results[0] as List<Supplier>).where((s) => s.isActive).toList();
        _products = results[1] as List<StoreOwnedProduct>;
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _loadError = "Couldn't load suppliers and products.";
        _loading = false;
      });
    }
  }

  Future<void> _addLine() async {
    final line = await showModalBottomSheet<PurchaseOrderLineDraft>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (_) => _LineEditorSheet(products: _products),
    );
    if (line != null) setState(() => _lines.add(line));
  }

  Future<void> _pickDate({required bool isDue}) async {
    final now = DateTime.now();
    final picked = await showDatePicker(
      context: context,
      initialDate: (isDue ? _dueDate : _expectedDate) ?? now,
      firstDate: DateTime(now.year - 1),
      lastDate: DateTime(now.year + 5),
    );
    if (picked != null) {
      setState(() {
        if (isDue) {
          _dueDate = picked;
        } else {
          _expectedDate = picked;
        }
      });
    }
  }

  Future<void> _submit() async {
    if (!formKey.currentState!.validate()) return;
    if (_supplierId == null) {
      Fluttertoast.showToast(msg: 'Pick a supplier');
      return;
    }
    if (_lines.isEmpty) {
      Fluttertoast.showToast(msg: 'Add at least one line item');
      return;
    }
    setState(() => _submitting = true);
    try {
      await widget.api.create(
        supplierId: _supplierId!,
        items: _lines,
        dueDate: _dueDate,
        expectedDeliveryDate: _expectedDate,
        notes: notesCtrl.text.trim(),
      );
      if (!mounted) return;
      Navigator.pop(context, true);
    } on ApiException catch (e) {
      if (!mounted) return;
      // The common real failure: no cost on file and no override given.
      Fluttertoast.showToast(msg: e.message);
    } on ApiConnectionException catch (e) {
      if (!mounted) return;
      Fluttertoast.showToast(msg: e.message);
    } catch (e) {
      if (!mounted) return;
      Fluttertoast.showToast(msg: "Couldn't create the purchase order.");
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  double get _estimatedTotal => _lines.fold(
      0, (sum, line) => sum + (line.unitCost ?? 0) * line.quantity);

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.of(context).viewInsets.bottom),
      child: Container(
        decoration: BoxDecoration(
          color: context.theme.scaffoldBackgroundColor,
          borderRadius: const BorderRadius.vertical(top: Radius.circular(24)),
        ),
        padding: const EdgeInsets.fromLTRB(20, 20, 20, 24),
        child: SingleChildScrollView(
          child: Form(
            key: formKey,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('New purchase order', style: context.headlineSmall),
                const SizedBox(height: 16),
                if (_loading)
                  const Padding(
                    padding: EdgeInsets.symmetric(vertical: 24),
                    child: Center(child: CircularProgressIndicator()),
                  )
                else if (_loadError != null)
                  Padding(
                    padding: const EdgeInsets.symmetric(vertical: 12),
                    child: Text(_loadError!,
                        style: const TextStyle(color: Colors.redAccent)),
                  )
                else ...[
                  DropdownButtonFormField<String>(
                    initialValue: _supplierId,
                    isExpanded: true,
                    decoration: const InputDecoration(labelText: 'Supplier'),
                    items: [
                      for (final supplier in _suppliers)
                        DropdownMenuItem(
                            value: supplier.id,
                            child: Text(supplier.name,
                                overflow: TextOverflow.ellipsis)),
                    ],
                    onChanged: (v) => setState(() => _supplierId = v),
                    validator: (v) => v == null ? 'Pick a supplier' : null,
                  ),
                  const SizedBox(height: 16),
                  Row(
                    children: [
                      Expanded(
                        child: Text('Line items',
                            style: context.headlineSmall?.copyWith(fontSize: 15)),
                      ),
                      TextButton.icon(
                        onPressed: _addLine,
                        icon: const Icon(Icons.add, size: 17),
                        label: const Text('Add line'),
                      ),
                    ],
                  ),
                  if (_lines.isEmpty)
                    Text('No lines yet.',
                        style: TextStyle(
                            fontSize: 12.5, color: context.theme.hintColor))
                  else
                    for (var i = 0; i < _lines.length; i++)
                      Padding(
                        padding: const EdgeInsets.only(bottom: 6),
                        child: Row(
                          children: [
                            Expanded(
                              child: Text(
                                '${_lines[i].productName} · '
                                '${formatQuantity(_lines[i].quantity)}'
                                '${_lines[i].unitCost == null ? '' : ' @ ${_lines[i].unitCost!.toStringAsFixed(2)}'}',
                                style: const TextStyle(fontSize: 12.5),
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                              ),
                            ),
                            IconButton(
                              onPressed: () =>
                                  setState(() => _lines.removeAt(i)),
                              icon: const Icon(Icons.close_rounded, size: 17),
                              tooltip: 'Remove line',
                            ),
                          ],
                        ),
                      ),
                  if (_estimatedTotal > 0)
                    Padding(
                      padding: const EdgeInsets.only(top: 4),
                      child: Text(
                        'Estimated total ${_estimatedTotal.toStringAsFixed(2)} '
                        '(the server recomputes the real figure)',
                        style: TextStyle(
                            fontSize: 11.5, color: context.theme.hintColor),
                      ),
                    ),
                  const SizedBox(height: 16),
                  Row(
                    children: [
                      Expanded(
                        child: OutlinedButton(
                          onPressed: () => _pickDate(isDue: true),
                          child: Text(_dueDate == null
                              ? 'Due date'
                              : 'Due ${formatDate(_dueDate)}'),
                        ),
                      ),
                      const SizedBox(width: 10),
                      Expanded(
                        child: OutlinedButton(
                          onPressed: () => _pickDate(isDue: false),
                          child: Text(_expectedDate == null
                              ? 'Delivery date'
                              : 'Arrives ${formatDate(_expectedDate)}'),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 12),
                  TextFormField(
                    controller: notesCtrl,
                    decoration:
                        const InputDecoration(labelText: 'Notes (optional)'),
                    maxLines: 2,
                  ),
                  const SizedBox(height: 20),
                  SizedBox(
                    width: double.infinity,
                    height: 48,
                    child: FilledButton(
                      onPressed: _submitting ? null : _submit,
                      child: Text(_submitting
                          ? 'Creating...'
                          : 'Create purchase order'),
                    ),
                  ),
                ],
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// Adds one line: product + quantity + optional cost override. Leaving the
/// cost blank makes the server use the product/supplier cost on file.
class _LineEditorSheet extends StatefulWidget {
  const _LineEditorSheet({required this.products});

  final List<StoreOwnedProduct> products;

  @override
  State<_LineEditorSheet> createState() => _LineEditorSheetState();
}

class _LineEditorSheetState extends State<_LineEditorSheet> {
  final formKey = GlobalKey<FormState>();
  final quantityCtrl = TextEditingController();
  final unitCostCtrl = TextEditingController();
  String? _productId;

  @override
  void dispose() {
    quantityCtrl.dispose();
    unitCostCtrl.dispose();
    super.dispose();
  }

  void _submit() {
    if (!formKey.currentState!.validate()) return;
    final product = widget.products.firstWhere((p) => p.id == _productId);
    final cost = unitCostCtrl.text.trim();
    Navigator.pop(
      context,
      PurchaseOrderLineDraft(
        productId: product.id,
        productName: product.name,
        quantity: double.parse(quantityCtrl.text.trim()),
        unitCost: cost.isEmpty ? null : double.parse(cost),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.of(context).viewInsets.bottom),
      child: Container(
        decoration: BoxDecoration(
          color: context.theme.scaffoldBackgroundColor,
          borderRadius: const BorderRadius.vertical(top: Radius.circular(24)),
        ),
        padding: const EdgeInsets.fromLTRB(20, 20, 20, 24),
        child: SingleChildScrollView(
          child: Form(
            key: formKey,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('Add line item', style: context.headlineSmall),
                const SizedBox(height: 16),
                DropdownButtonFormField<String>(
                  initialValue: _productId,
                  isExpanded: true,
                  decoration: const InputDecoration(labelText: 'Product'),
                  items: [
                    for (final product in widget.products)
                      DropdownMenuItem(
                          value: product.id,
                          child: Text(product.name,
                              overflow: TextOverflow.ellipsis)),
                  ],
                  onChanged: (v) => setState(() => _productId = v),
                  validator: (v) => v == null ? 'Pick a product' : null,
                ),
                const SizedBox(height: 12),
                Row(
                  children: [
                    Expanded(
                      child: TextFormField(
                        controller: quantityCtrl,
                        decoration:
                            const InputDecoration(labelText: 'Quantity'),
                        keyboardType: const TextInputType.numberWithOptions(
                            decimal: true),
                        validator: (v) {
                          final text = v?.trim() ?? '';
                          if (text.isEmpty) return 'Required';
                          final value = double.tryParse(text);
                          if (value == null) return 'Invalid number';
                          if (value <= 0) return 'Must be > 0';
                          return null;
                        },
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: TextFormField(
                        controller: unitCostCtrl,
                        decoration:
                            const InputDecoration(labelText: 'Unit cost'),
                        keyboardType: const TextInputType.numberWithOptions(
                            decimal: true),
                        validator: (v) {
                          final text = v?.trim() ?? '';
                          if (text.isEmpty) return null;
                          final value = double.tryParse(text);
                          if (value == null) return 'Invalid number';
                          if (value < 0) return 'Must be >= 0';
                          return null;
                        },
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 6),
                Text(
                  'Leave the cost blank to use the price on file for that '
                  'product and supplier.',
                  style:
                      TextStyle(fontSize: 11.5, color: context.theme.hintColor),
                ),
                const SizedBox(height: 20),
                SizedBox(
                  width: double.infinity,
                  height: 48,
                  child: FilledButton(
                    onPressed: _submit,
                    child: const Text('Add line'),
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

/// Bulk import: supplier first (the backend requires `supplier_id` alongside
/// the file), then a .csv/.xlsx of line items, then a readable result.
class _PurchaseOrderImportSheet extends StatefulWidget {
  const _PurchaseOrderImportSheet({
    required this.api,
    required this.supplierApi,
  });

  final PurchaseOrderApi api;
  final SupplierApi supplierApi;

  @override
  State<_PurchaseOrderImportSheet> createState() =>
      _PurchaseOrderImportSheetState();
}

class _PurchaseOrderImportSheetState extends State<_PurchaseOrderImportSheet> {
  List<Supplier> _suppliers = const [];
  String? _supplierId;
  bool _loading = true;
  bool _uploading = false;
  String? _loadError;

  @override
  void initState() {
    super.initState();
    _loadSuppliers();
  }

  Future<void> _loadSuppliers() async {
    try {
      final suppliers = await widget.supplierApi.list();
      if (!mounted) return;
      setState(() {
        _suppliers = suppliers.where((s) => s.isActive).toList();
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _loadError = "Couldn't load your suppliers.";
        _loading = false;
      });
    }
  }

  Future<void> _pickAndUpload() async {
    if (_supplierId == null) {
      Fluttertoast.showToast(msg: 'Pick a supplier first');
      return;
    }
    final picked = await pickImportFile();
    if (picked == null) return;

    setState(() => _uploading = true);
    try {
      final order = await widget.api.importPurchaseOrder(
        supplierId: _supplierId!,
        filename: picked.name,
        bytes: picked.bytes,
      );
      if (!mounted) return;
      Navigator.pop(context, true);
      Fluttertoast.showToast(
        msg: '${order.poNumber} created with ${order.items.length} line(s)',
      );
    } on ImportFailure catch (failure) {
      if (!mounted) return;
      setState(() => _uploading = false);
      await showImportFailureSheet(context, failure);
    } on ApiConnectionException catch (e) {
      if (!mounted) return;
      setState(() => _uploading = false);
      Fluttertoast.showToast(msg: e.message);
    } catch (e) {
      if (!mounted) return;
      setState(() => _uploading = false);
      Fluttertoast.showToast(msg: "Couldn't import that file.");
    }
  }

  @override
  Widget build(BuildContext context) {
    return Container(
      decoration: BoxDecoration(
        color: context.theme.scaffoldBackgroundColor,
        borderRadius: const BorderRadius.vertical(top: Radius.circular(24)),
      ),
      padding: const EdgeInsets.fromLTRB(20, 20, 20, 24),
      child: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('Import purchase order', style: context.headlineSmall),
            const SizedBox(height: 6),
            Text(
              'Creates one draft purchase order for the supplier you pick, '
              'with its lines taken from a .csv or .xlsx file. Needs a '
              'quantity column, plus product_id, sku or product_name to '
              'identify each product.',
              style: TextStyle(fontSize: 12.5, color: context.theme.hintColor),
            ),
            const SizedBox(height: 16),
            if (_loading)
              const Padding(
                padding: EdgeInsets.symmetric(vertical: 24),
                child: Center(child: CircularProgressIndicator()),
              )
            else if (_loadError != null)
              Text(_loadError!, style: const TextStyle(color: Colors.redAccent))
            else ...[
              DropdownButtonFormField<String>(
                initialValue: _supplierId,
                isExpanded: true,
                decoration: const InputDecoration(labelText: 'Supplier'),
                items: [
                  for (final supplier in _suppliers)
                    DropdownMenuItem(
                        value: supplier.id,
                        child:
                            Text(supplier.name, overflow: TextOverflow.ellipsis)),
                ],
                onChanged: (v) => setState(() => _supplierId = v),
              ),
              const SizedBox(height: 20),
              SizedBox(
                width: double.infinity,
                height: 48,
                child: FilledButton.icon(
                  onPressed: _uploading ? null : _pickAndUpload,
                  icon: _uploading
                      ? const SizedBox(
                          width: 16,
                          height: 16,
                          child: CircularProgressIndicator(strokeWidth: 2))
                      : const Icon(Icons.upload_file_outlined, size: 18),
                  label:
                      Text(_uploading ? 'Importing...' : 'Choose file & import'),
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }
}
