import 'package:flutter/material.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/theme.dart';

/// Shared placeholder body for store tabs not yet built out (Orders,
/// Products, Reports). Keeps the 5-icon nav fully navigable while the real
/// screens are built in a later pass.
class StorePlaceholderScreen extends StatelessWidget {
  const StorePlaceholderScreen({
    super.key,
    required this.title,
    required this.icon,
    required this.description,
    required this.onOpenDrawer,
  });

  final String title;
  final IconData icon;
  final String description;
  final VoidCallback onOpenDrawer;

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final surface = isDark ? ColorConstant.bgDark2 : ColorConstant.surface;
    final line = isDark ? ColorConstant.bgDark2 : ColorConstant.line;
    final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;
    final inkFaint = isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

    return SafeArea(
      child: Column(
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 6, 16, 6),
            child: Row(
              children: [
                InkWell(
                  borderRadius: BorderRadius.circular(12),
                  onTap: onOpenDrawer,
                  child: Container(
                    width: 38,
                    height: 38,
                    decoration: BoxDecoration(
                      color: surface,
                      border: Border.all(color: line),
                      borderRadius: BorderRadius.circular(12),
                    ),
                    child: Icon(Icons.menu_rounded, size: 18, color: ink),
                  ),
                ),
                const SizedBox(width: 12),
                Text(title, style: AppTheme.headlineSmall.copyWith(color: ink, fontSize: 18)),
              ],
            ),
          ),
          Expanded(
            child: Center(
              child: Padding(
                padding: const EdgeInsets.symmetric(horizontal: 40),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Container(
                      width: 64,
                      height: 64,
                      decoration: BoxDecoration(color: ColorConstant.accentSoft, borderRadius: BorderRadius.circular(20)),
                      child: Icon(icon, size: 28, color: ColorConstant.accent),
                    ),
                    const SizedBox(height: 16),
                    Text(
                      description,
                      textAlign: TextAlign.center,
                      style: TextStyle(fontSize: 13.5, height: 1.5, color: inkFaint),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }
}
