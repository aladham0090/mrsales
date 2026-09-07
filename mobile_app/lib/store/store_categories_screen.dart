import 'package:flutter/material.dart';
import 'package:fluttertoast/fluttertoast.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/api/category_api.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/l10n/app_strings.dart';
import 'package:mr_sales/state/auth_state.dart';
import 'package:mr_sales/store/store_products_screen.dart';
import 'package:mr_sales/theme.dart';

/// Store "Categories" tab (V1.0.0.7, was "Products"). The owner creates a
/// category first, then taps into it to manage the products filed under it.
/// A pinned "Uncategorised" row keeps products with no category reachable.
class StoreCategoriesScreen extends StatefulWidget {
  const StoreCategoriesScreen({
    super.key,
    required this.storeName,
    required this.onOpenDrawer,
  });

  final String storeName;
  final VoidCallback onOpenDrawer;

  @override
  State<StoreCategoriesScreen> createState() => _StoreCategoriesScreenState();
}

class _StoreCategoriesScreenState extends State<StoreCategoriesScreen> {
  CategoryApi? _api;
  Future<List<Category>>? _future;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _api ??= CategoryApi(context.read<AuthState>().client);
    _future ??= _api!.list();
  }

  Future<void> _reload() {
    final future = _api!.list();
    setState(() => _future = future);
    return future;
  }

  Future<void> _openCreateDialog() async {
    final createdMsg = context.trOnce('categories.created');
    final name = await _promptForName(title: context.trOnce('categories.newCategory'));
    if (name == null || name.isEmpty) return;
    try {
      await _api!.create(name: name);
      Fluttertoast.showToast(msg: createdMsg);
      await _reload();
    } catch (e) {
      Fluttertoast.showToast(msg: "Couldn't create the category.");
    }
  }

  Future<void> _rename(Category category) async {
    final name = await _promptForName(
      title: context.trOnce('categories.renameCategory'),
      initial: category.name,
    );
    if (name == null || name.isEmpty || name == category.name) return;
    try {
      await _api!.update(category.id, name: name);
      await _reload();
    } catch (e) {
      Fluttertoast.showToast(msg: "Couldn't rename the category.");
    }
  }

  Future<void> _delete(Category category) async {
    final deletedMsg = context.trOnce('categories.deleted');
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(context.tr('categories.deleteQuestion')),
        content: Text(
          '${category.name} — ${context.tr('categories.deleteBody')}',
        ),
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
    if (confirmed != true) return;
    try {
      await _api!.delete(category.id);
      Fluttertoast.showToast(msg: deletedMsg);
      await _reload();
    } catch (e) {
      Fluttertoast.showToast(msg: "Couldn't delete the category.");
    }
  }

  Future<String?> _promptForName({required String title, String? initial}) {
    final ctrl = TextEditingController(text: initial ?? '');
    return showDialog<String>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(title),
        content: TextField(
          controller: ctrl,
          autofocus: true,
          textCapitalization: TextCapitalization.words,
          decoration: InputDecoration(labelText: context.tr('categories.categoryName')),
          onSubmitted: (v) => Navigator.pop(context, v.trim()),
        ),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(context),
              child: Text(context.tr('common.cancel'))),
          TextButton(
            onPressed: () => Navigator.pop(context, ctrl.text.trim()),
            child: Text(context.tr('common.save')),
          ),
        ],
      ),
    );
  }

  void _openCategory(Category category) {
    Navigator.push(
      context,
      MaterialPageRoute(
        builder: (_) => StoreProductsScreen(category: category),
      ),
    );
  }

  void _openUncategorised() {
    Navigator.push(
      context,
      MaterialPageRoute(
        builder: (_) => const StoreProductsScreen(uncategorised: true),
      ),
    );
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
          onPressed: _openCreateDialog,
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
                        Text(context.tr('categories.title').toUpperCase(),
                            style: TextStyle(
                                fontSize: 11,
                                fontWeight: FontWeight.w600,
                                color: inkFaint,
                                letterSpacing: 0.4)),
                        Text(widget.storeName,
                            style: AppTheme.headlineSmall.copyWith(color: ink, fontSize: 16)),
                      ],
                    ),
                  ),
                  const SizedBox(width: 38),
                ],
              ),
            ),
            Expanded(
              child: RefreshIndicator(
                onRefresh: _reload,
                child: FutureBuilder<List<Category>>(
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
                                Text(context.tr('categories.loadFailed'),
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
                    final categories = snapshot.data ?? const [];
                    return ListView(
                      padding: const EdgeInsets.fromLTRB(20, 12, 20, 90),
                      children: [
                        _UncategorisedTile(
                          surface: surface,
                          line: line,
                          ink: ink,
                          inkFaint: inkFaint,
                          onTap: _openUncategorised,
                        ),
                        const SizedBox(height: 10),
                        if (categories.isEmpty)
                          Padding(
                            padding: const EdgeInsets.only(top: 48),
                            child: Center(
                              child: Text(
                                context.tr('categories.emptyHint'),
                                style: TextStyle(color: inkFaint),
                                textAlign: TextAlign.center,
                              ),
                            ),
                          )
                        else
                          for (final category in categories)
                            Padding(
                              padding: const EdgeInsets.only(bottom: 10),
                              child: _CategoryTile(
                                category: category,
                                surface: surface,
                                line: line,
                                ink: ink,
                                inkFaint: inkFaint,
                                onTap: () => _openCategory(category),
                                onRename: () => _rename(category),
                                onDelete: () => _delete(category),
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

class _UncategorisedTile extends StatelessWidget {
  const _UncategorisedTile({
    required this.surface,
    required this.line,
    required this.ink,
    required this.inkFaint,
    required this.onTap,
  });

  final Color surface;
  final Color line;
  final Color ink;
  final Color inkFaint;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return InkWell(
      borderRadius: BorderRadius.circular(18),
      onTap: onTap,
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
              decoration: BoxDecoration(color: ColorConstant.surface2, borderRadius: BorderRadius.circular(12)),
              alignment: Alignment.center,
              child: Icon(Icons.inbox_outlined, size: 18, color: inkFaint),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Text(context.tr('categories.uncategorised'),
                  style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.w700, color: ink)),
            ),
            Icon(Icons.chevron_right_rounded, size: 20, color: inkFaint),
          ],
        ),
      ),
    );
  }
}

class _CategoryTile extends StatelessWidget {
  const _CategoryTile({
    required this.category,
    required this.surface,
    required this.line,
    required this.ink,
    required this.inkFaint,
    required this.onTap,
    required this.onRename,
    required this.onDelete,
  });

  final Category category;
  final Color surface;
  final Color line;
  final Color ink;
  final Color inkFaint;
  final VoidCallback onTap;
  final VoidCallback onRename;
  final VoidCallback onDelete;

  @override
  Widget build(BuildContext context) {
    return InkWell(
      borderRadius: BorderRadius.circular(18),
      onTap: onTap,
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
              decoration: BoxDecoration(color: ColorConstant.surface2, borderRadius: BorderRadius.circular(12)),
              alignment: Alignment.center,
              child: Icon(Icons.category_outlined, size: 18, color: inkFaint),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Text(category.name,
                  style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.w700, color: ink),
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis),
            ),
            PopupMenuButton<String>(
              icon: Icon(Icons.more_vert_rounded, size: 19, color: inkFaint),
              onSelected: (v) {
                if (v == 'rename') onRename();
                if (v == 'delete') onDelete();
              },
              itemBuilder: (context) => [
                PopupMenuItem(value: 'rename', child: Text(context.tr('categories.rename'))),
                PopupMenuItem(value: 'delete', child: Text(context.tr('common.delete'))),
              ],
            ),
            Icon(Icons.chevron_right_rounded, size: 20, color: inkFaint),
          ],
        ),
      ),
    );
  }
}
