import 'package:flutter/gestures.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:fluttertoast/fluttertoast.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/components/bottom_nav_button.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/components/custom_appbar.dart';
import 'package:mr_sales/components/custom_text_field.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/state/auth_state.dart';
import 'package:mr_sales/store/store_dashboard.dart';
import 'package:mr_sales/store/store_sign_in_screen.dart';
import 'package:mr_sales/terms_screen.dart';

/// Real store self-registration (POST /auth/register/store). Stores are
/// normally onboarded manually by the Mr.Sales sales team, but this form
/// lets the store side be reviewed/tested end-to-end for now, same intent
/// as the old "Register as a provider" shortcut - the difference is this
/// one actually creates a real store account and session.
class StoreRegisterScreen extends StatefulWidget {
  const StoreRegisterScreen({super.key});

  @override
  State<StoreRegisterScreen> createState() => _StoreRegisterScreenState();
}

class _StoreRegisterScreenState extends State<StoreRegisterScreen> {
  final formKey = GlobalKey<FormState>();
  final storeNameCtrl = TextEditingController();
  final ownerNameCtrl = TextEditingController();
  final emailCtrl = TextEditingController();
  final passwordCtrl = TextEditingController();
  bool acceptedTerms = false;

  @override
  void dispose() {
    storeNameCtrl.dispose();
    ownerNameCtrl.dispose();
    emailCtrl.dispose();
    passwordCtrl.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (!formKey.currentState!.validate()) return;
    if (!acceptedTerms) {
      Fluttertoast.showToast(msg: 'Please accept the Terms & Conditions to continue.');
      return;
    }
    final auth = context.read<AuthState>();
    final ok = await auth.registerStore(
      email: emailCtrl.text.trim(),
      password: passwordCtrl.text,
      storeName: storeNameCtrl.text.trim(),
      ownerName: ownerNameCtrl.text.trim(),
    );
    if (!mounted) return;
    if (ok) {
      Navigator.pushAndRemoveUntil(
        context,
        MaterialPageRoute(builder: (context) => const StoreDashboard()),
        (route) => false,
      );
    } else {
      Fluttertoast.showToast(msg: auth.error ?? 'Could not create your store account.');
    }
  }

  @override
  Widget build(BuildContext context) {
    final isLoading = context.watch<AuthState>().isLoading;

    return AnnotatedRegion<SystemUiOverlayStyle>(
      value: context.theme.appBarTheme.systemOverlayStyle!,
      child: GestureDetector(
        onTap: () => FocusScope.of(context).unfocus(),
        child: Scaffold(
          appBar: const CustomAppBar(title: 'Register your store'),
          bottomNavigationBar: BottomNavButton(
            label: isLoading ? 'Creating store...' : 'Create Store Account',
            onTap: isLoading ? () {} : _submit,
          ),
          body: SafeArea(
            child: Column(
              mainAxisSize: MainAxisSize.max,
              crossAxisAlignment: CrossAxisAlignment.start,
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Expanded(
                  child: Form(
                    key: formKey,
                    child: Padding(
                      padding: const EdgeInsets.symmetric(horizontal: 20.0),
                      child: Column(
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: [
                          CustomTextField(
                            controller: storeNameCtrl,
                            labelText: 'Store name',
                            validator: (val) {
                              if (val == null || val.trim().length < 2) {
                                return 'Enter your store name';
                              }
                              return null;
                            },
                          ),
                          CustomTextField(
                            controller: ownerNameCtrl,
                            labelText: 'Owner name',
                            validator: (val) {
                              if (val == null || val.trim().length < 2) {
                                return 'Enter the owner name';
                              }
                              return null;
                            },
                          ),
                          CustomTextField(
                            controller: emailCtrl,
                            labelText: 'Email Address',
                            validator: (val) {
                              if (val == null || val.isEmpty) return 'Field is required';
                              if (!val.contains('@')) return 'Enter a valid email address';
                              return null;
                            },
                          ),
                          CustomTextField(
                            controller: passwordCtrl,
                            labelText: 'Password',
                            obscureText: true,
                            textInputAction: TextInputAction.done,
                            validator: (val) {
                              if (val == null || val.isEmpty) return 'Field is required';
                              if (val.length < 8) return 'Password should be 8 characters long';
                              return null;
                            },
                          ),
                          const SizedBox(height: 12),
                          CheckboxListTile(
                            contentPadding: EdgeInsets.zero,
                            controlAffinity: ListTileControlAffinity.leading,
                            value: acceptedTerms,
                            onChanged: (val) => setState(() => acceptedTerms = val ?? false),
                            title: Text.rich(
                              TextSpan(
                                text: 'I accept the ',
                                style: context.bodySmall?.copyWith(color: ColorConstant.manatee),
                                children: [
                                  TextSpan(
                                    text: 'Terms & Conditions',
                                    style: context.bodySmallW500?.copyWith(color: ColorConstant.accent),
                                    recognizer: TapGestureRecognizer()
                                      ..onTap = () => Navigator.push(
                                            context,
                                            MaterialPageRoute(builder: (context) => const TermsScreen()),
                                          ),
                                  ),
                                ],
                              ),
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                ),
                Center(
                  child: InkWell(
                    onTap: () => Navigator.pushReplacement(
                      context,
                      MaterialPageRoute(builder: (context) => const StoreSignInScreen()),
                    ),
                    child: Ink(
                      padding: const EdgeInsets.symmetric(horizontal: 12.0, vertical: 8.0),
                      child: Text.rich(
                        TextSpan(
                          text: 'Already have a store account?',
                          style: context.bodyMedium?.copyWith(color: ColorConstant.manatee),
                          children: [
                            TextSpan(text: ' Sign in', style: context.bodyMediumW500),
                          ],
                        ),
                      ),
                    ),
                  ),
                ),
                const SizedBox(height: 10),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
