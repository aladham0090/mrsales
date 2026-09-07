import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// App language preference (V1.0.0.7). English is the default and the base
/// language every string is authored in; Arabic is an opt-in translation
/// layer that also flips the app to RTL.
///
/// Same ChangeNotifier + SharedPreferences shape as [ThemeNotifier]. The
/// actual strings live in `lib/l10n/app_strings.dart`; this only tracks
/// which locale is active.
class LocaleNotifier extends ChangeNotifier {
  static const _key = 'appLocale';

  /// The locales the app ships translations for. Order is display order in
  /// the language picker.
  static const supported = <Locale>[Locale('en'), Locale('ar')];

  SharedPreferences? _prefs;
  Locale _locale = const Locale('en');

  LocaleNotifier() {
    _load();
  }

  Locale get locale => _locale;
  bool get isArabic => _locale.languageCode == 'ar';
  TextDirection get textDirection =>
      isArabic ? TextDirection.rtl : TextDirection.ltr;

  Future<void> setLocale(Locale locale) async {
    if (locale.languageCode == _locale.languageCode) return;
    await _initPrefs();
    await _prefs?.setString(_key, locale.languageCode);
    _locale = locale;
    notifyListeners();
  }

  Future<void> _initPrefs() async {
    _prefs ??= await SharedPreferences.getInstance();
  }

  Future<void> _load() async {
    await _initPrefs();
    final code = _prefs?.getString(_key);
    if (code == 'ar') {
      _locale = const Locale('ar');
    } else {
      _locale = const Locale('en');
    }
    notifyListeners();
  }
}
