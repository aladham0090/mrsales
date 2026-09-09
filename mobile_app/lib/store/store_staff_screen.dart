import 'package:flutter/material.dart';
import 'package:fluttertoast/fluttertoast.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/api/api_exception.dart';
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
  Future<List<StoreStaffMember>>? _future;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _api ??= StaffApi(context.read<AuthState>().client);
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
      builder: (_) => _AddStaffFormSheet(api: _api!),
    );
    if (added == true) {
      Fluttertoast.showToast(msg: 'Team member added');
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
      Fluttertoast.showToast(msg: "Couldn't change that role.");
    }
  }

  Future<void> _toggleActive(StoreStaffMember member) async {
    if (!member.isActive) {
      Fluttertoast.showToast(msg: 'Change their role to reactivate them');
      return;
    }
    try {
      await _api!.deactivate(member.id);
      await _reload();
    } on ApiException catch (e) {
      Fluttertoast.showToast(msg: e.message);
    } catch (e) {
      Fluttertoast.showToast(msg: "Couldn't remove that team member.");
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
    _ => role,
  };
}

class _AddStaffFormSheet extends StatefulWidget {
  const _AddStaffFormSheet({required this.api});

  final StaffApi api;

  @override
  State<_AddStaffFormSheet> createState() => _AddStaffFormSheetState();
}

class _AddStaffFormSheetState extends State<_AddStaffFormSheet> {
  final formKey = GlobalKey<FormState>();
  final emailCtrl = TextEditingController();
  String _role = 'STORE_EMPLOYEE';
  bool _submitting = false;

  @override
  void dispose() {
    emailCtrl.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (!formKey.currentState!.validate()) return;
    setState(() => _submitting = true);
    try {
      await widget.api.add(email: emailCtrl.text.trim(), role: _role);
      if (!mounted) return;
      Navigator.pop(context, true);
    } on ApiException catch (e) {
      if (!mounted) return;
      Fluttertoast.showToast(msg: e.message);
    } catch (e) {
      if (!mounted) return;
      Fluttertoast.showToast(msg: "Couldn't add that team member.");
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
              Text('Add team member', style: context.headlineSmall),
              const SizedBox(height: 6),
              Text(
                'They must already have a Mr.Sales account with this email.',
                style: TextStyle(fontSize: 12.5, color: context.theme.hintColor),
              ),
              const SizedBox(height: 16),
              TextFormField(
                controller: emailCtrl,
                decoration: const InputDecoration(labelText: 'Email'),
                keyboardType: TextInputType.emailAddress,
                validator: (v) {
                  if (v == null || v.trim().isEmpty) return 'Required';
                  if (!v.contains('@')) return 'Enter a valid email';
                  return null;
                },
              ),
              const SizedBox(height: 12),
              DropdownButtonFormField<String>(
                initialValue: _role,
                decoration: const InputDecoration(labelText: 'Role'),
                items: const [
                  DropdownMenuItem(value: 'STORE_MANAGER', child: Text('Manager')),
                  DropdownMenuItem(value: 'STORE_EMPLOYEE', child: Text('Employee')),
                  DropdownMenuItem(value: 'STORE_OWNER', child: Text('Owner')),
                ],
                onChanged: (v) => setState(() => _role = v ?? 'STORE_EMPLOYEE'),
              ),
              const SizedBox(height: 20),
              SizedBox(
                width: double.infinity,
                height: 48,
                child: FilledButton(
                  onPressed: _submitting ? null : _submit,
                  child: Text(_submitting ? 'Adding...' : 'Add team member'),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
