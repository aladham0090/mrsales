import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:fluttertoast/fluttertoast.dart';
import 'package:google_sign_in/google_sign_in.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/components/bottom_nav_button.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/components/custom_appbar.dart';
import 'package:mr_sales/dashboard.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/l10n/app_strings.dart';
import 'package:mr_sales/sign_in_with_email.dart';
import 'package:mr_sales/sign_up_screen.dart';
import 'package:mr_sales/state/auth_state.dart';

/// The mobile app's OAuth client ID (Google Cloud Console -> Credentials).
/// Passed as `serverClientId` so `GoogleSignIn` requests an ID token our
/// backend can verify (`GOOGLE_OAUTH_CLIENT_ID` in app/core/config.py) -
/// this must be the SAME client ID on both sides or verification fails.
const String _googleServerClientId =
    '767966947644-cp28arn9lhv2imcii0s9jf482s03v0s6.apps.googleusercontent.com';

class SignInScreen extends StatefulWidget {
  const SignInScreen({super.key});

  @override
  State<SignInScreen> createState() => _SignInScreenState();
}

class _SignInScreenState extends State<SignInScreen> {
  final _googleSignIn = GoogleSignIn(serverClientId: _googleServerClientId);
  bool _googleBusy = false;

  Future<void> _continueWithGoogle() async {
    setState(() => _googleBusy = true);
    try {
      final account = await _googleSignIn.signIn();
      if (account == null) return; // user cancelled the picker
      final auth = await account.authentication;
      final idToken = auth.idToken;
      if (idToken == null) {
        Fluttertoast.showToast(msg: 'Could not get a Google sign-in token.');
        return;
      }
      if (!mounted) return;
      final ok = await context.read<AuthState>().loginCustomerWithGoogle(idToken);
      if (!mounted) return;
      if (ok) {
        Navigator.pushAndRemoveUntil(
          context,
          MaterialPageRoute(builder: (context) => const Dashboard()),
          (Route<dynamic> route) => false,
        );
      } else {
        Fluttertoast.showToast(
          msg: context.read<AuthState>().error ?? 'Could not sign in with Google.',
        );
      }
    } catch (_) {
      Fluttertoast.showToast(msg: 'Google sign-in failed. Please try again.');
    } finally {
      if (mounted) setState(() => _googleBusy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return AnnotatedRegion<SystemUiOverlayStyle>(
      value: context.theme.appBarTheme.systemOverlayStyle!,
      child: Scaffold(
        appBar: const CustomAppBar(),
        bottomNavigationBar: BottomNavButton(
          label: context.tr('auth.createAnAccount'),
          onTap: () => Navigator.push(
            context,
            MaterialPageRoute(builder: (context) => const SignUpScreen()),
          ),
        ),
        body: SafeArea(
          child: Column(
            mainAxisSize: MainAxisSize.max,
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              SizedBox(
                width: double.infinity,
                child: Center(
                  child: Text(
                    context.tr('auth.getStarted'),
                    style: context.headlineMedium,
                  ),
                ),
              ),
              Expanded(
                child: Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 20.0),
                  child: Column(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: [
                      _SocialSignInButton(
                        icon: Icons.g_mobiledata_rounded,
                        label: _googleBusy
                            ? context.tr('auth.signingIn')
                            : context.tr('auth.continueWithGoogle'),
                        onPressed: _googleBusy ? null : _continueWithGoogle,
                      ),
                      const SizedBox(height: 10),
                      _SocialSignInButton(
                        icon: Icons.mail_outline_rounded,
                        label: context.tr('auth.continueWithEmail'),
                        onPressed: () => Navigator.push(
                          context,
                          MaterialPageRoute(builder: (context) => const SignInWithEmail()),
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
    );
  }
}

class _SocialSignInButton extends StatelessWidget {
  const _SocialSignInButton({required this.icon, required this.label, required this.onPressed});

  final IconData icon;
  final String label;
  final VoidCallback? onPressed;

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final surface = isDark ? ColorConstant.bgDark2 : ColorConstant.surface;
    final line = isDark ? ColorConstant.bgDark2 : ColorConstant.line;
    final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;

    return SizedBox(
      width: double.infinity,
      height: 50,
      child: OutlinedButton.icon(
        onPressed: onPressed,
        icon: Icon(icon, size: 20, color: ink),
        label: Text(label, style: TextStyle(fontSize: 14, fontWeight: FontWeight.w600, color: ink)),
        style: OutlinedButton.styleFrom(
          backgroundColor: surface,
          side: BorderSide(color: line),
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
        ),
      ),
    );
  }
}
