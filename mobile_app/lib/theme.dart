import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:google_fonts/google_fonts.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'components/colors.dart';

class AppTheme {
  static final lightTheme = ThemeData(
    colorScheme: ColorScheme.fromSeed(
      seedColor: ColorConstant.accent,
      surfaceTint: Colors.white,
      brightness: Brightness.light,
    ).copyWith(
      surface: ColorConstant.bg,
      primary: ColorConstant.accent,
    ),
    useMaterial3: true,
    scaffoldBackgroundColor: ColorConstant.bg,
    textTheme: GoogleFonts.manropeTextTheme().copyWith(
      headlineLarge: headlineLarge,
      headlineMedium: headlineMedium,
      headlineSmall: headlineSmall,
      bodyLarge: bodyLarge,
      bodyMedium: bodyMedium,
      bodySmall: bodySmall,
    ),
    appBarTheme: AppBarTheme(
      backgroundColor: ColorConstant.bg,
      systemOverlayStyle: SystemUiOverlayStyle(
        statusBarColor: Colors.transparent,
        statusBarIconBrightness: Brightness.dark,
        statusBarBrightness: Brightness.light,
        systemNavigationBarColor: ColorConstant.bg,
      ),
    ),
    dialogTheme: DialogThemeData(
        surfaceTintColor: ColorConstant.surface, backgroundColor: ColorConstant.surface),
    listTileTheme: ListTileThemeData(
      titleTextStyle: bodyMedium.copyWith(fontWeight: FontWeight.normal),
    ),
    // card color is used here to for icon button bg color
    cardColor: ColorConstant.surface2,
  );

  // ==========================================================================================

  static final darkTheme = ThemeData(
    colorScheme: ColorScheme.fromSeed(
      seedColor: ColorConstant.accent,
      brightness: Brightness.dark,
    ).copyWith(
      surface: ColorConstant.bgDark,
      primary: ColorConstant.accent,
    ),
    useMaterial3: true,
    scaffoldBackgroundColor: ColorConstant.bgDark,
    textTheme: GoogleFonts.manropeTextTheme().copyWith(
      headlineLarge: headlineLarge.dark(),
      headlineMedium: headlineMedium.dark(),
      headlineSmall: headlineSmall.dark(),
      bodyLarge: bodyLarge.dark(),
      bodyMedium: bodyMedium.dark(),
      bodySmall: bodySmall.dark(),
    ),
    appBarTheme: AppBarTheme(
      backgroundColor: ColorConstant.bgDark,
      systemOverlayStyle: SystemUiOverlayStyle(
        statusBarColor: Colors.transparent,
        statusBarIconBrightness: Brightness.light,
        statusBarBrightness: Brightness.dark,
        systemNavigationBarColor: ColorConstant.bgDark,
      ),
    ),
    bottomNavigationBarTheme: BottomNavigationBarThemeData(
      backgroundColor: ColorConstant.bgDark2,
    ),
    dialogTheme: DialogThemeData(
        surfaceTintColor: ColorConstant.inkOnDark, backgroundColor: ColorConstant.bgDark2),
    listTileTheme: ListTileThemeData(
      titleTextStyle: bodyMedium.dark().copyWith(fontWeight: FontWeight.normal),
      iconColor: ColorConstant.inkOnDark,
    ),
    // card color is used here to for icon button bg color
    cardColor: ColorConstant.bgDark2,
    iconTheme: IconThemeData(color: ColorConstant.inkOnDark),
  );

  // ========================================================================================== //

  static final _display = GoogleFonts.frauncesTextTheme();

  // Headline 1 - display serif, 34px
  static TextStyle get headlineLarge => _display.headlineLarge!.copyWith(
      fontSize: 34, fontWeight: FontWeight.w500, color: ColorConstant.ink);

  // Headline 2 - display serif, 28px
  static TextStyle get headlineMedium => _display.headlineMedium!.copyWith(
      fontSize: 24, fontWeight: FontWeight.w500, color: ColorConstant.ink);

  // Headline 3 - display serif, 22px
  static TextStyle get headlineSmall => _display.headlineSmall!.copyWith(
      fontSize: 19, fontWeight: FontWeight.w500, color: ColorConstant.ink);

  // Body 1
  // 17px Medium
  static const bodyLarge = TextStyle(
      fontSize: 17, fontWeight: FontWeight.normal, color: ColorConstant.ink);

  // Body 2
  // 15px Medium
  static const bodyMedium = TextStyle(
      fontSize: 15, fontWeight: FontWeight.normal, color: ColorConstant.ink);

  // Body 3
  // 13px Medium
  static const bodySmall = TextStyle(
      fontSize: 13, fontWeight: FontWeight.normal, color: ColorConstant.ink);
}

// A theme notifier to change and save theme mode (light/dark)
class ThemeNotifier extends ChangeNotifier {
  final String key = "themeMode";
  SharedPreferences? prefs;
  late ThemeMode _themeMode;

  ThemeMode get themeMode => _themeMode;

  ThemeNotifier() {
    _themeMode = ThemeMode.system;
    loadFromPrefs();
  }

  Future<void> toggleTheme(ThemeMode themeMode) async {
    await _initPrefs();
    prefs?.setString(key, themeMode.name);
    _themeMode = themeMode;
    notifyListeners();
  }

  Future<void> _initPrefs() async {
    prefs ??= await SharedPreferences.getInstance();
  }

  Future<void> loadFromPrefs() async {
    await _initPrefs();

    switch (prefs?.getString(key)) {
      case 'system':
        _themeMode = ThemeMode.system;
      case 'light':
        _themeMode = ThemeMode.light;
      case 'dark':
        _themeMode = ThemeMode.light;
      default:
        _themeMode = ThemeMode.system;
    }
    notifyListeners();
  }
}
