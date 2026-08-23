import 'package:flutter/material.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/intro_screen.dart';
import 'package:mr_sales/state/auth_state.dart';
import 'package:mr_sales/state/cart_state.dart';
import 'package:mr_sales/theme.dart';
import 'package:provider/provider.dart';

/// Settings screen shared by the customer nav's 4th tab and the store nav's
/// 5th tab. Sign out calls the real /auth/logout endpoint and clears the
/// stored session; the other tiles are still placeholders.
class SettingsScreen extends StatelessWidget {
  const SettingsScreen({super.key});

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
          _SettingsTile(icon: Icons.person_outline_rounded, label: 'Account', surface: surface, line: line, ink: ink),
          _SettingsTile(icon: Icons.lock_outline_rounded, label: 'Password', surface: surface, line: line, ink: ink),
          _SettingsTile(icon: Icons.notifications_none_rounded, label: 'Notifications', surface: surface, line: line, ink: ink),
          _SettingsTile(icon: Icons.dark_mode_outlined, label: 'Appearance', surface: surface, line: line, ink: ink),
          _SettingsTile(icon: Icons.help_outline_rounded, label: 'Help & support', surface: surface, line: line, ink: ink),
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
