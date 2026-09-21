import 'package:flutter/material.dart';
import 'package:fluttertoast/fluttertoast.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/api/category_api.dart';
import 'package:mr_sales/api/purchase_order_api.dart' show ImportFailure;
import 'package:mr_sales/api/store_product_api.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/components/custom_appbar.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/l10n/app_strings.dart';
import 'package:mr_sales/state/auth_state.dart';
import 'package:mr_sales/store/import_result_sheet.dart';
import 'package:mr_sales/store/product_photos_sheet.dart';
import 'package:mr_sales/store/store_batches_screen.dart';
import 'package:mr_sales/store/store_combos_screen.dart';
import 'package:mr_sales/theme.dart';

/// Store products list, scoped to one category (V1.0.0.7). Reached by
/// tapping a category on [StoreCategoriesScreen]; "+" creates a product
/// already filed under that category.
///
/// Three modes:
///  - [category] set        -> that category's products; new products get
///    its id.
///  - [uncategorised] true   -> products with no category; new products are
///    created without one.
///  - neither (legacy)       -> every product; used only if something still
///    pushes this screen bare.
class StoreProductsScreen extends StatefulWidget {
  const StoreProductsScreen({
    super.key,
    this.category,
    this.uncategorised = false,
    this.storeName,
    this.onOpenDrawer,
  });

  final Category? category;
  final bool uncategorised;

  /// Only used in the legacy bare mode where this screen is a bottom-nav
  /// tab rather than a pushed sub-screen.
  final String? storeName;
  final VoidCallback? onOpenDrawer;

  @override
  State<StoreProductsScreen> createState() => _StoreProductsScreenState();
}

class _StoreProductsScreenState extends State<StoreProductsScreen> {
  StoreProductApi? _api;
  Future<List<StoreOwnedProduct>>? _future;
  final _searchCtrl = TextEditingController();
  String _search = '';

  bool get _isDrillDown =>
      widget.category != null || widget.uncategorised;

  String _title(BuildContext context) =>
      widget.category?.name ??
      (widget.uncategorised
          ? context.tr('categories.uncategorised')
          : context.tr('products.title'));

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _api ??= StoreProductApi(context.read<AuthState>().client);
    _future ??= _load();
  }

  @override
  void dispose() {
    _searchCtrl.dispose();
    super.dispose();
  }

  Future<List<StoreOwnedProduct>> _load() => _api!.list(
        categoryId: widget.category?.id,
        uncategorised: widget.uncategorised,
      );

  Future<void> _reload() {
    final future = _load();
    setState(() {
      _future = future;
    });
    return future;
  }

  /// "+" first asks what kind of thing to add (Items/Batches/Combos round):
  /// a Product (this category's own flow, unchanged), a Batch (recipe -> a
  /// linked product), or a Combo (bundle of existing products). Batches and
  /// Combos are not filed under a category the way products are, so they
  /// open their own dedicated screens rather than a sheet here.
  Future<void> _openCreateSheet() async {
    final choice = await showModalBottomSheet<String>(
      context: context,
      backgroundColor: Colors.transparent,
      builder: (_) => const _AddChooserSheet(),
    );
    if (choice == null || !mounted) return;

    switch (choice) {
      case 'product':
        final createdMsg = context.trOnce('products.created');
        final created = await showModalBottomSheet<bool>(
          context: context,
          isScrollControlled: true,
          backgroundColor: Colors.transparent,
          builder: (_) => _ProductFormSheet(
            api: _api!,
            categoryId: widget.category?.id,
            categoryName: widget.category?.name,
          ),
        );
        if (created == true) {
          Fluttertoast.showToast(msg: createdMsg);
          await _reload();
        }
      case 'batch':
        await Navigator.push(
          context,
          MaterialPageRoute(builder: (_) => const StoreBatchesScreen()),
        );
      case 'combo':
        await Navigator.push(
          context,
          MaterialPageRoute(builder: (_) => const StoreCombosScreen()),
        );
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
    final deletedMsg = context.trOnce('products.deleted');
    try {
      await _api!.delete(product.id);
      Fluttertoast.showToast(msg: deletedMsg);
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

    final body = Column(
      children: [
        if (_isDrillDown)
          _DrillDownHeader(
            title: _title(context),
            onImport: _importProducts,
            surface: surface,
            line: line,
            ink: ink,
          )
        else
          _LegacyHeader(
            storeName: widget.storeName ?? 'Your store',
            onOpenDrawer: widget.onOpenDrawer ?? () {},
            onImport: _importProducts,
            surface: surface,
            line: line,
            ink: ink,
            inkFaint: inkFaint,
          ),
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
          child: TextField(
            controller: _searchCtrl,
            onChanged: (v) => setState(() => _search = v),
            decoration: InputDecoration(
              hintText: context.tr('products.searchProducts'),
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
                            Text(context.tr('products.loadFailed'),
                                style: TextStyle(color: inkFaint)),
                            const SizedBox(height: 12),
                            OutlinedButton(
                                onPressed: _reload,
                                child: Text(context.tr('common.retry'))),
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
                          widget.category != null
                              ? context.tr('products.noProductsInCategory')
                              : context.tr('products.noProductsYet'),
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
                          api: _api!,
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
    );

    return Scaffold(
      backgroundColor: _isDrillDown ? null : Colors.transparent,
      appBar: _isDrillDown ? CustomAppBar(title: _title(context)) : null,
      floatingActionButton: FloatingActionButton(
        onPressed: _openCreateSheet,
        backgroundColor: ColorConstant.accent,
        child: const Icon(Icons.add, color: Colors.white),
      ),
      body: _isDrillDown ? SafeArea(child: body) : SafeArea(child: body),
    );
  }
}

/// Header for the bare/legacy mode where this screen is a bottom-nav tab.
class _LegacyHeader extends StatelessWidget {
  const _LegacyHeader({
    required this.storeName,
    required this.onOpenDrawer,
    required this.onImport,
    required this.surface,
    required this.line,
    required this.ink,
    required this.inkFaint,
  });

  final String storeName;
  final VoidCallback onOpenDrawer;
  final VoidCallback onImport;
  final Color surface;
  final Color line;
  final Color ink;
  final Color inkFaint;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 6, 16, 6),
      child: Row(
        children: [
          InkWell(
            borderRadius: BorderRadius.circular(12),
            onTap: onOpenDrawer,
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
                Text(context.tr('products.title').toUpperCase(),
                    style: TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: inkFaint, letterSpacing: 0.4)),
                Text(storeName, style: AppTheme.headlineSmall.copyWith(color: ink, fontSize: 16)),
              ],
            ),
          ),
          _ImportButton(onImport: onImport, surface: surface, line: line, ink: ink),
        ],
      ),
    );
  }
}

/// Header for the drill-down mode (pushed from the categories list). The
/// CustomAppBar already shows the category name + back button, so this strip
/// only carries the import action.
class _DrillDownHeader extends StatelessWidget {
  const _DrillDownHeader({
    required this.title,
    required this.onImport,
    required this.surface,
    required this.line,
    required this.ink,
  });

  final String title;
  final VoidCallback onImport;
  final Color surface;
  final Color line;
  final Color ink;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 6, 16, 6),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.end,
        children: [
          _ImportButton(onImport: onImport, surface: surface, line: line, ink: ink),
        ],
      ),
    );
  }
}

class _ImportButton extends StatelessWidget {
  const _ImportButton({
    required this.onImport,
    required this.surface,
    required this.line,
    required this.ink,
  });

  final VoidCallback onImport;
  final Color surface;
  final Color line;
  final Color ink;

  @override
  Widget build(BuildContext context) {
    return InkWell(
      borderRadius: BorderRadius.circular(12),
      onTap: onImport,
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
    );
  }
}

class _ProductTile extends StatelessWidget {
  const _ProductTile({
    required this.product,
    required this.api,
    required this.surface,
    required this.line,
    required this.ink,
    required this.inkFaint,
    required this.onToggleActive,
    required this.onDelete,
  });

  final StoreOwnedProduct product;
  final StoreProductApi api;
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
            onPressed: () => showProductPhotosSheet(
              context,
              api: api,
              productId: product.id,
              productName: product.name,
            ),
            icon: Icon(Icons.photo_camera_outlined, size: 19, color: inkFaint),
            tooltip: context.tr('products.photos'),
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
        title: Text(context.tr('products.deleteQuestion')),
        content: Text(product.name),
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
    if (confirmed == true) onDelete();
  }
}

class _ProductFormSheet extends StatefulWidget {
  const _ProductFormSheet({
    required this.api,
    this.categoryId,
    this.categoryName,
  });

  final StoreProductApi api;
  final String? categoryId;
  final String? categoryName;

  @override
  State<_ProductFormSheet> createState() => _ProductFormSheetState();
}

class _ProductFormSheetState extends State<_ProductFormSheet> {
  final formKey = GlobalKey<FormState>();
  final nameCtrl = TextEditingController();
  final descriptionCtrl = TextEditingController();
  final skuCtrl = TextEditingController();
  final priceCtrl = TextEditingController();
  final unitNameCtrl = TextEditingController(text: 'piece');
  final lowStockCtrl = TextEditingController();
  final reorderPointCtrl = TextEditingController();
  bool _trackInventory = true;
  bool _submitting = false;

  @override
  void dispose() {
    nameCtrl.dispose();
    descriptionCtrl.dispose();
    skuCtrl.dispose();
    priceCtrl.dispose();
    unitNameCtrl.dispose();
    lowStockCtrl.dispose();
    reorderPointCtrl.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (!formKey.currentState!.validate()) return;
    setState(() => _submitting = true);
    try {
      final lowStockText = lowStockCtrl.text.trim();
      final reorderText = reorderPointCtrl.text.trim();
      await widget.api.create(
        name: nameCtrl.text.trim(),
        description: descriptionCtrl.text.trim().isEmpty ? null : descriptionCtrl.text.trim(),
        sku: skuCtrl.text.trim().isEmpty ? null : skuCtrl.text.trim(),
        price: double.parse(priceCtrl.text.trim()),
        unitName: unitNameCtrl.text.trim().isEmpty ? 'piece' : unitNameCtrl.text.trim(),
        categoryId: widget.categoryId,
        lowStockThreshold: lowStockText.isEmpty ? null : double.parse(lowStockText),
        reorderPoint: reorderText.isEmpty ? null : double.parse(reorderText),
        trackInventory: _trackInventory,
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
          child: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(context.tr('products.newProduct'), style: context.headlineSmall),
              if (widget.categoryName != null) ...[
                const SizedBox(height: 4),
                Text(widget.categoryName!,
                    style: TextStyle(fontSize: 12.5, color: ColorConstant.inkFaint)),
              ],
              const SizedBox(height: 16),
              TextFormField(
                controller: nameCtrl,
                decoration: InputDecoration(labelText: context.tr('products.name')),
                validator: (v) => (v == null || v.trim().isEmpty)
                    ? context.trOnce('auth.fieldRequired')
                    : null,
              ),
              const SizedBox(height: 12),
              TextFormField(
                controller: descriptionCtrl,
                decoration: InputDecoration(
                    labelText: context.tr('products.descriptionOptional')),
                maxLines: 2,
              ),
              const SizedBox(height: 12),
              TextFormField(
                controller: skuCtrl,
                decoration: InputDecoration(labelText: context.tr('products.skuOptional')),
              ),
              const SizedBox(height: 12),
              Row(
                children: [
                  Expanded(
                    child: TextFormField(
                      controller: priceCtrl,
                      decoration: InputDecoration(labelText: context.tr('products.price')),
                      keyboardType: const TextInputType.numberWithOptions(decimal: true),
                      validator: (v) {
                        if (v == null || v.trim().isEmpty) {
                          return context.trOnce('auth.fieldRequired');
                        }
                        if (double.tryParse(v.trim()) == null) return 'Invalid number';
                        return null;
                      },
                    ),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: TextFormField(
                      controller: unitNameCtrl,
                      decoration: InputDecoration(labelText: context.tr('products.unit')),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 12),
              SwitchListTile(
                contentPadding: EdgeInsets.zero,
                title: Text(context.tr('products.trackInventory'),
                    style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w600)),
                subtitle: Text(context.tr('products.trackInventoryHint'),
                    style: TextStyle(fontSize: 11.5, color: ColorConstant.inkFaint)),
                value: _trackInventory,
                activeThumbColor: ColorConstant.accent,
                onChanged: (v) => setState(() => _trackInventory = v),
              ),
              if (_trackInventory) ...[
                const SizedBox(height: 4),
                Row(
                  children: [
                    Expanded(
                      child: TextFormField(
                        controller: lowStockCtrl,
                        decoration:
                            InputDecoration(labelText: context.tr('products.lowStockThreshold')),
                        keyboardType: const TextInputType.numberWithOptions(decimal: true),
                        validator: (v) {
                          final t = v?.trim() ?? '';
                          if (t.isEmpty) return null;
                          return double.tryParse(t) == null ? 'Invalid number' : null;
                        },
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: TextFormField(
                        controller: reorderPointCtrl,
                        decoration:
                            InputDecoration(labelText: context.tr('products.reorderPoint')),
                        keyboardType: const TextInputType.numberWithOptions(decimal: true),
                        validator: (v) {
                          final t = v?.trim() ?? '';
                          if (t.isEmpty) return null;
                          return double.tryParse(t) == null ? 'Invalid number' : null;
                        },
                      ),
                    ),
                  ],
                ),
              ],
              const SizedBox(height: 20),
              SizedBox(
                width: double.infinity,
                height: 48,
                child: FilledButton(
                  onPressed: _submitting ? null : _submit,
                  child: Text(_submitting
                      ? context.tr('products.creating')
                      : context.tr('products.createProduct')),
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

/// The "+" chooser sheet: Product / Batch / Combo (Items/Batches/Combos
/// round). Items are deliberately not offered here — they are backroom raw
/// materials managed on their own screen, not something a category ever
/// contains.
class _AddChooserSheet extends StatelessWidget {
  const _AddChooserSheet();

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;
    final inkFaint = isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

    return Container(
      decoration: BoxDecoration(
        color: context.theme.scaffoldBackgroundColor,
        borderRadius: const BorderRadius.vertical(top: Radius.circular(24)),
      ),
      padding: const EdgeInsets.fromLTRB(20, 20, 20, 28),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(context.tr('products.addWhat'), style: context.headlineSmall),
          const SizedBox(height: 16),
          _ChooserTile(
            icon: Icons.shopping_bag_outlined,
            title: context.tr('products.addProduct'),
            subtitle: context.tr('products.addProductSub'),
            ink: ink,
            inkFaint: inkFaint,
            onTap: () => Navigator.pop(context, 'product'),
          ),
          const SizedBox(height: 10),
          _ChooserTile(
            icon: Icons.blender_outlined,
            title: context.tr('products.addBatch'),
            subtitle: context.tr('products.addBatchSub'),
            ink: ink,
            inkFaint: inkFaint,
            onTap: () => Navigator.pop(context, 'batch'),
          ),
          const SizedBox(height: 10),
          _ChooserTile(
            icon: Icons.inventory_2_outlined,
            title: context.tr('products.addCombo'),
            subtitle: context.tr('products.addComboSub'),
            ink: ink,
            inkFaint: inkFaint,
            onTap: () => Navigator.pop(context, 'combo'),
          ),
        ],
      ),
    );
  }
}

class _ChooserTile extends StatelessWidget {
  const _ChooserTile({
    required this.icon,
    required this.title,
    required this.subtitle,
    required this.ink,
    required this.inkFaint,
    required this.onTap,
  });

  final IconData icon;
  final String title;
  final String subtitle;
  final Color ink;
  final Color inkFaint;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final surface = isDark ? ColorConstant.bgDark2 : ColorConstant.surface;
    final line = isDark ? ColorConstant.bgDark2 : ColorConstant.line;

    return Material(
      color: surface,
      borderRadius: BorderRadius.circular(16),
      child: InkWell(
        borderRadius: BorderRadius.circular(16),
        onTap: onTap,
        child: Container(
          padding: const EdgeInsets.all(14),
          decoration: BoxDecoration(
            border: Border.all(color: line),
            borderRadius: BorderRadius.circular(16),
          ),
          child: Row(
            children: [
              Container(
                width: 42,
                height: 42,
                decoration: BoxDecoration(
                  color: ColorConstant.surface2,
                  borderRadius: BorderRadius.circular(12),
                ),
                child: Icon(icon, size: 20, color: ColorConstant.accent),
              ),
              const SizedBox(width: 14),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(title,
                        style: TextStyle(
                            fontSize: 14, fontWeight: FontWeight.w700, color: ink)),
                    Text(subtitle, style: TextStyle(fontSize: 12, color: inkFaint)),
                  ],
                ),
              ),
              Icon(Icons.chevron_right, color: inkFaint),
            ],
          ),
        ),
      ),
    );
  }
}
