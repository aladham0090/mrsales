import 'package:flutter/material.dart';
import 'package:fluttertoast/fluttertoast.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/api/discount_api.dart';
import 'package:mr_sales/api/store_product_api.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/components/custom_appbar.dart';
import 'package:mr_sales/l10n/app_strings.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/state/auth_state.dart';

String _formatDate(DateTime dt) => '${dt.year}-${dt.month.toString().padLeft(2, '0')}-${dt.day.toString().padLeft(2, '0')}';

/// Store Discounts screen (Section 12): the caller's own discounts,
/// including inactive ones so the owner can reactivate them.
///
/// The negotiation-ladder `steps` field is not editable here - authoring it
/// is deferred to v2's dedicated prompt-engineering tooling.
class StoreDiscountsScreen extends StatefulWidget {
  const StoreDiscountsScreen({super.key});

  @override
  State<StoreDiscountsScreen> createState() => _StoreDiscountsScreenState();
}

class _StoreDiscountsScreenState extends State<StoreDiscountsScreen> {
  DiscountApi? _api;
  StoreProductApi? _productApi;
  Future<List<StoreDiscount>>? _future;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final client = context.read<AuthState>().client;
    _api ??= DiscountApi(client);
    _productApi ??= StoreProductApi(client);
    _future ??= _api!.list();
  }

  Future<void> _reload() {
    final future = _api!.list();
    setState(() {
      _future = future;
    });
    return future;
  }

  Future<void> _openCreateSheet() async {
    final createdMsg = context.trOnce('discounts.created');
    final created = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (_) => _DiscountFormSheet(api: _api!, productApi: _productApi!),
    );
    if (created == true) {
      Fluttertoast.showToast(msg: createdMsg);
      await _reload();
    }
  }

  Future<void> _toggleActive(StoreDiscount discount) async {
    try {
      if (discount.isActive) {
        await _api!.deactivate(discount.id);
      } else {
        await _api!.update(discount.id, isActive: true);
      }
      await _reload();
    } catch (e) {
      Fluttertoast.showToast(msg: "Couldn't update the discount.");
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
      appBar: CustomAppBar(title: context.tr('discounts.title')),
      floatingActionButton: FloatingActionButton(
        onPressed: _openCreateSheet,
        backgroundColor: ColorConstant.accent,
        child: const Icon(Icons.add, color: Colors.white),
      ),
      body: RefreshIndicator(
        onRefresh: _reload,
        child: FutureBuilder<List<StoreDiscount>>(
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
                        Text(context.tr('discounts.loadFailed'), style: TextStyle(color: inkFaint)),
                        const SizedBox(height: 12),
                        OutlinedButton(onPressed: _reload, child: Text(context.tr('common.retry'))),
                      ],
                    ),
                  ),
                ],
              );
            }
            final discounts = snapshot.data ?? const [];
            if (discounts.isEmpty) {
              return ListView(
                children: [
                  const SizedBox(height: 60),
                  Center(
                    child: Text(
                      context.tr('discounts.none'),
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
                for (final discount in discounts)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 10),
                    child: _DiscountTile(
                      discount: discount,
                      surface: surface,
                      line: line,
                      ink: ink,
                      inkFaint: inkFaint,
                      onToggleActive: () => _toggleActive(discount),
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

class _DiscountTile extends StatelessWidget {
  const _DiscountTile({
    required this.discount,
    required this.surface,
    required this.line,
    required this.ink,
    required this.inkFaint,
    required this.onToggleActive,
  });

  final StoreDiscount discount;
  final Color surface;
  final Color line;
  final Color ink;
  final Color inkFaint;
  final VoidCallback onToggleActive;

  @override
  Widget build(BuildContext context) {
    final details = <String>[
      discount.formattedValue,
      if (discount.productId != null) 'One product' else 'Store-wide',
      if (discount.endAt != null) 'Ends ${_formatDate(discount.endAt!)}',
      if (discount.maxUses != null) '${discount.currentUses}/${discount.maxUses} used',
    ];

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
            alignment: Alignment.center,
            child: Icon(Icons.local_offer_outlined, size: 18, color: inkFaint),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(discount.name,
                    style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.w700, color: ink),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis),
                const SizedBox(height: 1),
                Text(details.join(' · '),
                    style: TextStyle(fontSize: 12, color: inkFaint),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis),
              ],
            ),
          ),
          IconButton(
            onPressed: onToggleActive,
            icon: Icon(
              discount.isActive ? Icons.visibility_outlined : Icons.visibility_off_outlined,
              size: 19,
              color: discount.isActive ? ColorConstant.good : inkFaint,
            ),
            tooltip: discount.isActive ? 'Active - tap to deactivate' : 'Inactive - tap to activate',
          ),
        ],
      ),
    );
  }
}

class _DiscountFormSheet extends StatefulWidget {
  const _DiscountFormSheet({required this.api, required this.productApi});

  final DiscountApi api;
  final StoreProductApi productApi;

  @override
  State<_DiscountFormSheet> createState() => _DiscountFormSheetState();
}

class _DiscountFormSheetState extends State<_DiscountFormSheet> {
  final formKey = GlobalKey<FormState>();
  final nameCtrl = TextEditingController();
  final descriptionCtrl = TextEditingController();
  final valueCtrl = TextEditingController();
  final maxUsesCtrl = TextEditingController();
  String _discountType = 'PERCENTAGE';
  String? _productId;
  DateTime? _endAt;
  bool _submitting = false;

  Future<List<StoreOwnedProduct>>? _products;

  @override
  void initState() {
    super.initState();
    _products = widget.productApi.list();
  }

  @override
  void dispose() {
    nameCtrl.dispose();
    descriptionCtrl.dispose();
    valueCtrl.dispose();
    maxUsesCtrl.dispose();
    super.dispose();
  }

  Future<void> _pickEndDate() async {
    final picked = await showDatePicker(
      context: context,
      initialDate: DateTime.now().add(const Duration(days: 7)),
      firstDate: DateTime.now(),
      lastDate: DateTime.now().add(const Duration(days: 365 * 2)),
    );
    if (picked != null) setState(() => _endAt = picked);
  }

  Future<void> _submit() async {
    if (!formKey.currentState!.validate()) return;
    setState(() => _submitting = true);
    try {
      await widget.api.create(
        name: nameCtrl.text.trim(),
        description: descriptionCtrl.text.trim().isEmpty ? null : descriptionCtrl.text.trim(),
        discountType: _discountType,
        discountValue: double.parse(valueCtrl.text.trim()),
        productId: _productId,
        endAt: _endAt,
        maxUses: maxUsesCtrl.text.trim().isEmpty ? null : int.tryParse(maxUsesCtrl.text.trim()),
      );
      if (!mounted) return;
      Navigator.pop(context, true);
    } catch (e) {
      if (!mounted) return;
      Fluttertoast.showToast(msg: "Couldn't create the discount.");
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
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
                Text('New discount', style: context.headlineSmall),
                const SizedBox(height: 16),
                TextFormField(
                  controller: nameCtrl,
                  decoration: const InputDecoration(labelText: 'Name'),
                  validator: (v) => (v == null || v.trim().isEmpty) ? 'Required' : null,
                ),
                const SizedBox(height: 12),
                TextFormField(
                  controller: descriptionCtrl,
                  decoration: const InputDecoration(labelText: 'Description (optional)'),
                  maxLines: 2,
                ),
                const SizedBox(height: 12),
                Row(
                  children: [
                    Expanded(
                      child: DropdownButtonFormField<String>(
                        initialValue: _discountType,
                        decoration: const InputDecoration(labelText: 'Type'),
                        items: const [
                          DropdownMenuItem(value: 'PERCENTAGE', child: Text('Percentage')),
                          DropdownMenuItem(value: 'FIXED_AMOUNT', child: Text('Fixed amount')),
                        ],
                        onChanged: (v) => setState(() => _discountType = v ?? 'PERCENTAGE'),
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: TextFormField(
                        controller: valueCtrl,
                        decoration: InputDecoration(
                          labelText: _discountType == 'PERCENTAGE' ? 'Value (%)' : 'Value',
                        ),
                        keyboardType: const TextInputType.numberWithOptions(decimal: true),
                        validator: (v) {
                          if (v == null || v.trim().isEmpty) return 'Required';
                          final parsed = double.tryParse(v.trim());
                          if (parsed == null || parsed <= 0) return 'Invalid';
                          return null;
                        },
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 12),
                FutureBuilder<List<StoreOwnedProduct>>(
                  future: _products,
                  builder: (context, snapshot) {
                    final products = snapshot.data ?? const [];
                    return DropdownButtonFormField<String?>(
                      initialValue: _productId,
                      decoration: const InputDecoration(labelText: 'Applies to'),
                      items: [
                        const DropdownMenuItem(value: null, child: Text('Whole store')),
                        for (final product in products)
                          DropdownMenuItem(value: product.id, child: Text(product.name)),
                      ],
                      onChanged: (v) => setState(() => _productId = v),
                    );
                  },
                ),
                const SizedBox(height: 12),
                Row(
                  children: [
                    Expanded(
                      child: InkWell(
                        onTap: _pickEndDate,
                        child: InputDecorator(
                          decoration: const InputDecoration(labelText: 'Ends (optional)'),
                          child: Text(_endAt == null ? 'No end date' : _formatDate(_endAt!)),
                        ),
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: TextFormField(
                        controller: maxUsesCtrl,
                        decoration: const InputDecoration(labelText: 'Max uses (optional)'),
                        keyboardType: TextInputType.number,
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 20),
                SizedBox(
                  width: double.infinity,
                  height: 48,
                  child: FilledButton(
                    onPressed: _submitting ? null : _submit,
                    child: Text(_submitting ? 'Creating...' : 'Create discount'),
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
