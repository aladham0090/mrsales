import 'package:flutter/material.dart';
import 'package:fluttertoast/fluttertoast.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/api/api_exception.dart';
import 'package:mr_sales/api/supplier_api.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/components/custom_appbar.dart';
import 'package:mr_sales/l10n/app_strings.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/state/auth_state.dart';
import 'package:mr_sales/store/store_supplier_report_screen.dart';

/// Supplier management: the businesses this store buys stock from. Suppliers
/// are store-scoped and never sign in - the owner keeps their records here.
///
/// Deactivation is a soft delete: purchase orders point at suppliers and that
/// history has to keep resolving, so a supplier is never hard-deleted.
class StoreSuppliersScreen extends StatefulWidget {
  const StoreSuppliersScreen({super.key});

  @override
  State<StoreSuppliersScreen> createState() => _StoreSuppliersScreenState();
}

class _StoreSuppliersScreenState extends State<StoreSuppliersScreen> {
  SupplierApi? _api;
  Future<List<Supplier>>? _future;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _api ??= SupplierApi(context.read<AuthState>().client);
    _future ??= _api!.list();
  }

  Future<void> _reload() {
    final future = _api!.list();
    setState(() {
      _future = future;
    });
    return future;
  }

  Future<void> _openForm({Supplier? existing}) async {
    final saved = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (_) => _SupplierFormSheet(api: _api!, existing: existing),
    );
    if (saved == true) {
      Fluttertoast.showToast(
        msg: existing == null ? 'Supplier created' : 'Supplier updated',
      );
      await _reload();
    }
  }

  Future<void> _deactivate(Supplier supplier) async {
    try {
      await _api!.deactivate(supplier.id);
      Fluttertoast.showToast(msg: 'Supplier deactivated');
      await _reload();
    } on ApiException catch (e) {
      Fluttertoast.showToast(msg: e.message);
    } on ApiConnectionException catch (e) {
      Fluttertoast.showToast(msg: e.message);
    } catch (e) {
      Fluttertoast.showToast(msg: "Couldn't deactivate that supplier.");
    }
  }

  /// Reactivating is an ordinary PATCH - there is no dedicated route, matching
  /// how the products screen flips `is_active` back on.
  Future<void> _reactivate(Supplier supplier) async {
    try {
      await _api!.update(supplier.id, isActive: true);
      Fluttertoast.showToast(msg: 'Supplier reactivated');
      await _reload();
    } on ApiException catch (e) {
      Fluttertoast.showToast(msg: e.message);
    } on ApiConnectionException catch (e) {
      Fluttertoast.showToast(msg: e.message);
    } catch (e) {
      Fluttertoast.showToast(msg: "Couldn't reactivate that supplier.");
    }
  }

  void _openSpendReport() {
    Navigator.push(
      context,
      MaterialPageRoute(builder: (_) => const StoreSupplierReportScreen()),
    );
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
        title: context.tr('suppliers.title'),
        actions: [
          IconButton(
            onPressed: _openSpendReport,
            icon: Icon(Icons.insights_outlined, size: 20, color: ink),
            tooltip: 'View spend report',
          ),
        ],
      ),
      floatingActionButton: FloatingActionButton(
        onPressed: () => _openForm(),
        backgroundColor: ColorConstant.accent,
        child: const Icon(Icons.add, color: Colors.white),
      ),
      body: RefreshIndicator(
        onRefresh: _reload,
        child: FutureBuilder<List<Supplier>>(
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
            final suppliers = snapshot.data ?? const [];
            if (suppliers.isEmpty) {
              return ListView(
                children: [
                  const SizedBox(height: 60),
                  Center(
                    child: Text(
                      context.tr('suppliers.none'),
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
                _SpendReportLink(
                  onTap: _openSpendReport,
                  surface: surface,
                  line: line,
                  ink: ink,
                  inkFaint: inkFaint,
                ),
                const SizedBox(height: 12),
                for (final supplier in suppliers)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 10),
                    child: _SupplierTile(
                      supplier: supplier,
                      surface: surface,
                      line: line,
                      ink: ink,
                      inkFaint: inkFaint,
                      onEdit: () => _openForm(existing: supplier),
                      onDeactivate: () => _deactivate(supplier),
                      onReactivate: () => _reactivate(supplier),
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

/// Keeps the read-only spend report reachable now that "Suppliers" in the
/// drawer opens management rather than the report.
class _SpendReportLink extends StatelessWidget {
  const _SpendReportLink({
    required this.onTap,
    required this.surface,
    required this.line,
    required this.ink,
    required this.inkFaint,
  });

  final VoidCallback onTap;
  final Color surface;
  final Color line;
  final Color ink;
  final Color inkFaint;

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
          child: Row(
            children: [
              Icon(Icons.insights_outlined, size: 19, color: ColorConstant.accent),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text('Supplier spend report',
                        style: TextStyle(
                            fontSize: 13.5,
                            fontWeight: FontWeight.w700,
                            color: ink)),
                    const SizedBox(height: 1),
                    Text('What you spend per supplier and what you still owe',
                        style: TextStyle(fontSize: 12, color: inkFaint),
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis),
                  ],
                ),
              ),
              Icon(Icons.chevron_right_rounded, size: 20, color: inkFaint),
            ],
          ),
        ),
      ),
    );
  }
}

class _SupplierTile extends StatelessWidget {
  const _SupplierTile({
    required this.supplier,
    required this.surface,
    required this.line,
    required this.ink,
    required this.inkFaint,
    required this.onEdit,
    required this.onDeactivate,
    required this.onReactivate,
  });

  final Supplier supplier;
  final Color surface;
  final Color line;
  final Color ink;
  final Color inkFaint;
  final VoidCallback onEdit;
  final VoidCallback onDeactivate;
  final VoidCallback onReactivate;

  @override
  Widget build(BuildContext context) {
    final subtitle = _subtitle();
    return Material(
      color: surface,
      borderRadius: BorderRadius.circular(18),
      child: InkWell(
        borderRadius: BorderRadius.circular(18),
        onTap: onEdit,
        child: Container(
          padding: const EdgeInsets.all(14),
          decoration: BoxDecoration(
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
                child: Icon(Icons.local_shipping_outlined,
                    size: 18, color: inkFaint),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Flexible(
                          child: Text(supplier.name,
                              style: TextStyle(
                                  fontSize: 13.5,
                                  fontWeight: FontWeight.w700,
                                  color: ink),
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis),
                        ),
                        if (!supplier.isActive) ...[
                          const SizedBox(width: 8),
                          _Badge(
                            label: 'Inactive',
                            color: inkFaint,
                          ),
                        ],
                      ],
                    ),
                    if (subtitle != null) ...[
                      const SizedBox(height: 1),
                      Text(subtitle,
                          style: TextStyle(fontSize: 12, color: inkFaint),
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis),
                    ],
                  ],
                ),
              ),
              IconButton(
                onPressed: supplier.isActive
                    ? () => _confirmDeactivate(context)
                    : onReactivate,
                icon: Icon(
                  supplier.isActive
                      ? Icons.visibility_outlined
                      : Icons.visibility_off_outlined,
                  size: 19,
                  color: supplier.isActive ? ColorConstant.good : inkFaint,
                ),
                tooltip: supplier.isActive
                    ? 'Active - tap to deactivate'
                    : 'Inactive - tap to reactivate',
              ),
            ],
          ),
        ),
      ),
    );
  }

  String? _subtitle() {
    final parts = <String>[
      if (supplier.contactPerson != null && supplier.contactPerson!.isNotEmpty)
        supplier.contactPerson!,
      if (supplier.phone != null && supplier.phone!.isNotEmpty) supplier.phone!,
      if (supplier.paymentTermsLabel != null) supplier.paymentTermsLabel!,
    ];
    return parts.isEmpty ? null : parts.join(' · ');
  }

  Future<void> _confirmDeactivate(BuildContext context) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Deactivate supplier?'),
        content: Text(
          '"${supplier.name}" stays on your existing purchase orders, but you '
          "won't be able to raise new ones for them until you reactivate.",
        ),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(context, false),
              child: const Text('Cancel')),
          TextButton(
              onPressed: () => Navigator.pop(context, true),
              child: const Text('Deactivate')),
        ],
      ),
    );
    if (confirmed == true) onDeactivate();
  }
}

class _Badge extends StatelessWidget {
  const _Badge({required this.label, required this.color});

  final String label;
  final Color color;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 2),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.14),
        borderRadius: BorderRadius.circular(7),
      ),
      child: Text(
        label,
        style: TextStyle(
            fontSize: 10.5, fontWeight: FontWeight.w700, color: color),
      ),
    );
  }
}

/// Create/edit sheet. The same form serves both, pre-filled when editing, so
/// the owner sees one consistent supplier shape.
class _SupplierFormSheet extends StatefulWidget {
  const _SupplierFormSheet({required this.api, this.existing});

  final SupplierApi api;
  final Supplier? existing;

  @override
  State<_SupplierFormSheet> createState() => _SupplierFormSheetState();
}

class _SupplierFormSheetState extends State<_SupplierFormSheet> {
  final formKey = GlobalKey<FormState>();
  late final TextEditingController nameCtrl;
  late final TextEditingController contactCtrl;
  late final TextEditingController phoneCtrl;
  late final TextEditingController emailCtrl;
  late final TextEditingController addressCtrl;
  late final TextEditingController termsCtrl;
  late final TextEditingController notesCtrl;
  bool _submitting = false;

  bool get _isEditing => widget.existing != null;

  @override
  void initState() {
    super.initState();
    final existing = widget.existing;
    nameCtrl = TextEditingController(text: existing?.name ?? '');
    contactCtrl = TextEditingController(text: existing?.contactPerson ?? '');
    phoneCtrl = TextEditingController(text: existing?.phone ?? '');
    emailCtrl = TextEditingController(text: existing?.email ?? '');
    addressCtrl = TextEditingController(text: existing?.address ?? '');
    termsCtrl = TextEditingController(
        text: existing?.paymentTermsDays?.toString() ?? '');
    notesCtrl = TextEditingController(text: existing?.notes ?? '');
  }

  @override
  void dispose() {
    nameCtrl.dispose();
    contactCtrl.dispose();
    phoneCtrl.dispose();
    emailCtrl.dispose();
    addressCtrl.dispose();
    termsCtrl.dispose();
    notesCtrl.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (!formKey.currentState!.validate()) return;
    setState(() => _submitting = true);
    final terms = termsCtrl.text.trim();
    try {
      if (_isEditing) {
        await widget.api.update(
          widget.existing!.id,
          name: nameCtrl.text.trim(),
          contactPerson: contactCtrl.text.trim(),
          phone: phoneCtrl.text.trim(),
          email: emailCtrl.text.trim(),
          address: addressCtrl.text.trim(),
          paymentTermsDays: terms.isEmpty ? null : int.parse(terms),
          notes: notesCtrl.text.trim(),
        );
      } else {
        await widget.api.create(
          name: nameCtrl.text.trim(),
          contactPerson: contactCtrl.text.trim(),
          phone: phoneCtrl.text.trim(),
          email: emailCtrl.text.trim(),
          address: addressCtrl.text.trim(),
          paymentTermsDays: terms.isEmpty ? null : int.parse(terms),
          notes: notesCtrl.text.trim(),
        );
      }
      if (!mounted) return;
      Navigator.pop(context, true);
    } on ApiException catch (e) {
      if (!mounted) return;
      Fluttertoast.showToast(msg: e.message);
    } on ApiConnectionException catch (e) {
      if (!mounted) return;
      Fluttertoast.showToast(msg: e.message);
    } catch (e) {
      if (!mounted) return;
      Fluttertoast.showToast(
        msg: _isEditing
            ? "Couldn't update the supplier."
            : "Couldn't create the supplier.",
      );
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
                Text(_isEditing ? 'Edit supplier' : 'New supplier',
                    style: context.headlineSmall),
                const SizedBox(height: 16),
                TextFormField(
                  controller: nameCtrl,
                  decoration: const InputDecoration(labelText: 'Name'),
                  validator: (v) =>
                      (v == null || v.trim().isEmpty) ? 'Required' : null,
                ),
                const SizedBox(height: 12),
                TextFormField(
                  controller: contactCtrl,
                  decoration: const InputDecoration(
                      labelText: 'Contact person (optional)'),
                ),
                const SizedBox(height: 12),
                Row(
                  children: [
                    Expanded(
                      child: TextFormField(
                        controller: phoneCtrl,
                        decoration:
                            const InputDecoration(labelText: 'Phone (optional)'),
                        keyboardType: TextInputType.phone,
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: TextFormField(
                        controller: termsCtrl,
                        decoration: const InputDecoration(
                            labelText: 'Payment terms (days)'),
                        keyboardType: TextInputType.number,
                        validator: (v) {
                          final text = v?.trim() ?? '';
                          if (text.isEmpty) return null;
                          final parsed = int.tryParse(text);
                          if (parsed == null) return 'Whole days';
                          if (parsed < 0 || parsed > 3650) return '0-3650';
                          return null;
                        },
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 12),
                TextFormField(
                  controller: emailCtrl,
                  decoration:
                      const InputDecoration(labelText: 'Email (optional)'),
                  keyboardType: TextInputType.emailAddress,
                  validator: (v) {
                    final text = v?.trim() ?? '';
                    if (text.isEmpty) return null;
                    return text.contains('@') ? null : 'Enter a valid email';
                  },
                ),
                const SizedBox(height: 12),
                TextFormField(
                  controller: addressCtrl,
                  decoration:
                      const InputDecoration(labelText: 'Address (optional)'),
                  maxLines: 2,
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
                    child: Text(
                      _submitting
                          ? (_isEditing ? 'Saving...' : 'Creating...')
                          : (_isEditing ? 'Save supplier' : 'Create supplier'),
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
