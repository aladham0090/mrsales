import 'package:flutter/material.dart';
import 'package:fluttertoast/fluttertoast.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/api/store_profile_api.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/components/custom_appbar.dart';
import 'package:mr_sales/components/custom_text_field.dart';
import 'package:mr_sales/l10n/app_strings.dart';
import 'package:mr_sales/state/auth_state.dart';

String _statusLabel(BuildContext context, String status) {
  switch (status) {
    case 'ACTIVE':
      return context.tr('storeProfile.statusActive');
    case 'SUSPENDED':
      return context.tr('storeProfile.statusSuspended');
    case 'DEACTIVATED':
      return context.tr('storeProfile.statusDeactivated');
    case 'PENDING_VERIFICATION':
      return context.tr('storeProfile.statusPending');
    default:
      return status;
  }
}

/// Store profile: view/edit the caller's own store (Sections 7, 48).
class StoreProfileScreen extends StatefulWidget {
  const StoreProfileScreen({super.key});

  @override
  State<StoreProfileScreen> createState() => _StoreProfileScreenState();
}

class _StoreProfileScreenState extends State<StoreProfileScreen> {
  StoreProfileApi? _api;
  Future<StoreProfile>? _future;

  final formKey = GlobalKey<FormState>();
  final nameCtrl = TextEditingController();
  final ownerNameCtrl = TextEditingController();
  final descriptionCtrl = TextEditingController();
  final emailCtrl = TextEditingController();
  final phoneCtrl = TextEditingController();
  final whatsappCtrl = TextEditingController();
  final businessCategoryCtrl = TextEditingController();
  final portfolioNotesCtrl = TextEditingController();
  final cancellationWindowCtrl = TextEditingController();

  bool _saving = false;
  bool _loadedOnce = false;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _api ??= StoreProfileApi(context.read<AuthState>().client);
    _future ??= _api!.getOwn();
  }

  @override
  void dispose() {
    nameCtrl.dispose();
    ownerNameCtrl.dispose();
    descriptionCtrl.dispose();
    emailCtrl.dispose();
    phoneCtrl.dispose();
    whatsappCtrl.dispose();
    businessCategoryCtrl.dispose();
    portfolioNotesCtrl.dispose();
    cancellationWindowCtrl.dispose();
    super.dispose();
  }

  void _populate(StoreProfile profile) {
    if (_loadedOnce) return;
    _loadedOnce = true;
    nameCtrl.text = profile.name;
    ownerNameCtrl.text = profile.ownerName;
    descriptionCtrl.text = profile.description ?? '';
    emailCtrl.text = profile.email ?? '';
    phoneCtrl.text = profile.phone ?? '';
    whatsappCtrl.text = profile.whatsappNumber ?? '';
    businessCategoryCtrl.text = profile.businessCategory ?? '';
    portfolioNotesCtrl.text = profile.portfolioNotes ?? '';
    cancellationWindowCtrl.text =
        profile.cancellationWindowDays?.toString() ?? '';
  }

  Future<void> _save() async {
    if (!formKey.currentState!.validate()) return;
    setState(() => _saving = true);
    try {
      final windowText = cancellationWindowCtrl.text.trim();
      final updated = await _api!.update(
        name: nameCtrl.text.trim(),
        ownerName: ownerNameCtrl.text.trim(),
        description: descriptionCtrl.text.trim(),
        email: emailCtrl.text.trim().isEmpty ? null : emailCtrl.text.trim(),
        phone: phoneCtrl.text.trim().isEmpty ? null : phoneCtrl.text.trim(),
        whatsappNumber:
            whatsappCtrl.text.trim().isEmpty ? null : whatsappCtrl.text.trim(),
        businessCategory: businessCategoryCtrl.text.trim(),
        portfolioNotes: portfolioNotesCtrl.text.trim(),
        cancellationWindowDays: windowText.isEmpty ? null : int.parse(windowText),
        clearCancellationWindow: windowText.isEmpty,
      );
      if (!mounted) return;
      await context.read<AuthState>().updateStoreDisplayName(updated.name);
      if (mounted) Fluttertoast.showToast(msg: context.trOnce('storeProfile.saved'));
    } catch (e) {
      if (mounted) Fluttertoast.showToast(msg: context.trOnce('storeProfile.saveFailed'));
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: CustomAppBar(title: context.tr('storeProfile.title')),
      body: FutureBuilder<StoreProfile>(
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
                  Text(context.tr('storeProfile.loadFailed'),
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
                  Row(
                    children: [
                      Container(
                        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
                        decoration: BoxDecoration(
                          color: profile.status == 'ACTIVE'
                              ? ColorConstant.good.withValues(alpha: 0.15)
                              : ColorConstant.accentSoft,
                          borderRadius: BorderRadius.circular(100),
                        ),
                        child: Text(
                          _statusLabel(context, profile.status),
                          style: TextStyle(
                            fontSize: 11,
                            fontWeight: FontWeight.w700,
                            color: profile.status == 'ACTIVE' ? ColorConstant.good : ColorConstant.accent,
                          ),
                        ),
                      ),
                      const SizedBox(width: 8),
                      if (profile.isVerified)
                        Row(
                          children: [
                            Icon(Icons.verified_rounded, size: 14, color: ColorConstant.good),
                            const SizedBox(width: 4),
                            Text(context.tr('storeProfile.verified'),
                                style: TextStyle(fontSize: 11.5, color: ColorConstant.manatee)),
                          ],
                        ),
                    ],
                  ),
                  const SizedBox(height: 20),
                  CustomTextField(
                    controller: nameCtrl,
                    labelText: context.tr('storeProfile.storeName'),
                    validator: (v) => (v == null || v.trim().length < 2)
                        ? context.trOnce('storeProfile.enterStoreName')
                        : null,
                  ),
                  CustomTextField(
                    controller: ownerNameCtrl,
                    labelText: context.tr('storeProfile.ownerName'),
                    validator: (v) => (v == null || v.trim().length < 2)
                        ? context.trOnce('storeProfile.enterOwnerName')
                        : null,
                  ),
                  CustomTextField(
                    controller: descriptionCtrl,
                    labelText: context.tr('storeProfile.description'),
                  ),
                  CustomTextField(
                    controller: emailCtrl,
                    labelText: context.tr('storeProfile.contactEmail'),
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
                    labelText: context.tr('storeProfile.phone'),
                  ),
                  CustomTextField(
                    controller: whatsappCtrl,
                    labelText: context.tr('storeProfile.whatsapp'),
                  ),
                  CustomTextField(
                    controller: businessCategoryCtrl,
                    labelText: context.tr('storeProfile.businessCategory'),
                  ),
                  const SizedBox(height: 4),
                  Padding(
                    padding: const EdgeInsets.only(bottom: 4),
                    child: Text(
                      context.tr('storeProfile.businessCategoryHint'),
                      style: TextStyle(fontSize: 11.5, color: ColorConstant.inkFaint),
                    ),
                  ),
                  CustomTextField(
                    controller: portfolioNotesCtrl,
                    labelText: context.tr('storeProfile.portfolio'),
                    maxLines: 4,
                  ),
                  const SizedBox(height: 4),
                  Padding(
                    padding: const EdgeInsets.only(bottom: 4),
                    child: Text(
                      context.tr('storeProfile.portfolioHint'),
                      style: TextStyle(fontSize: 11.5, color: ColorConstant.inkFaint),
                    ),
                  ),
                  CustomTextField(
                    controller: cancellationWindowCtrl,
                    labelText: context.tr('storeProfile.cancellationWindow'),
                    keyboardType: TextInputType.number,
                    validator: (v) {
                      final text = v?.trim() ?? '';
                      if (text.isEmpty) return null;
                      final parsed = int.tryParse(text);
                      if (parsed == null) return context.trOnce('storeProfile.wholeDays');
                      if (parsed <= 0 || parsed > 3650) {
                        return context.trOnce('storeProfile.wholeDaysRange');
                      }
                      return null;
                    },
                  ),
                  const SizedBox(height: 4),
                  Padding(
                    padding: const EdgeInsets.only(bottom: 4),
                    child: Text(
                      context.tr('storeProfile.cancellationWindowHint'),
                      style: TextStyle(fontSize: 11.5, color: ColorConstant.inkFaint),
                    ),
                  ),
                  const SizedBox(height: 20),
                  SizedBox(
                    width: double.infinity,
                    height: 48,
                    child: FilledButton(
                      onPressed: _saving ? null : _save,
                      child: Text(_saving
                          ? context.tr('storeProfile.saving')
                          : context.tr('storeProfile.saveChanges')),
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
