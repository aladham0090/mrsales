import 'package:flutter/gestures.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:fluttertoast/fluttertoast.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/components/custom_text_field.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/state/auth_state.dart';
import 'package:provider/provider.dart';
import 'components/bottom_nav_button.dart';
import 'components/custom_appbar.dart';
import 'dashboard.dart';
import 'store/store_sign_in_screen.dart';
import 'terms_screen.dart';

class SignUpScreen extends StatefulWidget {
  const SignUpScreen({super.key});

  @override
  State<SignUpScreen> createState() => _SignUpScreenState();
}

class _SignUpScreenState extends State<SignUpScreen> {
  final formKey = GlobalKey<FormState>();
  final usernameCtrl = TextEditingController();
  final emailCtrl = TextEditingController();
  final passwordCtrl = TextEditingController();
  bool rememberMe = false;
  bool acceptedTerms = false;

  @override
  void dispose() {
    super.dispose();
    usernameCtrl.dispose();
    emailCtrl.dispose();
    passwordCtrl.dispose();
  }

  Future<void> _submit() async {
    if (!formKey.currentState!.validate()) return;
    if (!acceptedTerms) {
      Fluttertoast.showToast(msg: 'Please accept the Terms & Conditions to continue.');
      return;
    }
    final auth = context.read<AuthState>();
    final ok = await auth.registerCustomer(
      email: emailCtrl.text.trim(),
      password: passwordCtrl.text,
      firstName: usernameCtrl.text.trim(),
    );
    if (!mounted) return;
    if (ok) {
      Navigator.pushAndRemoveUntil(
        context,
        MaterialPageRoute(builder: (context) => const Dashboard()),
        (Route<dynamic> route) => false,
      );
    } else {
      Fluttertoast.showToast(msg: auth.error ?? 'Could not create your account.');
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
          appBar: const CustomAppBar(),
          bottomNavigationBar: BottomNavButton(
            label: isLoading ? 'Creating account...' : 'Sign Up',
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
                  child: Center(
                    child: Text(
                      'Sign Up',
                      style: context.headlineMedium,
                    ),
                  ),
                ),
                Expanded(
                  child: Form(
                    key: formKey,
                    child: Column(
                      mainAxisAlignment: MainAxisAlignment.center,
                      children: [
                        Padding(
                          padding: const EdgeInsets.symmetric(horizontal: 20.0),
                          child: Column(
                            children: [
                              CustomTextField(
                                controller: usernameCtrl,
                                labelText: 'Username',
                                validator: (val) {
                                  if (val == null || val.isEmpty) {
                                    return 'Field is required';
                                  }

                                  return null;
                                },
                              ),
                              CustomTextField(
                                controller: emailCtrl,
                                labelText: 'Email Address',
                                validator: (val) {
                                  if (val == null || val.isEmpty) {
                                    return 'Field is required';
                                  }
                                  if (!val.contains('@')) {
                                    return 'Enter a valid email address';
                                  }
                                  return null;
                                },
                              ),
                              CustomTextField(
                                controller: passwordCtrl,
                                labelText: 'Password',
                                obscureText: true,
                                textInputAction: TextInputAction.done,
                                validator: (val) {
                                  if (val == null || val.isEmpty) {
                                    return 'Field is required';
                                  }
                                  if (val.length < 8) {
                                    return 'Password should be 8 characters long';
                                  }

                                  return null;
                                },
                              ),
                              const SizedBox(height: 20),
                              SwitchListTile.adaptive(
                                  activeColor: Theme.of(context).platform == TargetPlatform.iOS
                                      ? ColorConstant.primary
                                      : null,
                                  contentPadding: EdgeInsets.zero,
                                  title: const Text('Remember me'),
                                  value: rememberMe,
                                  onChanged: (val) => setState(() => rememberMe = val)),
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
                      ],
                    ),
                  ),
                ),
                Center(
                  child: InkWell(
                    onTap: () => Navigator.pop(context),
                    child: Ink(
                      padding: const EdgeInsets.symmetric(horizontal: 12.0, vertical: 8.0),
                      child: Text.rich(
                        TextSpan(
                            text: 'Already have an account?',
                            style: context.bodyMedium?.copyWith(color: ColorConstant.manatee),
                            children: [
                              TextSpan(
                                text: ' Signin',
                                style: context.bodyMediumW500,
                              )
                            ]),
                      ),
                    ),
                  ),
                ),
                // Store accounts are normally onboarded manually by the
                // Mr.Sales sales team, not through this customer sign-up
                // form - this link goes to the real store sign-in/register
                // flow so the store side can still be reached and tested.
                Center(
                  child: InkWell(
                    onTap: () => Navigator.push(
                        context, MaterialPageRoute(builder: (context) => const StoreSignInScreen())),
                    child: Ink(
                      padding: const EdgeInsets.symmetric(horizontal: 12.0, vertical: 4.0),
                      child: Text(
                        'Register as a provider',
                        style: context.bodySmall?.copyWith(color: ColorConstant.accent, fontWeight: FontWeight.w600),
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
