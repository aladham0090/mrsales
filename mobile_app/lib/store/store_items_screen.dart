import 'package:flutter/material.dart';
import 'package:fluttertoast/fluttertoast.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/api/api_exception.dart';
import 'package:mr_sales/api/item_api.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/components/custom_appbar.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/l10n/app_strings.dart';
import 'package:mr_sales/state/auth_state.dart';

/// Store "Items" screen (Items/Batches/Combos round): internal raw materials
/// (e.g. tomato, vinegar) that are never sold to a customer and never
/// discountable — they exist only to be consumed by a Batch recipe. Reached
/// from the store drawer, not from the customer-facing Categories tree.
class StoreItemsScreen extends StatefulWidget {
  const StoreItemsScreen({super.key});

  @override
  State<StoreItemsScreen> createState() => _StoreItemsScreenState();
}

class _StoreItemsScreenState extends State<StoreItemsScreen> {
  ItemApi? _api;
  Future<List<StoreItem>>? _future;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _api ??= ItemApi(context.read<AuthState>().client);
    _future ??= _api!.list();
  }

  Future<void> _reload() {
    final future = _api!.list();
    setState(() => _future = future);
    return future;
  }

  Future<void> _openAddSheet() async {
    final added = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (_) => _AddItemFormSheet(api: _api!),
    );
    if (added == true) {
      if (!mounted) return;
      Fluttertoast.showToast(msg: context.trOnce('items.created'));
      await _reload();
    }
  }

  Future<void> _delete(StoreItem item) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(context.tr('items.deleteQuestion')),
        content: Text(item.name),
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
      await _api!.delete(item.id);
      await _reload();
    } on ApiException catch (e) {
      Fluttertoast.showToast(msg: e.message);
    } catch (_) {
      if (mounted) Fluttertoast.showToast(msg: context.trOnce('items.deleteFailed'));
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
      appBar: CustomAppBar(title: context.tr('items.title')),
      floatingActionButton: FloatingActionButton(
        onPressed: _openAddSheet,
        backgroundColor: ColorConstant.accent,
        child: const Icon(Icons.add, color: Colors.white),
      ),
      body: RefreshIndicator(
        onRefresh: _reload,
        child: FutureBuilder<List<StoreItem>>(
          future: _future,
          builder: (context, snapshot) {
            if (snapshot.connectionState == ConnectionState.waiting) {
              return const Center(child: CircularProgressIndicator());
            }
            final items = snapshot.data ?? const [];
            if (items.isEmpty) {
              return ListView(
                children: [
                  const SizedBox(height: 60),
                  Center(
                    child: Text(
                      context.tr('items.emptyHint'),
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
                for (final item in items)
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
                            child: Icon(Icons.kitchen_outlined, size: 18, color: inkFaint),
                          ),
                          const SizedBox(width: 12),
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(item.name,
                                    style: TextStyle(
                                        fontSize: 13.5, fontWeight: FontWeight.w700, color: ink)),
                                Text(
                                  '${context.tr('items.stock')}: ${item.formattedStock}',
                                  style: TextStyle(fontSize: 12, color: inkFaint),
                                ),
                              ],
                            ),
                          ),
                          IconButton(
                            icon: Icon(Icons.delete_outline, size: 20, color: inkFaint),
                            onPressed: () => _delete(item),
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

class _AddItemFormSheet extends StatefulWidget {
  const _AddItemFormSheet({required this.api});

  final ItemApi api;

  @override
  State<_AddItemFormSheet> createState() => _AddItemFormSheetState();
}

class _AddItemFormSheetState extends State<_AddItemFormSheet> {
  final _formKey = GlobalKey<FormState>();
  final _nameCtrl = TextEditingController();
  final _unitNameCtrl = TextEditingController(text: 'piece');
  final _unitQuantityCtrl = TextEditingController(text: '1');
  final _costPriceCtrl = TextEditingController();
  bool _saving = false;

  @override
  void dispose() {
    _nameCtrl.dispose();
    _unitNameCtrl.dispose();
    _unitQuantityCtrl.dispose();
    _costPriceCtrl.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (!_formKey.currentState!.validate()) return;
    setState(() => _saving = true);
    try {
      await widget.api.create(
        name: _nameCtrl.text.trim(),
        unitQuantity: double.tryParse(_unitQuantityCtrl.text.trim()) ?? 1,
        unitName: _unitNameCtrl.text.trim().isEmpty ? 'piece' : _unitNameCtrl.text.trim(),
        costPrice: _costPriceCtrl.text.trim().isEmpty
            ? null
            : double.tryParse(_costPriceCtrl.text.trim()),
      );
      if (mounted) Navigator.pop(context, true);
    } on ApiException catch (e) {
      Fluttertoast.showToast(msg: e.message);
    } catch (_) {
      if (mounted) Fluttertoast.showToast(msg: context.trOnce('items.createFailed'));
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.of(context).viewInsets.bottom),
      child: Container(
        constraints: BoxConstraints(maxHeight: MediaQuery.of(context).size.height * 0.85),
        decoration: BoxDecoration(
          color: context.theme.scaffoldBackgroundColor,
          borderRadius: const BorderRadius.vertical(top: Radius.circular(24)),
        ),
        padding: const EdgeInsets.fromLTRB(20, 20, 20, 24),
        child: Form(
          key: _formKey,
          child: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(context.tr('items.newItem'), style: context.headlineSmall),
                const SizedBox(height: 16),
                TextFormField(
                  controller: _nameCtrl,
                  autofocus: true,
                  textCapitalization: TextCapitalization.words,
                  decoration: InputDecoration(labelText: context.tr('items.name')),
                  validator: (v) =>
                      (v == null || v.trim().isEmpty) ? context.tr('items.nameRequired') : null,
                ),
                const SizedBox(height: 12),
                Row(
                  children: [
                    Expanded(
                      child: TextFormField(
                        controller: _unitQuantityCtrl,
                        keyboardType: const TextInputType.numberWithOptions(decimal: true),
                        decoration: InputDecoration(labelText: context.tr('items.unitQuantity')),
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: TextFormField(
                        controller: _unitNameCtrl,
                        decoration: InputDecoration(labelText: context.tr('items.unitName')),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 12),
                TextFormField(
                  controller: _costPriceCtrl,
                  keyboardType: const TextInputType.numberWithOptions(decimal: true),
                  decoration: InputDecoration(labelText: context.tr('items.costPriceOptional')),
                ),
                const SizedBox(height: 20),
                SizedBox(
                  width: double.infinity,
                  child: FilledButton(
                    onPressed: _saving ? null : _submit,
                    style: FilledButton.styleFrom(
                      backgroundColor: ColorConstant.accent,
                      padding: const EdgeInsets.symmetric(vertical: 14),
                    ),
                    child: Text(
                      _saving ? context.tr('items.saving') : context.tr('common.save'),
                      style: const TextStyle(fontWeight: FontWeight.w700, color: Colors.white),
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
