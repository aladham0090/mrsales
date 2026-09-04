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
import 'package:mr_sales/store/store_register_screen.dart';

/// Store-side sign-in, mirroring SignInWithEmail (the customer flow) but
/// calling AuthState.loginStore. Store accounts are onboarded manually by
/// the Mr.Sales sales team (Section: founder's decision on registration),
/// but a real login is still required to reach StoreDashboard with a real
/// store token.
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
    final auth = context.read<AuthState>();
    final ok = await auth.loginStore(
      email: emailCtrl.text.trim(),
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
      Fluttertoast.showToast(msg: auth.error ?? 'Could not sign in.');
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
          appBar: const CustomAppBar(title: 'Store sign in'),
          bottomNavigationBar: BottomNavButton(
            label: isLoading ? 'Signing in...' : 'Login',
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
                      Text('Welcome back', style: context.headlineMedium),
                      Text(
                        'Sign in to manage your store',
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
                            labelText: 'Email Address',
                            validator: (val) {
                              if (val == null || val.isEmpty) return 'Field is required';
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
                          text: "Don't have a store account?",
                          style: context.bodyMedium?.copyWith(color: ColorConstant.manatee),
                          children: [
                            TextSpan(text: ' Register', style: context.bodyMediumW500),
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
