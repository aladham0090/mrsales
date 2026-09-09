import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/l10n/app_strings.dart';
import 'package:mr_sales/state/locale_notifier.dart';
import 'package:mr_sales/theme.dart';

/// Shared English / العربية picker. Used from Settings and from the
/// pre-login intro screen so the customer can switch language before
/// signing in. English is the default; picking Arabic flips the whole app
/// to RTL. Persists via [LocaleNotifier] (SharedPreferences) — no backend.
class LanguagePickerSheet extends StatelessWidget {
  const LanguagePickerSheet({super.key});

  static const _options = [
    (code: 'en', labelKey: 'settings.languageEnglish'),
    (code: 'ar', labelKey: 'settings.languageArabic'),
  ];

  /// Opens the picker as a modal bottom sheet.
  static Future<void> show(BuildContext context) {
    return showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (_) => const LanguagePickerSheet(),
    );
  }

  @override
  Widget build(BuildContext context) {
    final notifier = context.watch<LocaleNotifier>();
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
                            style: TextStyle(
                                fontSize: 14, fontWeight: FontWeight.w600, color: ink)),
                      ),
                      if (current == option.code)
                        const Icon(Icons.check_circle_rounded,
                            size: 19, color: ColorConstant.accent),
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
