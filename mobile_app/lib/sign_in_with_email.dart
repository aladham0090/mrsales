import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:fluttertoast/fluttertoast.dart';
import 'package:mr_sales/components/custom_appbar.dart';
import 'package:mr_sales/components/custom_text_field.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/l10n/app_strings.dart';
import 'package:mr_sales/reset_password/forgot_password_screen.dart';
import 'package:mr_sales/state/auth_state.dart';
import 'package:provider/provider.dart';

import 'components/bottom_nav_button.dart';
import 'components/colors.dart';
import 'dashboard.dart';

class SignInWithEmail extends StatefulWidget {
  const SignInWithEmail({super.key});

  @override
  State<SignInWithEmail> createState() => _SignInWithEmailState();
}

class _SignInWithEmailState extends State<SignInWithEmail> {
  bool rememberMe = false;
  final formKey = GlobalKey<FormState>();
  final emailCtrl = TextEditingController();
  final passwordCtrl = TextEditingController();

  @override
  void dispose() {
    super.dispose();
    emailCtrl.dispose();
    passwordCtrl.dispose();
  }

  Future<void> _submit() async {
    if (!formKey.currentState!.validate()) return;
    final auth = context.read<AuthState>();
    final ok = await auth.loginCustomer(
      email: emailCtrl.text.trim(),
      password: passwordCtrl.text,
    );
    if (!mounted) return;
    if (ok) {
      Navigator.pushAndRemoveUntil(
          context, MaterialPageRoute(builder: (context) => const Dashboard()), (Route<dynamic> route) => false);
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
          appBar: const CustomAppBar(),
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
                      Text(
                        context.tr('auth.welcome'),
                        style: context.headlineMedium,
                      ),
                      Text(
                        'Please enter your data to continue',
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
                            validator: (val) {
                              if (val == null || val.isEmpty) {
                                return context.trOnce('auth.fieldRequired');
                              }
                              if (val.length < 8) {
                                return context.trOnce('auth.passwordTooShort');
                              }
                              return null;
                            },
                            textInputAction: TextInputAction.done),
                        const SizedBox(height: 10),
                        Align(
                            alignment: Alignment.centerRight,
                            child: TextButton(
                                onPressed: () => Navigator.push(
                                      context,
                                      MaterialPageRoute(builder: (context) => const ForgotPasswordScreen()),
                                    ),
                                child: Text(
                                  context.tr('auth.forgotPassword'),
                                  style: const TextStyle(color: Colors.red),
                                ))),
                        const SizedBox(height: 10),
                        SwitchListTile.adaptive(
                            activeColor: Theme.of(context).platform == TargetPlatform.iOS
                                ? ColorConstant.primary
                                : null,
                            contentPadding: EdgeInsets.zero,
                            title: Text(context.tr('auth.rememberMe')),
                            value: rememberMe,
                            onChanged: (val) => setState(() => rememberMe = val))
                      ],
                    ),
                  ),
                )),
                Center(
                  child: Padding(
                    padding: const EdgeInsets.symmetric(horizontal: 24.0, vertical: 8.0),
                    child: InkWell(
                      onTap: () {},
                      child: Ink(
                        child: Text.rich(
                          TextSpan(
                              text: 'By connecting your account confirm that you agree with our',
                              style: context.bodySmall?.copyWith(color: ColorConstant.manatee),
                              children: [
                                TextSpan(
                                  text: ' Term and Condition',
                                  style: context.bodySmallW500,
                                )
                              ]),
                          textAlign: TextAlign.center,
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
