import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:fluttertoast/fluttertoast.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/admin/admin_dashboard.dart';
import 'package:mr_sales/components/bottom_nav_button.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/components/custom_appbar.dart';
import 'package:mr_sales/components/custom_text_field.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/l10n/app_strings.dart';
import 'package:mr_sales/state/auth_state.dart';
import 'package:mr_sales/store/store_dashboard.dart';
import 'package:mr_sales/store/store_register_screen.dart';

/// Store-side sign-in, mirroring SignInWithEmail (the customer flow) but
/// calling AuthState.loginStore. Store accounts are onboarded manually by
/// the Mr.Sales sales team (Section: founder's decision on registration),
/// but a real login is still required to reach StoreDashboard with a real
/// store token.
///
/// Also doubles as the platform admin's entry point: there is no separate
/// admin sign-in link anywhere in the visible UI (by design - the admin
/// account isn't something a normal user should be able to discover). If
/// the typed email is the single hardcoded admin address, this screen
/// tries AuthState.loginAdmin first and routes to AdminDashboard on
/// success; any other email (or a wrong admin password) falls through to
/// the normal store login, so a mistyped email never leaks whether the
/// admin account exists.
const _kAdminEmail = 'admin@mrsales.store';
class StoreSignInScreen extends StatefulWidget {
  const StoreSignInScreen({super.key});

  @override
  State<StoreSignInScreen> createState() => _StoreSignInScreenState();
}

class _StoreSignInScreenState extends State<StoreSignInScreen> {
  final formKey = GlobalKey<FormState>();
  final emailCtrl = TextEditingController();
  final passwordCtrl = TextEditingController();

  @override
  void dispose() {
    emailCtrl.dispose();
    passwordCtrl.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (!formKey.currentState!.validate()) return;
    final fallbackErr = context.trOnce('auth.couldNotSignIn');
    final auth = context.read<AuthState>();
    final email = emailCtrl.text.trim();

    if (email.toLowerCase() == _kAdminEmail) {
      final adminOk = await auth.loginAdmin(
        email: email,
        password: passwordCtrl.text,
      );
      if (!mounted) return;
      if (adminOk) {
        Navigator.pushAndRemoveUntil(
          context,
          MaterialPageRoute(builder: (context) => const AdminDashboard()),
          (route) => false,
        );
        return;
      }
      // Wrong admin password: fall through to a normal store-login attempt
      // rather than showing an "admin login failed" error, so this screen
      // never confirms or denies that admin@mrsales.store is special.
    }

    final ok = await auth.loginStore(
      email: email,
      password: passwordCtrl.text,
    );
    if (!mounted) return;
    if (ok) {
      Navigator.pushAndRemoveUntil(
        context,
        MaterialPageRoute(builder: (context) => const StoreDashboard()),
        (route) => false,
      );
    } else {
      Fluttertoast.showToast(msg: auth.error ?? fallbackErr);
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
          resizeToAvoidBottomInset: false,
          appBar: CustomAppBar(title: context.tr('auth.storeSignIn')),
          bottomNavigationBar: BottomNavButton(
            label: isLoading ? context.tr('auth.signingIn') : context.tr('auth.login'),
            onTap: isLoading ? () {} : _submit,
          ),
          body: SafeArea(
            child: Column(
              mainAxisSize: MainAxisSize.max,
              crossAxisAlignment: CrossAxisAlignment.start,
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                SizedBox(
                  width: double.maxFinite,
                  child: Column(
                    children: [
                      Text(context.tr('auth.welcomeBack'), style: context.headlineMedium),
                      Text(
                        context.tr('auth.manageYourStore'),
                        style: context.bodyMedium?.copyWith(color: ColorConstant.manatee),
                      ),
                    ],
                  ),
                ),
                Expanded(
                  child: Padding(
                    padding: const EdgeInsets.symmetric(horizontal: 20.0),
                    child: Form(
                      key: formKey,
                      child: Column(
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: [
                          CustomTextField(
                            controller: emailCtrl,
                            labelText: context.tr('auth.email'),
                            validator: (val) {
                              if (val == null || val.isEmpty) {
                                return context.trOnce('auth.fieldRequired');
                              }
                              return null;
                            },
                          ),
                          CustomTextField(
                            controller: passwordCtrl,
                            labelText: context.tr('auth.password'),
                            obscureText: true,
                            textInputAction: TextInputAction.done,
                            validator: (val) {
                              if (val == null || val.isEmpty) {
                                return context.trOnce('auth.fieldRequired');
                              }
                              return null;
                            },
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
                      MaterialPageRoute(builder: (context) => const StoreRegisterScreen()),
                    ),
                    child: Ink(
                      padding: const EdgeInsets.symmetric(horizontal: 12.0, vertical: 8.0),
                      child: Text.rich(
                        TextSpan(
                          text: context.tr('auth.dontHaveStoreAccount'),
                          style: context.bodyMedium?.copyWith(color: ColorConstant.manatee),
                          children: [
                            TextSpan(
                                text: ' ${context.tr('auth.register')}',
                                style: context.bodyMediumW500),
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
