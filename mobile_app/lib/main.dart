import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:mr_sales/admin/admin_login_screen.dart';
import 'package:mr_sales/splash_screen.dart';
import 'package:mr_sales/state/auth_state.dart';
import 'package:mr_sales/state/cart_state.dart';
import 'package:mr_sales/state/locale_notifier.dart';
import 'package:mr_sales/state/notification_prefs.dart';
import 'package:mr_sales/theme.dart';
import 'package:provider/provider.dart';

void main() {
  runApp(const MyApp());
}

class MyApp extends StatelessWidget {
  const MyApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MultiProvider(
      providers: [
        ChangeNotifierProvider(create: (_) => ThemeNotifier()),
        ChangeNotifierProvider(create: (_) => LocaleNotifier()),
        ChangeNotifierProvider(create: (_) => AuthState()),
        ChangeNotifierProvider(create: (_) => CartState()),
        ChangeNotifierProvider(create: (_) => NotificationPrefs()),
      ],
      child: Consumer2<ThemeNotifier, LocaleNotifier>(
        builder: (context, themeNotifier, localeNotifier, child) {
          return MaterialApp(
            title: 'Mr.Sales',
            debugShowCheckedModeBanner: false,
            themeMode: themeNotifier.themeMode,
            theme: AppTheme.lightTheme,
            darkTheme: AppTheme.darkTheme,
            locale: localeNotifier.locale,
            supportedLocales: LocaleNotifier.supported,
            localizationsDelegates: const [
              GlobalMaterialLocalizations.delegate,
              GlobalWidgetsLocalizations.delegate,
              GlobalCupertinoLocalizations.delegate,
            ],
            home: const SplashScreen(),
            // AdminLoginScreen is reachable ONLY by name (deep link or
            // manually typed route) - it is never linked from
            // intro_screen.dart, any sign-in screen, or any drawer.
            routes: {
              AdminLoginScreen.routeName: (context) => const AdminLoginScreen(),
            },
          );
        },
      ),
    );
  }
}
