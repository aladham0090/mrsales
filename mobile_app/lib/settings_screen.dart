import 'package:flutter/material.dart';
import 'package:fluttertoast/fluttertoast.dart';
import 'package:mr_sales/account_screen.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/components/custom_text_field.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/help_support_screen.dart';
import 'package:mr_sales/intro_screen.dart';
import 'package:mr_sales/l10n/app_strings.dart';
import 'package:mr_sales/state/auth_state.dart';
import 'package:mr_sales/state/cart_state.dart';
import 'package:mr_sales/state/locale_notifier.dart';
import 'package:mr_sales/state/notification_prefs.dart';
import 'package:mr_sales/theme.dart';
import 'package:provider/provider.dart';

/// Settings screen shared by the customer nav's 4th tab and the store nav's
/// 5th tab. Sign out calls the real /auth/logout endpoint and clears the
/// stored session; Appearance, Notifications, and Password are wired to real
/// backend/local state; Account and Help & support open their own screens.
class SettingsScreen extends StatelessWidget {
  const SettingsScreen({super.key});

  Future<void> _openAppearanceSheet(BuildContext context) {
    final notifier = context.read<ThemeNotifier>();
    return showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (sheetContext) => _AppearanceSheet(notifier: notifier),
    );
  }

  Future<void> _openNotificationsSheet(BuildContext context) {
    final prefs = context.read<NotificationPrefs>();
    return showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (sheetContext) => _NotificationsSheet(prefs: prefs),
    );
  }

  Future<void> _openPasswordSheet(BuildContext context) {
    final auth = context.read<AuthState>();
    return showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (sheetContext) => _ChangePasswordSheet(auth: auth),
    );
  }

  Future<void> _openLanguageSheet(BuildContext context) {
    final notifier = context.read<LocaleNotifier>();
    return showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (sheetContext) => _LanguageSheet(notifier: notifier),
    );
  }

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final surface = isDark ? ColorConstant.bgDark2 : ColorConstant.surface;
    final line = isDark ? ColorConstant.bgDark2 : ColorConstant.line;
    final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;
    final inkFaint = isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

    return SafeArea(
      child: ListView(
        padding: const EdgeInsets.fromLTRB(20, 16, 20, 24),
        children: [
          Text(context.tr('settings.title'), style: AppTheme.headlineMedium.copyWith(color: ink)),
          const SizedBox(height: 20),
          _SettingsTile(
            icon: Icons.person_outline_rounded,
            label: context.tr('settings.account'),
            surface: surface,
            line: line,
            ink: ink,
            onTap: () => Navigator.push(
                context, MaterialPageRoute(builder: (_) => const AccountScreen())),
          ),
          _SettingsTile(
            icon: Icons.lock_outline_rounded,
            label: context.tr('settings.password'),
            surface: surface,
            line: line,
            ink: ink,
            onTap: () => _openPasswordSheet(context),
          ),
          _SettingsTile(
            icon: Icons.notifications_none_rounded,
            label: context.tr('settings.notifications'),
            surface: surface,
            line: line,
            ink: ink,
            onTap: () => _openNotificationsSheet(context),
          ),
          _SettingsTile(
            icon: Icons.dark_mode_outlined,
            label: context.tr('settings.appearance'),
            surface: surface,
            line: line,
            ink: ink,
            onTap: () => _openAppearanceSheet(context),
          ),
          _SettingsTile(
            icon: Icons.language_rounded,
            label: context.tr('settings.language'),
            surface: surface,
            line: line,
            ink: ink,
            onTap: () => _openLanguageSheet(context),
          ),
          _SettingsTile(
            icon: Icons.help_outline_rounded,
            label: context.tr('settings.helpSupport'),
            surface: surface,
            line: line,
            ink: ink,
            onTap: () => Navigator.push(
                context, MaterialPageRoute(builder: (_) => const HelpSupportScreen())),
          ),
          const SizedBox(height: 16),
          _SettingsTile(
            icon: Icons.logout_rounded,
            label: context.tr('settings.signOut'),
            surface: surface,
            line: line,
            ink: const Color(0xffc0392b),
            onTap: () async {
              context.read<CartState>().clear();
              await context.read<AuthState>().signOut();
              if (!context.mounted) return;
              Navigator.pushAndRemoveUntil(
                context,
                MaterialPageRoute(builder: (context) => const IntroductionScreen()),
                (route) => false,
              );
            },
          ),
          const SizedBox(height: 24),
          Center(
            child: Text('Mr.Sales v1.0.0', style: TextStyle(fontSize: 12, color: inkFaint)),
          ),
        ],
      ),
    );
  }
}

class _SettingsTile extends StatelessWidget {
  const _SettingsTile({
    required this.icon,
    required this.label,
    required this.surface,
    required this.line,
    required this.ink,
    this.onTap,
  });

  final IconData icon;
  final String label;
  final Color surface;
  final Color line;
  final Color ink;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: InkWell(
        borderRadius: BorderRadius.circular(16),
        onTap: onTap ?? () {},
        child: Container(
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
          decoration: BoxDecoration(
            color: surface,
            border: Border.all(color: line),
            borderRadius: BorderRadius.circular(16),
          ),
          child: Row(
            children: [
              Icon(icon, size: 19, color: ink),
              const SizedBox(width: 13),
              Text(label, style: TextStyle(fontSize: 14, fontWeight: FontWeight.w600, color: ink)),
              const Spacer(),
              Icon(Icons.chevron_right_rounded, size: 18, color: ink.withValues(alpha: 0.4)),
            ],
          ),
        ),
      ),
    );
  }
}

/// Light / Dark / System, matching the exact modes [ThemeNotifier] supports.
class _AppearanceSheet extends StatelessWidget {
  const _AppearanceSheet({required this.notifier});

  final ThemeNotifier notifier;

  static const _options = [
    (mode: ThemeMode.light, label: 'Light', icon: Icons.light_mode_outlined),
    (mode: ThemeMode.dark, label: 'Dark', icon: Icons.dark_mode_outlined),
    (mode: ThemeMode.system, label: 'System', icon: Icons.brightness_auto_outlined),
  ];

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: notifier,
      builder: (context, _) {
        final isDark = context.theme.brightness == Brightness.dark;
        final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;
        final inkFaint = isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;
        final line = isDark ? ColorConstant.bgDark2 : ColorConstant.line;

        return Container(
          decoration: BoxDecoration(
            color: context.theme.scaffoldBackgroundColor,
            borderRadius: const BorderRadius.vertical(top: Radius.circular(24)),
          ),
          padding: const EdgeInsets.fromLTRB(20, 20, 20, 32),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text('Appearance', style: AppTheme.headlineSmall.copyWith(color: ink)),
              const SizedBox(height: 4),
              Text('Choose how Mr.Sales looks on this device.',
                  style: TextStyle(fontSize: 12.5, color: inkFaint)),
              const SizedBox(height: 16),
              for (final option in _options)
                Padding(
                  padding: const EdgeInsets.only(bottom: 8),
                  child: InkWell(
                    borderRadius: BorderRadius.circular(14),
                    onTap: () => notifier.toggleTheme(option.mode),
                    child: Container(
                      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
                      decoration: BoxDecoration(
                        border: Border.all(
                          color: notifier.themeMode == option.mode ? ColorConstant.accent : line,
                          width: notifier.themeMode == option.mode ? 1.5 : 1,
                        ),
                        borderRadius: BorderRadius.circular(14),
                      ),
                      child: Row(
                        children: [
                          Icon(option.icon, size: 19, color: ink),
                          const SizedBox(width: 12),
                          Expanded(
                            child: Text(option.label,
                                style: TextStyle(fontSize: 14, fontWeight: FontWeight.w600, color: ink)),
                          ),
                          if (notifier.themeMode == option.mode)
                            const Icon(Icons.check_circle_rounded, size: 19, color: ColorConstant.accent),
                        ],
                      ),
                    ),
                  ),
                ),
            ],
          ),
        );
      },
    );
  }
}

/// English / العربية picker (V1.0.0.7). English is the default; choosing
/// Arabic switches every translated string and flips the app to RTL. Same
/// bottom-sheet shape as [_AppearanceSheet].
class _LanguageSheet extends StatelessWidget {
  const _LanguageSheet({required this.notifier});

  final LocaleNotifier notifier;

  static const _options = [
    (code: 'en', labelKey: 'settings.languageEnglish'),
    (code: 'ar', labelKey: 'settings.languageArabic'),
  ];

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: notifier,
      builder: (context, _) {
        final isDark = context.theme.brightness == Brightness.dark;
        final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;
        final inkFaint = isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;
        final line = isDark ? ColorConstant.bgDark2 : ColorConstant.line;
        final current = notifier.locale.languageCode;

        return Container(
          decoration: BoxDecoration(
            color: context.theme.scaffoldBackgroundColor,
            borderRadius: const BorderRadius.vertical(top: Radius.circular(24)),
          ),
          padding: const EdgeInsets.fromLTRB(20, 20, 20, 32),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(context.tr('settings.language'),
                  style: AppTheme.headlineSmall.copyWith(color: ink)),
              const SizedBox(height: 4),
              Text(context.tr('settings.chooseLanguage'),
                  style: TextStyle(fontSize: 12.5, color: inkFaint)),
              const SizedBox(height: 16),
              for (final option in _options)
                Padding(
                  padding: const EdgeInsets.only(bottom: 8),
                  child: InkWell(
                    borderRadius: BorderRadius.circular(14),
                    onTap: () {
                      notifier.setLocale(Locale(option.code));
                      Navigator.pop(context);
                    },
                    child: Container(
                      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
                      decoration: BoxDecoration(
                        border: Border.all(
                          color: current == option.code ? ColorConstant.accent : line,
                          width: current == option.code ? 1.5 : 1,
                        ),
                        borderRadius: BorderRadius.circular(14),
                      ),
                      child: Row(
                        children: [
                          Icon(Icons.translate_rounded, size: 19, color: ink),
                          const SizedBox(width: 12),
                          Expanded(
                            child: Text(context.tr(option.labelKey),
                                style: TextStyle(fontSize: 14, fontWeight: FontWeight.w600, color: ink)),
                          ),
                          if (current == option.code)
                            const Icon(Icons.check_circle_rounded, size: 19, color: ColorConstant.accent),
                        ],
                      ),
                    ),
                  ),
                ),
            ],
          ),
        );
      },
    );
  }
}

/// A single on/off switch for notifications. There is no delivery mechanism
/// yet - this just persists the preference locally for when V2 adds it.
class _NotificationsSheet extends StatelessWidget {
  const _NotificationsSheet({required this.prefs});

  final NotificationPrefs prefs;

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: prefs,
      builder: (context, _) {
        final isDark = context.theme.brightness == Brightness.dark;
        final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;
        final inkFaint = isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

        return Container(
          decoration: BoxDecoration(
            color: context.theme.scaffoldBackgroundColor,
            borderRadius: const BorderRadius.vertical(top: Radius.circular(24)),
          ),
          padding: const EdgeInsets.fromLTRB(20, 20, 20, 32),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text('Notifications', style: AppTheme.headlineSmall.copyWith(color: ink)),
              const SizedBox(height: 4),
              Text('Turn order and offer updates on or off.',
                  style: TextStyle(fontSize: 12.5, color: inkFaint)),
              const SizedBox(height: 16),
              SwitchListTile(
                contentPadding: EdgeInsets.zero,
                title: Text('Notifications', style: TextStyle(fontSize: 14, fontWeight: FontWeight.w600, color: ink)),
                value: prefs.enabled,
                activeThumbColor: ColorConstant.accent,
                onChanged: (value) => prefs.setEnabled(value),
              ),
            ],
          ),
        );
      },
    );
  }
}

/// Change-password sheet: old / new / confirm, then calls
/// `AuthState.changePassword` (POST /auth/me/password). The backend verifies
/// the old password against the stored hash before replacing it, so a wrong
/// old password comes back as an error shown inline.
class _ChangePasswordSheet extends StatefulWidget {
  const _ChangePasswordSheet({required this.auth});

  final AuthState auth;

  @override
  State<_ChangePasswordSheet> createState() => _ChangePasswordSheetState();
}

class _ChangePasswordSheetState extends State<_ChangePasswordSheet> {
  final _formKey = GlobalKey<FormState>();
  final _oldCtrl = TextEditingController();
  final _newCtrl = TextEditingController();
  final _confirmCtrl = TextEditingController();
  bool _submitting = false;

  @override
  void dispose() {
    _oldCtrl.dispose();
    _newCtrl.dispose();
    _confirmCtrl.dispose();
    super.dispose();
  }

  String? _validateNew(String? val) {
    if (val == null || val.isEmpty) return context.trOnce('auth.fieldRequired');
    if (val.length < 8) return context.trOnce('auth.passwordTooShort');
    final hasLower = val.toLowerCase() != val;
    final hasUpper = val.toUpperCase() != val;
    if (!hasLower || !hasUpper) {
      return 'Use both uppercase and lowercase letters';
    }
    if (!val.contains(RegExp(r'\d'))) return 'Include at least one number';
    if (val == _oldCtrl.text) {
      return 'New password must be different from the old one';
    }
    return null;
  }

  Future<void> _submit() async {
    if (!_formKey.currentState!.validate()) return;
    if (_newCtrl.text != _confirmCtrl.text) {
      Fluttertoast.showToast(msg: context.trOnce('settings.passwordsDontMatch'));
      return;
    }
    setState(() => _submitting = true);
    final ok = await widget.auth.changePassword(
      oldPassword: _oldCtrl.text,
      newPassword: _newCtrl.text,
    );
    if (!mounted) return;
    setState(() => _submitting = false);
    if (ok) {
      Navigator.pop(context);
      Fluttertoast.showToast(msg: context.trOnce('settings.passwordChanged'));
    } else {
      Fluttertoast.showToast(msg: widget.auth.error ?? 'Could not change password.');
    }
  }

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;
    final inkFaint = isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.of(context).viewInsets.bottom),
      child: Container(
        decoration: BoxDecoration(
          color: context.theme.scaffoldBackgroundColor,
          borderRadius: const BorderRadius.vertical(top: Radius.circular(24)),
        ),
        padding: const EdgeInsets.fromLTRB(20, 20, 20, 24),
        child: Form(
          key: _formKey,
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(context.tr('settings.changePassword'),
                  style: AppTheme.headlineSmall.copyWith(color: ink)),
              const SizedBox(height: 4),
              Text(context.tr('settings.enterCurrentThenNew'),
                  style: TextStyle(fontSize: 12.5, color: inkFaint)),
              const SizedBox(height: 12),
              CustomTextField(
                controller: _oldCtrl,
                labelText: context.tr('settings.oldPassword'),
                obscureText: true,
                validator: (val) => (val == null || val.isEmpty)
                    ? context.trOnce('auth.fieldRequired')
                    : null,
              ),
              CustomTextField(
                controller: _newCtrl,
                labelText: context.tr('settings.newPassword'),
                obscureText: true,
                validator: _validateNew,
              ),
              CustomTextField(
                controller: _confirmCtrl,
                labelText: context.tr('settings.confirmNewPassword'),
                obscureText: true,
                textInputAction: TextInputAction.done,
                validator: (val) => (val == null || val.isEmpty)
                    ? context.trOnce('auth.fieldRequired')
                    : null,
              ),
              const SizedBox(height: 20),
              SizedBox(
                width: double.infinity,
                height: 48,
                child: FilledButton(
                  onPressed: _submitting ? null : _submit,
                  child: Text(_submitting
                      ? context.tr('settings.changing')
                      : context.tr('common.change')),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
