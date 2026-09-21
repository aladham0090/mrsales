import 'package:flutter/material.dart';
import 'package:fluttertoast/fluttertoast.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/api/api_exception.dart';
import 'package:mr_sales/api/hr_api.dart';
import 'package:mr_sales/api/staff_api.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/components/custom_appbar.dart';
import 'package:mr_sales/l10n/app_strings.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/state/auth_state.dart';

/// Store Staff & roles screen (Section 8): the caller's own team, including
/// inactive (removed) members so the owner can see history. Adding a member
/// requires that person to already hold a platform account under that email
/// - stores cannot mint credentials for someone else.
class StoreStaffScreen extends StatefulWidget {
  const StoreStaffScreen({super.key});

  @override
  State<StoreStaffScreen> createState() => _StoreStaffScreenState();
}

class _StoreStaffScreenState extends State<StoreStaffScreen> {
  StaffApi? _api;
  HrApi? _hrApi;
  Future<List<StoreStaffMember>>? _future;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _api ??= StaffApi(context.read<AuthState>().client);
    _hrApi ??= HrApi(context.read<AuthState>().client);
    _future ??= _api!.list();
  }

  Future<void> _reload() {
    final future = _api!.list();
    setState(() {
      _future = future;
    });
    return future;
  }

  Future<void> _openAddSheet() async {
    final added = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (_) => _AddStaffFormSheet(api: _api!, hrApi: _hrApi!),
    );
    if (added == true) {
      if (!mounted) return;
      Fluttertoast.showToast(msg: context.trOnce('staff.added'));
      await _reload();
    }
  }

  Future<void> _changeRole(StoreStaffMember member, String role) async {
    if (role == member.role) return;
    try {
      await _api!.changeRole(member.id, role);
      await _reload();
    } on ApiException catch (e) {
      Fluttertoast.showToast(msg: e.message);
    } catch (e) {
      if (!mounted) return;
      Fluttertoast.showToast(msg: context.trOnce('staff.changeRoleFailed'));
    }
  }

  Future<void> _toggleActive(StoreStaffMember member) async {
    if (!member.isActive) {
      Fluttertoast.showToast(msg: context.trOnce('staff.reactivateHint'));
      return;
    }
    try {
      await _api!.deactivate(member.id);
      await _reload();
    } on ApiException catch (e) {
      Fluttertoast.showToast(msg: e.message);
    } catch (e) {
      if (!mounted) return;
      Fluttertoast.showToast(msg: context.trOnce('staff.removeFailed'));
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
      appBar: CustomAppBar(title: context.tr('staff.title')),
      floatingActionButton: FloatingActionButton(
        onPressed: _openAddSheet,
        backgroundColor: ColorConstant.accent,
        child: const Icon(Icons.add, color: Colors.white),
      ),
      body: RefreshIndicator(
        onRefresh: _reload,
        child: FutureBuilder<List<StoreStaffMember>>(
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
                        Text(context.tr('staff.loadFailed'), style: TextStyle(color: inkFaint)),
                        const SizedBox(height: 12),
                        OutlinedButton(onPressed: _reload, child: Text(context.tr('common.retry'))),
                      ],
                    ),
                  ),
                ],
              );
            }
            final members = snapshot.data ?? const [];
            if (members.isEmpty) {
              return ListView(
                children: [
                  const SizedBox(height: 60),
                  Center(
                    child: Text(
                      context.tr('staff.none'),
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
                for (final member in members)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 10),
                    child: _StaffTile(
                      member: member,
                      surface: surface,
                      line: line,
                      ink: ink,
                      inkFaint: inkFaint,
                      onChangeRole: (role) => _changeRole(member, role),
                      onToggleActive: () => _toggleActive(member),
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

class _StaffTile extends StatelessWidget {
  const _StaffTile({
    required this.member,
    required this.surface,
    required this.line,
    required this.ink,
    required this.inkFaint,
    required this.onChangeRole,
    required this.onToggleActive,
  });

  final StoreStaffMember member;
  final Color surface;
  final Color line;
  final Color ink;
  final Color inkFaint;
  final ValueChanged<String> onChangeRole;
  final VoidCallback onToggleActive;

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
            child: Icon(Icons.person_outline_rounded, size: 18, color: inkFaint),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(member.email,
                    style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.w700, color: ink),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis),
                const SizedBox(height: 1),
                Text(
                  member.isActive ? member.roleLabel : '${member.roleLabel} · Removed',
                  style: TextStyle(fontSize: 12, color: inkFaint),
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                ),
              ],
            ),
          ),
          if (member.isActive)
            PopupMenuButton<String>(
              tooltip: 'Change role',
              initialValue: member.role,
              onSelected: onChangeRole,
              itemBuilder: (context) => [
                for (final role in StaffApi.assignableRoles)
                  PopupMenuItem(
                    value: role,
                    child: Text(_labelFor(role)),
                  ),
              ],
              child: Padding(
                padding: const EdgeInsets.symmetric(horizontal: 4, vertical: 8),
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Text(
                      member.roleLabel,
                      style: TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600, color: ColorConstant.accent),
                    ),
                    Icon(Icons.arrow_drop_down, size: 18, color: ColorConstant.accent),
                  ],
                ),
              ),
            ),
          IconButton(
            onPressed: onToggleActive,
            icon: Icon(
              member.isActive ? Icons.person_remove_outlined : Icons.person_off_outlined,
              size: 19,
              color: member.isActive ? ColorConstant.good : inkFaint,
            ),
            tooltip: member.isActive ? 'Active - tap to remove' : 'Removed',
          ),
        ],
      ),
    );
  }

  String _labelFor(String role) => switch (role) {
    'STORE_OWNER' => 'Owner',
    'STORE_MANAGER' => 'Manager',
    'STORE_EMPLOYEE' => 'Employee',
    'STORE_CASHIER' => 'Cashier',
    'STORE_DELIVERY_AGENT' => 'Delivery',
    _ => role,
  };
}

class _AddStaffFormSheet extends StatefulWidget {
  const _AddStaffFormSheet({required this.api, required this.hrApi});

  final StaffApi api;
  final HrApi hrApi;

  @override
  State<_AddStaffFormSheet> createState() => _AddStaffFormSheetState();
}

class _AddStaffFormSheetState extends State<_AddStaffFormSheet> {
  final formKey = GlobalKey<FormState>();
  final emailCtrl = TextEditingController();
  final amountCtrl = TextEditingController();
  String _role = 'STORE_EMPLOYEE';
  SalaryBasis _salaryBasis = SalaryBasis.monthly;
  bool _submitting = false;
  bool _savingSalary = false;
  // Two-step flow: create the member first (backend has no combined
  // create+salary endpoint), then offer to set their salary in the same
  // sheet so it isn't left for a separate later HR-screen visit.
  StoreStaffMember? _createdMember;

  @override
  void dispose() {
    emailCtrl.dispose();
    amountCtrl.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (!formKey.currentState!.validate()) return;
    setState(() => _submitting = true);
    try {
      final member = await widget.api.add(email: emailCtrl.text.trim(), role: _role);
      if (!mounted) return;
      setState(() => _createdMember = member);
    } on ApiException catch (e) {
      if (!mounted) return;
      Fluttertoast.showToast(msg: e.message);
    } catch (e) {
      if (!mounted) return;
      Fluttertoast.showToast(msg: context.trOnce('staff.addFailed'));
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  Future<void> _saveSalaryAndClose() async {
    final member = _createdMember;
    if (member == null) return;
    final amount = double.tryParse(amountCtrl.text.trim());
    if (amount == null || amount <= 0) {
      Fluttertoast.showToast(msg: context.trOnce('hr.invalidAmount'));
      return;
    }
    setState(() => _savingSalary = true);
    try {
      await widget.hrApi.setSalary(member.id, basis: _salaryBasis, amount: amount);
      if (!mounted) return;
      Navigator.pop(context, true);
    } on ApiException catch (e) {
      if (!mounted) return;
      Fluttertoast.showToast(msg: e.message);
    } catch (e) {
      if (!mounted) return;
      Fluttertoast.showToast(msg: context.trOnce('hr.salarySaveFailed'));
    } finally {
      if (mounted) setState(() => _savingSalary = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final member = _createdMember;
    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.of(context).viewInsets.bottom),
      child: Container(
        decoration: BoxDecoration(
          color: context.theme.scaffoldBackgroundColor,
          borderRadius: const BorderRadius.vertical(top: Radius.circular(24)),
        ),
        padding: const EdgeInsets.fromLTRB(20, 20, 20, 24),
        child: member == null ? _buildAddForm(context) : _buildSalaryStep(context, member),
      ),
    );
  }

  Widget _buildAddForm(BuildContext context) {
    return Form(
      key: formKey,
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(context.tr('staff.addTitle'), style: context.headlineSmall),
          const SizedBox(height: 6),
          Text(
            context.tr('staff.addHint'),
            style: TextStyle(fontSize: 12.5, color: context.theme.hintColor),
          ),
          const SizedBox(height: 16),
          TextFormField(
            controller: emailCtrl,
            decoration: InputDecoration(labelText: context.tr('staff.email')),
            keyboardType: TextInputType.emailAddress,
            validator: (v) {
              if (v == null || v.trim().isEmpty) return context.tr('staff.emailRequired');
              if (!v.contains('@')) return context.tr('staff.emailInvalid');
              return null;
            },
          ),
          const SizedBox(height: 12),
          DropdownButtonFormField<String>(
            initialValue: _role,
            decoration: InputDecoration(labelText: context.tr('staff.role')),
            items: [
              DropdownMenuItem(value: 'STORE_MANAGER', child: Text(context.tr('staff.roleManager'))),
              DropdownMenuItem(value: 'STORE_EMPLOYEE', child: Text(context.tr('staff.roleEmployee'))),
              DropdownMenuItem(value: 'STORE_CASHIER', child: Text(context.tr('staff.roleCashier'))),
              DropdownMenuItem(value: 'STORE_DELIVERY_AGENT', child: Text(context.tr('staff.roleDelivery'))),
              DropdownMenuItem(value: 'STORE_OWNER', child: Text(context.tr('staff.roleOwner'))),
            ],
            onChanged: (v) => setState(() => _role = v ?? 'STORE_EMPLOYEE'),
          ),
          const SizedBox(height: 20),
          SizedBox(
            width: double.infinity,
            height: 48,
            child: FilledButton(
              onPressed: _submitting ? null : _submit,
              child: Text(_submitting ? context.tr('staff.adding') : context.tr('staff.addMember')),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildSalaryStep(BuildContext context, StoreStaffMember member) {
    return Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(context.tr('staff.setSalaryNow'), style: context.headlineSmall),
        const SizedBox(height: 6),
        Text(
          '${member.email} · ${context.tr('staff.setSalaryNowHint')}',
          style: TextStyle(fontSize: 12.5, color: context.theme.hintColor),
        ),
        const SizedBox(height: 16),
        DropdownButtonFormField<SalaryBasis>(
          initialValue: _salaryBasis,
          decoration: InputDecoration(labelText: context.tr('hr.salaryBasis')),
          items: [
            DropdownMenuItem(value: SalaryBasis.monthly, child: Text(context.tr('hr.monthly'))),
            DropdownMenuItem(value: SalaryBasis.daily, child: Text(context.tr('hr.daily'))),
            DropdownMenuItem(value: SalaryBasis.hourly, child: Text(context.tr('hr.hourly'))),
          ],
          onChanged: (v) => setState(() => _salaryBasis = v ?? SalaryBasis.monthly),
        ),
        const SizedBox(height: 12),
        TextFormField(
          controller: amountCtrl,
          decoration: InputDecoration(labelText: context.tr('hr.amount')),
          keyboardType: const TextInputType.numberWithOptions(decimal: true),
        ),
        const SizedBox(height: 20),
        Row(
          children: [
            Expanded(
              child: OutlinedButton(
                onPressed: _savingSalary ? null : () => Navigator.pop(context, true),
                child: Text(context.tr('staff.skip')),
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: FilledButton(
                onPressed: _savingSalary ? null : _saveSalaryAndClose,
                child: Text(_savingSalary ? context.tr('hr.saving') : context.tr('staff.saveAndContinue')),
              ),
            ),
          ],
        ),
      ],
    );
  }
}
