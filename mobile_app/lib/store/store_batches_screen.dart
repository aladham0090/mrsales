import 'package:flutter/material.dart';
import 'package:fluttertoast/fluttertoast.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/api/api_exception.dart';
import 'package:mr_sales/api/batch_api.dart';
import 'package:mr_sales/api/item_api.dart';
import 'package:mr_sales/api/store_product_api.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/components/custom_appbar.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/l10n/app_strings.dart';
import 'package:mr_sales/state/auth_state.dart';

/// Store "Batches" screen (Items/Batches/Combos round): a batch is a recipe
/// of Item quantities that, when produced, are consumed and credited onto
/// one linked Product (e.g. tomato + vinegar + mushrooms -> 2 pizzas).
class StoreBatchesScreen extends StatefulWidget {
  const StoreBatchesScreen({super.key});

  @override
  State<StoreBatchesScreen> createState() => _StoreBatchesScreenState();
}

class _StoreBatchesScreenState extends State<StoreBatchesScreen> {
  BatchApi? _batchApi;
  ItemApi? _itemApi;
  StoreProductApi? _productApi;
  Future<List<StoreBatch>>? _future;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final client = context.read<AuthState>().client;
    _batchApi ??= BatchApi(client);
    _itemApi ??= ItemApi(client);
    _productApi ??= StoreProductApi(client);
    _future ??= _batchApi!.list();
  }

  Future<void> _reload() {
    final future = _batchApi!.list();
    setState(() => _future = future);
    return future;
  }

  Future<void> _openAddSheet() async {
    final created = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (_) => _AddBatchFormSheet(
        batchApi: _batchApi!,
        itemApi: _itemApi!,
        productApi: _productApi!,
      ),
    );
    if (created == true) {
      if (!mounted) return;
      Fluttertoast.showToast(msg: context.trOnce('batches.created'));
      await _reload();
    }
  }

  Future<void> _produce(StoreBatch batch) async {
    final runsCtrl = TextEditingController(text: '1');
    final runs = await showDialog<int>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(context.tr('batches.produceTitle')),
        content: TextField(
          controller: runsCtrl,
          keyboardType: TextInputType.number,
          decoration: InputDecoration(labelText: context.tr('batches.runs')),
          autofocus: true,
        ),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(context),
              child: Text(context.tr('common.cancel'))),
          TextButton(
            onPressed: () => Navigator.pop(context, int.tryParse(runsCtrl.text.trim()) ?? 1),
            child: Text(context.tr('batches.produce')),
          ),
        ],
      ),
    );
    if (runs == null || runs < 1) return;
    try {
      final result = await _batchApi!.produce(batch.id, runs: runs);
      if (!mounted) return;
      Fluttertoast.showToast(
        msg: context
            .trOnce('batches.producedMsg')
            .replaceFirst('{quantity}', result.outputQuantityProduced.toStringAsFixed(0)),
      );
      await _reload();
    } on ApiException catch (e) {
      Fluttertoast.showToast(msg: e.message);
    } catch (_) {
      if (!mounted) return;
      Fluttertoast.showToast(msg: context.trOnce('batches.produceFailed'));
    }
  }

  Future<void> _delete(StoreBatch batch) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(context.tr('batches.deleteQuestion')),
        content: Text(batch.name),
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
      await _batchApi!.delete(batch.id);
      await _reload();
    } on ApiException catch (e) {
      Fluttertoast.showToast(msg: e.message);
    } catch (_) {
      if (mounted) Fluttertoast.showToast(msg: context.trOnce('batches.deleteFailed'));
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
      appBar: CustomAppBar(title: context.tr('batches.title')),
      floatingActionButton: FloatingActionButton(
        onPressed: _openAddSheet,
        backgroundColor: ColorConstant.accent,
        child: const Icon(Icons.add, color: Colors.white),
      ),
      body: RefreshIndicator(
        onRefresh: _reload,
        child: FutureBuilder<List<StoreBatch>>(
          future: _future,
          builder: (context, snapshot) {
            if (snapshot.connectionState == ConnectionState.waiting) {
              return const Center(child: CircularProgressIndicator());
            }
            final batches = snapshot.data ?? const [];
            if (batches.isEmpty) {
              return ListView(
                children: [
                  const SizedBox(height: 60),
                  Center(
                    child: Text(
                      context.tr('batches.emptyHint'),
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
                for (final batch in batches)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 10),
                    child: Container(
                      padding: const EdgeInsets.all(14),
                      decoration: BoxDecoration(
                        color: surface,
                        border: Border.all(color: line),
                        borderRadius: BorderRadius.circular(18),
                      ),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(
                            children: [
                              Container(
                                width: 42,
                                height: 42,
                                decoration: BoxDecoration(
                                    color: ColorConstant.surface2,
                                    borderRadius: BorderRadius.circular(12)),
                                alignment: Alignment.center,
                                child: Icon(Icons.blender_outlined, size: 18, color: inkFaint),
                              ),
                              const SizedBox(width: 12),
                              Expanded(
                                child: Text(batch.name,
                                    style: TextStyle(
                                        fontSize: 13.5,
                                        fontWeight: FontWeight.w700,
                                        color: ink)),
                              ),
                              IconButton(
                                icon: Icon(Icons.delete_outline, size: 20, color: inkFaint),
                                onPressed: () => _delete(batch),
                              ),
                            ],
                          ),
                          const SizedBox(height: 8),
                          Text(
                            '${context.tr('batches.recipeLines')}: ${batch.recipe.length} · '
                            '${context.tr('batches.yields')}: ${batch.outputQuantity.toStringAsFixed(0)}',
                            style: TextStyle(fontSize: 12, color: inkFaint),
                          ),
                          const SizedBox(height: 10),
                          SizedBox(
                            width: double.infinity,
                            child: OutlinedButton.icon(
                              onPressed: batch.isActive ? () => _produce(batch) : null,
                              icon: const Icon(Icons.play_arrow_rounded, size: 18),
                              label: Text(context.tr('batches.produce')),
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
      ),
    );
  }
}

class _AddBatchFormSheet extends StatefulWidget {
  const _AddBatchFormSheet({
    required this.batchApi,
    required this.itemApi,
    required this.productApi,
  });

  final BatchApi batchApi;
  final ItemApi itemApi;
  final StoreProductApi productApi;

  @override
  State<_AddBatchFormSheet> createState() => _AddBatchFormSheetState();
}

class _RecipeRow {
  String? itemId;
  double quantity = 1;
}

class _AddBatchFormSheetState extends State<_AddBatchFormSheet> {
  final _formKey = GlobalKey<FormState>();
  final _nameCtrl = TextEditingController();
  final _outputQuantityCtrl = TextEditingController(text: '1');
  String? _outputProductId;
  final List<_RecipeRow> _recipeRows = [_RecipeRow()];
  bool _saving = false;
  List<StoreItem> _items = const [];
  List<StoreOwnedProduct> _products = const [];
  bool _loadingOptions = true;

  @override
  void initState() {
    super.initState();
    _loadOptions();
  }

  Future<void> _loadOptions() async {
    try {
      final items = await widget.itemApi.list();
      final products = await widget.productApi.list(limit: 200);
      if (!mounted) return;
      setState(() {
        _items = items;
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
    _outputQuantityCtrl.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (!_formKey.currentState!.validate()) return;
    if (_outputProductId == null) {
      Fluttertoast.showToast(msg: context.trOnce('batches.outputProductRequired'));
      return;
    }
    final recipe = _recipeRows
        .where((r) => r.itemId != null)
        .map((r) => BatchRecipeLine(itemId: r.itemId!, quantityRequired: r.quantity))
        .toList();
    if (recipe.isEmpty) {
      Fluttertoast.showToast(msg: context.trOnce('batches.recipeRequired'));
      return;
    }
    setState(() => _saving = true);
    try {
      await widget.batchApi.create(
        name: _nameCtrl.text.trim(),
        outputProductId: _outputProductId!,
        outputQuantity: double.tryParse(_outputQuantityCtrl.text.trim()) ?? 1,
        recipe: recipe,
      );
      if (mounted) Navigator.pop(context, true);
    } on ApiException catch (e) {
      Fluttertoast.showToast(msg: e.message);
    } catch (_) {
      if (mounted) Fluttertoast.showToast(msg: context.trOnce('batches.createFailed'));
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
                      Text(context.tr('batches.newBatch'), style: context.headlineSmall),
                      const SizedBox(height: 16),
                      TextFormField(
                        controller: _nameCtrl,
                        autofocus: true,
                        textCapitalization: TextCapitalization.words,
                        decoration: InputDecoration(labelText: context.tr('batches.name')),
                        validator: (v) => (v == null || v.trim().isEmpty)
                            ? context.tr('batches.nameRequired')
                            : null,
                      ),
                      const SizedBox(height: 12),
                      DropdownButtonFormField<String>(
                        initialValue: _outputProductId,
                        decoration:
                            InputDecoration(labelText: context.tr('batches.outputProduct')),
                        items: [
                          for (final p in _products)
                            DropdownMenuItem(value: p.id, child: Text(p.name)),
                        ],
                        onChanged: (v) => setState(() => _outputProductId = v),
                      ),
                      const SizedBox(height: 12),
                      TextFormField(
                        controller: _outputQuantityCtrl,
                        keyboardType: const TextInputType.numberWithOptions(decimal: true),
                        decoration: InputDecoration(labelText: context.tr('batches.outputQuantity')),
                      ),
                      const SizedBox(height: 16),
                      Text(context.tr('batches.recipe'), style: context.bodyLargeW500),
                      const SizedBox(height: 8),
                      for (var i = 0; i < _recipeRows.length; i++)
                        Padding(
                          padding: const EdgeInsets.only(bottom: 8),
                          child: Row(
                            children: [
                              Expanded(
                                flex: 3,
                                child: DropdownButtonFormField<String>(
                                  initialValue: _recipeRows[i].itemId,
                                  decoration:
                                      InputDecoration(labelText: context.tr('batches.item')),
                                  items: [
                                    for (final item in _items)
                                      DropdownMenuItem(value: item.id, child: Text(item.name)),
                                  ],
                                  onChanged: (v) => setState(() => _recipeRows[i].itemId = v),
                                ),
                              ),
                              const SizedBox(width: 8),
                              Expanded(
                                flex: 2,
                                child: TextFormField(
                                  initialValue: _recipeRows[i].quantity.toString(),
                                  keyboardType:
                                      const TextInputType.numberWithOptions(decimal: true),
                                  decoration:
                                      InputDecoration(labelText: context.tr('batches.qty')),
                                  onChanged: (v) => _recipeRows[i].quantity =
                                      double.tryParse(v) ?? 1,
                                ),
                              ),
                              IconButton(
                                icon: const Icon(Icons.remove_circle_outline, size: 20),
                                onPressed: _recipeRows.length > 1
                                    ? () => setState(() => _recipeRows.removeAt(i))
                                    : null,
                              ),
                            ],
                          ),
                        ),
                      TextButton.icon(
                        onPressed: () => setState(() => _recipeRows.add(_RecipeRow())),
                        icon: const Icon(Icons.add, size: 18),
                        label: Text(context.tr('batches.addLine')),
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
                            _saving ? context.tr('batches.saving') : context.tr('common.save'),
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
