import 'package:flutter/material.dart';
import 'package:fluttertoast/fluttertoast.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/api/purchase_order_api.dart' show ImportFailure;
import 'package:mr_sales/api/store_product_api.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/state/auth_state.dart';
import 'package:mr_sales/store/import_result_sheet.dart';
import 'package:mr_sales/theme.dart';

/// Store Products tab: the caller's own catalog (Section 9/10 store-side
/// CRUD), including inactive products so the owner can reactivate them.
class StoreProductsScreen extends StatefulWidget {
  const StoreProductsScreen({
    super.key,
    required this.storeName,
    required this.onOpenDrawer,
  });

  final String storeName;
  final VoidCallback onOpenDrawer;

  @override
  State<StoreProductsScreen> createState() => _StoreProductsScreenState();
}

class _StoreProductsScreenState extends State<StoreProductsScreen> {
  StoreProductApi? _api;
  Future<List<StoreOwnedProduct>>? _future;
  final _searchCtrl = TextEditingController();
  String _search = '';

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _api ??= StoreProductApi(context.read<AuthState>().client);
    _future ??= _api!.list();
  }

  @override
  void dispose() {
    _searchCtrl.dispose();
    super.dispose();
  }

  Future<void> _reload() {
    final future = _api!.list();
    setState(() {
      _future = future;
    });
    return future;
  }

  Future<void> _openCreateSheet() async {
    final created = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (_) => _ProductFormSheet(api: _api!),
    );
    if (created == true) {
      Fluttertoast.showToast(msg: 'Product created');
      await _reload();
    }
  }

  Future<void> _toggleActive(StoreOwnedProduct product) async {
    try {
      await _api!.update(product.id, isActive: !product.isActive);
      await _reload();
    } catch (e) {
      Fluttertoast.showToast(msg: "Couldn't update the product.");
    }
  }

  Future<void> _delete(StoreOwnedProduct product) async {
    try {
      await _api!.delete(product.id);
      Fluttertoast.showToast(msg: 'Product deleted');
      await _reload();
    } catch (e) {
      Fluttertoast.showToast(msg: "Couldn't delete the product.");
    }
  }

  Future<void> _importProducts() async {
    final picked = await pickImportFile();
    if (picked == null) return;
    try {
      final created = await _api!.importProducts(
        filename: picked.name,
        bytes: picked.bytes,
      );
      Fluttertoast.showToast(msg: '${created.length} product(s) imported');
      await _reload();
    } on ImportFailure catch (failure) {
      if (!mounted) return;
      await showImportFailureSheet(context, failure);
    } catch (e) {
      Fluttertoast.showToast(msg: "Couldn't import that file.");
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
        floatingActionButton: FloatingActionButton(
          onPressed: _openCreateSheet,
          backgroundColor: ColorConstant.accent,
          child: const Icon(Icons.add, color: Colors.white),
        ),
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
                        Text('PRODUCTS',
                            style: TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: inkFaint, letterSpacing: 0.4)),
                        Text(widget.storeName, style: AppTheme.headlineSmall.copyWith(color: ink, fontSize: 16)),
                      ],
                    ),
                  ),
                  InkWell(
                    borderRadius: BorderRadius.circular(12),
                    onTap: _importProducts,
                    child: Container(
                      width: 38,
                      height: 38,
                      decoration: BoxDecoration(
                        color: surface,
                        border: Border.all(color: line),
                        borderRadius: BorderRadius.circular(12),
                      ),
                      child: Icon(Icons.upload_file_outlined, size: 17, color: ink),
                    ),
                  ),
                ],
              ),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
              child: TextField(
                controller: _searchCtrl,
                onChanged: (v) => setState(() => _search = v),
                decoration: InputDecoration(
                  hintText: 'Search your products',
                  hintStyle: TextStyle(color: inkFaint, fontSize: 13),
                  prefixIcon: Icon(Icons.search_rounded, size: 19, color: inkFaint),
                  suffixIcon: _search.isEmpty
                      ? null
                      : IconButton(
                          icon: Icon(Icons.close_rounded, size: 18, color: inkFaint),
                          onPressed: () => setState(() {
                            _searchCtrl.clear();
                            _search = '';
                          }),
                        ),
                  filled: true,
                  fillColor: surface,
                  contentPadding: const EdgeInsets.symmetric(vertical: 0, horizontal: 12),
                  border: OutlineInputBorder(
                    borderRadius: BorderRadius.circular(12),
                    borderSide: BorderSide(color: line),
                  ),
                  enabledBorder: OutlineInputBorder(
                    borderRadius: BorderRadius.circular(12),
                    borderSide: BorderSide(color: line),
                  ),
                ),
              ),
            ),
            Expanded(
              child: RefreshIndicator(
                onRefresh: _reload,
                child: FutureBuilder<List<StoreOwnedProduct>>(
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
                                Text("Couldn't load products.", style: TextStyle(color: inkFaint)),
                                const SizedBox(height: 12),
                                OutlinedButton(onPressed: _reload, child: const Text('Retry')),
                              ],
                            ),
                          ),
                        ],
                      );
                    }
                    final allProducts = snapshot.data ?? const [];
                    final query = _search.trim().toLowerCase();
                    final products = query.isEmpty
                        ? allProducts
                        : allProducts
                            .where((p) => p.name.toLowerCase().contains(query))
                            .toList();
                    if (allProducts.isEmpty) {
                      return ListView(
                        children: [
                          const SizedBox(height: 60),
                          Center(
                            child: Text(
                              'No products yet. Tap + to add one.',
                              style: TextStyle(color: inkFaint),
                              textAlign: TextAlign.center,
                            ),
                          ),
                        ],
                      );
                    }
                    if (products.isEmpty) {
                      return ListView(
                        children: [
                          const SizedBox(height: 60),
                          Center(
                            child: Text(
                              'No products match "$_search".',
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
                        for (final product in products)
                          Padding(
                            padding: const EdgeInsets.only(bottom: 10),
                            child: _ProductTile(
                              product: product,
                              surface: surface,
                              line: line,
                              ink: ink,
                              inkFaint: inkFaint,
                              onToggleActive: () => _toggleActive(product),
                              onDelete: () => _delete(product),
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

class _ProductTile extends StatelessWidget {
  const _ProductTile({
    required this.product,
    required this.surface,
    required this.line,
    required this.ink,
    required this.inkFaint,
    required this.onToggleActive,
    required this.onDelete,
  });

  final StoreOwnedProduct product;
  final Color surface;
  final Color line;
  final Color ink;
  final Color inkFaint;
  final VoidCallback onToggleActive;
  final VoidCallback onDelete;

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
          Container(
            width: 42,
            height: 42,
            decoration: BoxDecoration(color: ColorConstant.surface2, borderRadius: BorderRadius.circular(12)),
            alignment: Alignment.center,
            child: Icon(Icons.inventory_2_outlined, size: 18, color: inkFaint),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(product.name,
                    style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.w700, color: ink),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis),
                const SizedBox(height: 1),
                Text('${product.formattedPrice} · per ${product.unitName}',
                    style: TextStyle(fontSize: 12, color: inkFaint)),
              ],
            ),
          ),
          IconButton(
            onPressed: onToggleActive,
            icon: Icon(
              product.isActive ? Icons.visibility_outlined : Icons.visibility_off_outlined,
              size: 19,
              color: product.isActive ? ColorConstant.good : inkFaint,
            ),
            tooltip: product.isActive ? 'Active - tap to deactivate' : 'Inactive - tap to activate',
          ),
          IconButton(
            onPressed: () => _confirmDelete(context),
            icon: const Icon(Icons.delete_outline_rounded, size: 19, color: Colors.redAccent),
          ),
        ],
      ),
    );
  }

  Future<void> _confirmDelete(BuildContext context) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Delete product?'),
        content: Text('Remove "${product.name}" from your catalog.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Cancel')),
          TextButton(onPressed: () => Navigator.pop(context, true), child: const Text('Delete')),
        ],
      ),
    );
    if (confirmed == true) onDelete();
  }
}

class _ProductFormSheet extends StatefulWidget {
  const _ProductFormSheet({required this.api});

  final StoreProductApi api;

  @override
  State<_ProductFormSheet> createState() => _ProductFormSheetState();
}

class _ProductFormSheetState extends State<_ProductFormSheet> {
  final formKey = GlobalKey<FormState>();
  final nameCtrl = TextEditingController();
  final descriptionCtrl = TextEditingController();
  final priceCtrl = TextEditingController();
  final unitNameCtrl = TextEditingController(text: 'piece');
  bool _submitting = false;

  @override
  void dispose() {
    nameCtrl.dispose();
    descriptionCtrl.dispose();
    priceCtrl.dispose();
    unitNameCtrl.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (!formKey.currentState!.validate()) return;
    setState(() => _submitting = true);
    try {
      await widget.api.create(
        name: nameCtrl.text.trim(),
        description: descriptionCtrl.text.trim().isEmpty ? null : descriptionCtrl.text.trim(),
        price: double.parse(priceCtrl.text.trim()),
        unitName: unitNameCtrl.text.trim().isEmpty ? 'piece' : unitNameCtrl.text.trim(),
      );
      if (!mounted) return;
      Navigator.pop(context, true);
    } catch (e) {
      if (!mounted) return;
      Fluttertoast.showToast(msg: "Couldn't create the product.");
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
        child: Form(
          key: formKey,
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text('New product', style: context.headlineSmall),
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
                    child: TextFormField(
                      controller: priceCtrl,
                      decoration: const InputDecoration(labelText: 'Price'),
                      keyboardType: const TextInputType.numberWithOptions(decimal: true),
                      validator: (v) {
                        if (v == null || v.trim().isEmpty) return 'Required';
                        if (double.tryParse(v.trim()) == null) return 'Invalid number';
                        return null;
                      },
                    ),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: TextFormField(
                      controller: unitNameCtrl,
                      decoration: const InputDecoration(labelText: 'Unit (e.g. kg, piece)'),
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
                  child: Text(_submitting ? 'Creating...' : 'Create product'),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
