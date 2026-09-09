import 'package:flutter/material.dart';
import 'package:fluttertoast/fluttertoast.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/api/customer_api.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/components/custom_appbar.dart';
import 'package:mr_sales/components/custom_text_field.dart';
import 'package:mr_sales/l10n/app_strings.dart';
import 'package:mr_sales/state/auth_state.dart';

/// Customer account: view/edit name, email, phone, address (Section 6).
class AccountScreen extends StatefulWidget {
  const AccountScreen({super.key});

  @override
  State<AccountScreen> createState() => _AccountScreenState();
}

class _AccountScreenState extends State<AccountScreen> {
  CustomerApi? _api;
  Future<CustomerProfile>? _future;

  final formKey = GlobalKey<FormState>();
  final firstNameCtrl = TextEditingController();
  final lastNameCtrl = TextEditingController();
  final emailCtrl = TextEditingController();
  final phoneCtrl = TextEditingController();
  final addressCtrl = TextEditingController();

  bool _saving = false;
  bool _loadedOnce = false;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _api ??= CustomerApi(context.read<AuthState>().client);
    _future ??= _api!.getOwn();
  }

  @override
  void dispose() {
    firstNameCtrl.dispose();
    lastNameCtrl.dispose();
    emailCtrl.dispose();
    phoneCtrl.dispose();
    addressCtrl.dispose();
    super.dispose();
  }

  void _populate(CustomerProfile profile) {
    if (_loadedOnce) return;
    _loadedOnce = true;
    firstNameCtrl.text = profile.firstName;
    lastNameCtrl.text = profile.lastName ?? '';
    emailCtrl.text = profile.email ?? '';
    phoneCtrl.text = profile.phone ?? '';
    addressCtrl.text = profile.address ?? '';
  }

  Future<void> _save() async {
    if (!formKey.currentState!.validate()) return;
    setState(() => _saving = true);
    try {
      final updated = await _api!.update(
        firstName: firstNameCtrl.text.trim(),
        lastName: lastNameCtrl.text.trim(),
        email: emailCtrl.text.trim().isEmpty ? null : emailCtrl.text.trim(),
        phone: phoneCtrl.text.trim().isEmpty ? null : phoneCtrl.text.trim(),
        address: addressCtrl.text.trim().isEmpty ? null : addressCtrl.text.trim(),
      );
      if (!mounted) return;
      await context.read<AuthState>().updateCustomerDisplayName(updated.firstName);
      if (mounted) Fluttertoast.showToast(msg: context.trOnce('account.saved'));
    } catch (e) {
      if (mounted) Fluttertoast.showToast(msg: context.trOnce('account.saveFailed'));
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: CustomAppBar(title: context.tr('account.title')),
      body: FutureBuilder<CustomerProfile>(
        future: _future,
        builder: (context, snapshot) {
          if (snapshot.connectionState == ConnectionState.waiting) {
            return const Center(child: CircularProgressIndicator());
          }
          if (snapshot.hasError) {
            return Center(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Text(context.tr('account.loadFailed'),
                      style: TextStyle(color: ColorConstant.manatee)),
                  const SizedBox(height: 12),
                  OutlinedButton(
                    onPressed: () => setState(() => _future = _api!.getOwn()),
                    child: Text(context.tr('common.retry')),
                  ),
                ],
              ),
            );
          }
          final profile = snapshot.data!;
          _populate(profile);
          return SafeArea(
            child: Form(
              key: formKey,
              child: ListView(
                padding: const EdgeInsets.fromLTRB(20, 16, 20, 24),
                children: [
                  CustomTextField(
                    controller: firstNameCtrl,
                    labelText: context.tr('account.firstName'),
                    validator: (v) => (v == null || v.trim().isEmpty)
                        ? context.trOnce('account.enterFirstName')
                        : null,
                  ),
                  CustomTextField(
                    controller: lastNameCtrl,
                    labelText: context.tr('account.lastNameOptional'),
                  ),
                  CustomTextField(
                    controller: emailCtrl,
                    labelText: context.tr('account.emailAddress'),
                    validator: (v) {
                      if (v == null || v.trim().isEmpty) return null;
                      if (!v.contains('@')) {
                        return context.trOnce('auth.enterValidEmail');
                      }
                      return null;
                    },
                  ),
                  CustomTextField(
                    controller: phoneCtrl,
                    labelText: context.tr('account.phoneNumber'),
                  ),
                  CustomTextField(
                    controller: addressCtrl,
                    labelText: context.tr('account.address'),
                  ),
                  const SizedBox(height: 20),
                  SizedBox(
                    width: double.infinity,
                    height: 48,
                    child: FilledButton(
                      onPressed: _saving ? null : _save,
                      child: Text(_saving
                          ? context.tr('account.saving')
                          : context.tr('account.saveChanges')),
                    ),
                  ),
                ],
              ),
            ),
          );
        },
      ),
    );
  }
}
