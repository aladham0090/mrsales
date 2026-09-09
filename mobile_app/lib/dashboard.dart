import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:fluttertoast/fluttertoast.dart';
import 'package:mr_sales/chat_screen.dart';
import 'package:mr_sales/components/mr_sales_bottom_nav.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/home_screen.dart';
import 'package:mr_sales/l10n/app_strings.dart';
import 'package:mr_sales/orders_screen.dart';
import 'package:mr_sales/settings_screen.dart';

var dashboardScaffoldKey = GlobalKey<ScaffoldState>();

/// Customer bottom-nav shell: Chat, Shop, Orders, Settings.
///
/// No slide-bar drawer on the customer side - that is store-only
/// (see [StoreDashboard]).
class Dashboard extends StatefulWidget {
  const Dashboard({super.key});

  @override
  State<Dashboard> createState() => _DashboardState();
}

class _DashboardState extends State<Dashboard> {
  final pageController = PageController();
  int selectedIndex = 0;
  bool pop = false;

  List<MrSalesNavItem> _items(BuildContext context) => [
        MrSalesNavItem(
            icon: Icons.chat_bubble_outline_rounded, label: context.tr('nav.chat')),
        MrSalesNavItem(
            icon: Icons.storefront_outlined, label: context.tr('nav.shop')),
        MrSalesNavItem(
            icon: Icons.receipt_long_outlined, label: context.tr('nav.orders')),
        MrSalesNavItem(
            icon: Icons.settings_outlined, label: context.tr('nav.settings')),
      ];

  @override
  Widget build(BuildContext context) {
    final bgColor = context.theme.scaffoldBackgroundColor;
    final systemOverlay = context.theme.appBarTheme.systemOverlayStyle;

    return AnnotatedRegion<SystemUiOverlayStyle>(
      value: systemOverlay!.copyWith(systemNavigationBarColor: bgColor),
      child: WillPopScope(
        onWillPop: () async {
          if (Theme.of(context).platform == TargetPlatform.iOS) {
            return true;
          }
          if (pop) {
            return true;
          }
          Fluttertoast.showToast(msg: context.trOnce('cust.pressAgainToExit'));
          pop = true;
          Timer(const Duration(seconds: 2), () {
            pop = false;
          });
          return false;
        },
        child: Scaffold(
          key: dashboardScaffoldKey,
          body: PageView(
            physics: const NeverScrollableScrollPhysics(),
            controller: pageController,
            children: const [
              ChatScreen(),
              HomeScreen(),
              OrdersScreen(),
              SettingsScreen(),
            ],
          ),
          bottomNavigationBar: MrSalesBottomNav(
            items: _items(context),
            selectedIndex: selectedIndex,
            onSelect: (index) {
              setState(() => selectedIndex = index);
              pageController.jumpToPage(index);
            },
          ),
        ),
      ),
    );
  }
}
