import 'package:flutter/material.dart';
import 'package:fluttertoast/fluttertoast.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/api/customer_api.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/components/custom_appbar.dart';
import 'package:mr_sales/components/custom_text_field.dart';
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
      Fluttertoast.showToast(msg: 'Account updated');
    } catch (e) {
      Fluttertoast.showToast(msg: "Couldn't update your account.");
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: const CustomAppBar(title: 'Account'),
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
                  Text("Couldn't load your account.",
                      style: TextStyle(color: ColorConstant.manatee)),
                  const SizedBox(height: 12),
                  OutlinedButton(
                    onPressed: () => setState(() => _future = _api!.getOwn()),
                    child: const Text('Retry'),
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
                    labelText: 'First name',
                    validator: (v) =>
                        (v == null || v.trim().isEmpty) ? 'Enter your first name' : null,
                  ),
                  CustomTextField(
                    controller: lastNameCtrl,
                    labelText: 'Last name (optional)',
                  ),
                  CustomTextField(
                    controller: emailCtrl,
                    labelText: 'Email address',
                    validator: (v) {
                      if (v == null || v.trim().isEmpty) return null;
                      if (!v.contains('@')) return 'Enter a valid email address';
                      return null;
                    },
                  ),
                  CustomTextField(
                    controller: phoneCtrl,
                    labelText: 'Phone number',
                  ),
                  CustomTextField(
                    controller: addressCtrl,
                    labelText: 'Address',
                  ),
                  const SizedBox(height: 20),
                  SizedBox(
                    width: double.infinity,
                    height: 48,
                    child: FilledButton(
                      onPressed: _saving ? null : _save,
                      child: Text(_saving ? 'Saving...' : 'Save changes'),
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
