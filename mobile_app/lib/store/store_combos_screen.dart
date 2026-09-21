import 'package:flutter/material.dart';
import 'package:fluttertoast/fluttertoast.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/api/api_exception.dart';
import 'package:mr_sales/api/combo_api.dart';
import 'package:mr_sales/api/store_product_api.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/components/custom_appbar.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/l10n/app_strings.dart';
import 'package:mr_sales/state/auth_state.dart';

/// Store "Combos" screen (Items/Batches/Combos round): a combo bundles
/// existing products at one price (e.g. burger + fries + cola). Carries no
/// stock of its own — availability is derived live from component stock.
class StoreCombosScreen extends StatefulWidget {
  const StoreCombosScreen({super.key});

  @override
  State<StoreCombosScreen> createState() => _StoreCombosScreenState();
}

class _StoreCombosScreenState extends State<StoreCombosScreen> {
  ComboApi? _comboApi;
  StoreProductApi? _productApi;
  Future<List<StoreCombo>>? _future;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final client = context.read<AuthState>().client;
    _comboApi ??= ComboApi(client);
    _productApi ??= StoreProductApi(client);
    _future ??= _comboApi!.list();
  }

  Future<void> _reload() {
    final future = _comboApi!.list();
    setState(() => _future = future);
    return future;
  }

  Future<void> _openAddSheet() async {
    final created = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (_) => _AddComboFormSheet(comboApi: _comboApi!, productApi: _productApi!),
    );
    if (created == true) {
      if (!mounted) return;
      Fluttertoast.showToast(msg: context.trOnce('combos.created'));
      await _reload();
    }
  }

  Future<void> _delete(StoreCombo combo) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(context.tr('combos.deleteQuestion')),
        content: Text(combo.name),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(context, false),
              child: Text(context.tr('common.cancel'))),
          TextButton(
              onPressed: () => Navigator.pop(context, true),
              child: Text(context.tr('common.delete'))),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;
    try {
      await _comboApi!.delete(combo.id);
      await _reload();
    } on ApiException catch (e) {
      Fluttertoast.showToast(msg: e.message);
    } catch (_) {
      if (mounted) Fluttertoast.showToast(msg: context.trOnce('combos.deleteFailed'));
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
      appBar: CustomAppBar(title: context.tr('combos.title')),
      floatingActionButton: FloatingActionButton(
        onPressed: _openAddSheet,
        backgroundColor: ColorConstant.accent,
        child: const Icon(Icons.add, color: Colors.white),
      ),
      body: RefreshIndicator(
        onRefresh: _reload,
        child: FutureBuilder<List<StoreCombo>>(
          future: _future,
          builder: (context, snapshot) {
            if (snapshot.connectionState == ConnectionState.waiting) {
              return const Center(child: CircularProgressIndicator());
            }
            final combos = snapshot.data ?? const [];
            if (combos.isEmpty) {
              return ListView(
                children: [
                  const SizedBox(height: 60),
                  Center(
                    child: Text(
                      context.tr('combos.emptyHint'),
                      style: TextStyle(color: inkFaint),
                      textAlign: TextAlign.center,
                    ),
                  ),
                ],
              );
            }
            return ListView(
              padding: const EdgeInsets.fromLTRB(20, 12, 20, 90),
              children: [
                for (final combo in combos)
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
                            width: 42,
                            height: 42,
                            decoration: BoxDecoration(
                                color: ColorConstant.surface2,
                                borderRadius: BorderRadius.circular(12)),
                            alignment: Alignment.center,
                            child:
                                Icon(Icons.inventory_2_outlined, size: 18, color: inkFaint),
                          ),
                          const SizedBox(width: 12),
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(combo.name,
                                    style: TextStyle(
                                        fontSize: 13.5,
                                        fontWeight: FontWeight.w700,
                                        color: ink)),
                                Text(
                                  '${combo.formattedPrice} · ${combo.components.length} '
                                  '${context.tr('combos.items')}'
                                  '${combo.availableQuantity != null ? ' · ${context.tr('combos.available')}: ${combo.availableQuantity!.toStringAsFixed(0)}' : ''}',
                                  style: TextStyle(fontSize: 12, color: inkFaint),
                                ),
                              ],
                            ),
                          ),
                          IconButton(
                            icon: Icon(Icons.delete_outline, size: 20, color: inkFaint),
                            onPressed: () => _delete(combo),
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

class _AddComboFormSheet extends StatefulWidget {
  const _AddComboFormSheet({required this.comboApi, required this.productApi});

  final ComboApi comboApi;
  final StoreProductApi productApi;

  @override
  State<_AddComboFormSheet> createState() => _AddComboFormSheetState();
}

class _ComponentRow {
  String? productId;
  double quantity = 1;
}

class _AddComboFormSheetState extends State<_AddComboFormSheet> {
  final _formKey = GlobalKey<FormState>();
  final _nameCtrl = TextEditingController();
  final _priceCtrl = TextEditingController();
  final List<_ComponentRow> _componentRows = [_ComponentRow(), _ComponentRow()];
  bool _saving = false;
  List<StoreOwnedProduct> _products = const [];
  bool _loadingOptions = true;

  @override
  void initState() {
    super.initState();
    _loadOptions();
  }

  Future<void> _loadOptions() async {
    try {
      final products = await widget.productApi.list(limit: 200);
      if (!mounted) return;
      setState(() {
        _products = products;
        _loadingOptions = false;
      });
    } catch (_) {
      if (mounted) setState(() => _loadingOptions = false);
    }
  }

  @override
  void dispose() {
    _nameCtrl.dispose();
    _priceCtrl.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (!_formKey.currentState!.validate()) return;
    final components = _componentRows
        .where((r) => r.productId != null)
        .map((r) => ComboComponentLine(productId: r.productId!, quantity: r.quantity))
        .toList();
    if (components.length < 2) {
      Fluttertoast.showToast(msg: context.trOnce('combos.componentsRequired'));
      return;
    }
    setState(() => _saving = true);
    try {
      await widget.comboApi.create(
        name: _nameCtrl.text.trim(),
        price: double.tryParse(_priceCtrl.text.trim()) ?? 0,
        components: components,
      );
      if (mounted) Navigator.pop(context, true);
    } on ApiException catch (e) {
      Fluttertoast.showToast(msg: e.message);
    } catch (_) {
      if (mounted) Fluttertoast.showToast(msg: context.trOnce('combos.createFailed'));
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.of(context).viewInsets.bottom),
      child: Container(
        constraints: BoxConstraints(maxHeight: MediaQuery.of(context).size.height * 0.9),
        decoration: BoxDecoration(
          color: context.theme.scaffoldBackgroundColor,
          borderRadius: const BorderRadius.vertical(top: Radius.circular(24)),
        ),
        padding: const EdgeInsets.fromLTRB(20, 20, 20, 24),
        child: _loadingOptions
            ? const SizedBox(
                height: 200, child: Center(child: CircularProgressIndicator()))
            : Form(
                key: _formKey,
                child: SingleChildScrollView(
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(context.tr('combos.newCombo'), style: context.headlineSmall),
                      const SizedBox(height: 16),
                      TextFormField(
                        controller: _nameCtrl,
                        autofocus: true,
                        textCapitalization: TextCapitalization.words,
                        decoration: InputDecoration(labelText: context.tr('combos.name')),
                        validator: (v) => (v == null || v.trim().isEmpty)
                            ? context.tr('combos.nameRequired')
                            : null,
                      ),
                      const SizedBox(height: 12),
                      TextFormField(
                        controller: _priceCtrl,
                        keyboardType: const TextInputType.numberWithOptions(decimal: true),
                        decoration: InputDecoration(labelText: context.tr('combos.price')),
                        validator: (v) {
                          if (v == null || v.trim().isEmpty) {
                            return context.tr('combos.priceRequired');
                          }
                          return double.tryParse(v.trim()) == null
                              ? context.tr('combos.priceInvalid')
                              : null;
                        },
                      ),
                      const SizedBox(height: 16),
                      Text(context.tr('combos.components'), style: context.bodyLargeW500),
                      const SizedBox(height: 8),
                      for (var i = 0; i < _componentRows.length; i++)
                        Padding(
                          padding: const EdgeInsets.only(bottom: 8),
                          child: Row(
                            children: [
                              Expanded(
                                flex: 3,
                                child: DropdownButtonFormField<String>(
                                  initialValue: _componentRows[i].productId,
                                  decoration:
                                      InputDecoration(labelText: context.tr('combos.product')),
                                  items: [
                                    for (final p in _products)
                                      DropdownMenuItem(value: p.id, child: Text(p.name)),
                                  ],
                                  onChanged: (v) =>
                                      setState(() => _componentRows[i].productId = v),
                                ),
                              ),
                              const SizedBox(width: 8),
                              Expanded(
                                flex: 2,
                                child: TextFormField(
                                  initialValue: _componentRows[i].quantity.toString(),
                                  keyboardType:
                                      const TextInputType.numberWithOptions(decimal: true),
                                  decoration:
                                      InputDecoration(labelText: context.tr('combos.qty')),
                                  onChanged: (v) => _componentRows[i].quantity =
                                      double.tryParse(v) ?? 1,
                                ),
                              ),
                              IconButton(
                                icon: const Icon(Icons.remove_circle_outline, size: 20),
                                onPressed: _componentRows.length > 2
                                    ? () => setState(() => _componentRows.removeAt(i))
                                    : null,
                              ),
                            ],
                          ),
                        ),
                      TextButton.icon(
                        onPressed: () => setState(() => _componentRows.add(_ComponentRow())),
                        icon: const Icon(Icons.add, size: 18),
                        label: Text(context.tr('combos.addLine')),
                      ),
                      const SizedBox(height: 12),
                      SizedBox(
                        width: double.infinity,
                        child: FilledButton(
                          onPressed: _saving ? null : _submit,
                          style: FilledButton.styleFrom(
                            backgroundColor: ColorConstant.accent,
                            padding: const EdgeInsets.symmetric(vertical: 14),
                          ),
                          child: Text(
                            _saving ? context.tr('combos.saving') : context.tr('common.save'),
                            style:
                                const TextStyle(fontWeight: FontWeight.w700, color: Colors.white),
                          ),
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
