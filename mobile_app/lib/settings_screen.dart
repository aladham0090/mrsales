import 'package:flutter/material.dart';
import 'package:mr_sales/account_screen.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/help_support_screen.dart';
import 'package:mr_sales/intro_screen.dart';
import 'package:mr_sales/state/auth_state.dart';
import 'package:mr_sales/state/cart_state.dart';
import 'package:mr_sales/state/notification_prefs.dart';
import 'package:mr_sales/theme.dart';
import 'package:provider/provider.dart';

/// Settings screen shared by the customer nav's 4th tab and the store nav's
/// 5th tab. Sign out calls the real /auth/logout endpoint and clears the
/// stored session; Appearance and Notifications are wired to real local
/// preferences; Account/Password/Help & support remain placeholders.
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
          Text('Settings', style: AppTheme.headlineMedium.copyWith(color: ink)),
          const SizedBox(height: 20),
          _SettingsTile(
            icon: Icons.person_outline_rounded,
            label: 'Account',
            surface: surface,
            line: line,
            ink: ink,
            onTap: () => Navigator.push(
                context, MaterialPageRoute(builder: (_) => const AccountScreen())),
          ),
          _SettingsTile(icon: Icons.lock_outline_rounded, label: 'Password', surface: surface, line: line, ink: ink),
          _SettingsTile(
            icon: Icons.notifications_none_rounded,
            label: 'Notifications',
            surface: surface,
            line: line,
            ink: ink,
            onTap: () => _openNotificationsSheet(context),
          ),
          _SettingsTile(
            icon: Icons.dark_mode_outlined,
            label: 'Appearance',
            surface: surface,
            line: line,
            ink: ink,
            onTap: () => _openAppearanceSheet(context),
          ),
          _SettingsTile(
            icon: Icons.help_outline_rounded,
            label: 'Help & support',
            surface: surface,
            line: line,
            ink: ink,
            onTap: () => Navigator.push(
                context, MaterialPageRoute(builder: (_) => const HelpSupportScreen())),
          ),
          const SizedBox(height: 16),
          _SettingsTile(
            icon: Icons.logout_rounded,
            label: 'Sign out',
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
