import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/components/mr_sales_bottom_nav.dart';
import 'package:mr_sales/l10n/app_strings.dart';
import 'package:mr_sales/settings_screen.dart';
import 'package:mr_sales/state/auth_state.dart';
import 'package:mr_sales/store/store_categories_screen.dart';
import 'package:mr_sales/store/store_drawer.dart';
import 'package:mr_sales/store/store_orders_screen.dart';
import 'package:mr_sales/store/store_placeholder_screen.dart';
import 'package:mr_sales/store/store_reports_screen.dart';

/// Store bottom-nav shell: Chat, Orders, Categories, Reports, Settings (5
/// icons - one more than the customer shell), plus the store-only slide-bar
/// drawer for secondary tools (Locations, Discounts, Subscription, etc).
class StoreDashboard extends StatefulWidget {
  const StoreDashboard({super.key});

  @override
  State<StoreDashboard> createState() => _StoreDashboardState();
}

class _StoreDashboardState extends State<StoreDashboard> {
  final _scaffoldKey = GlobalKey<ScaffoldState>();
  final _pageController = PageController();
  int _selectedIndex = 0;

  List<MrSalesNavItem> _items(BuildContext context) => [
        MrSalesNavItem(
            icon: Icons.chat_bubble_outline_rounded, label: context.tr('nav.chat')),
        MrSalesNavItem(
            icon: Icons.receipt_long_outlined, label: context.tr('nav.orders')),
        MrSalesNavItem(
            icon: Icons.category_outlined, label: context.tr('nav.categories')),
        MrSalesNavItem(
            icon: Icons.bar_chart_rounded, label: context.tr('nav.reports')),
        MrSalesNavItem(
            icon: Icons.settings_outlined, label: context.tr('nav.settings')),
      ];

  void _openDrawer() => _scaffoldKey.currentState?.openDrawer();

  /// Jumps the bottom-nav PageView to [index] and syncs the nav bar's
  /// selected icon. Passed down to StoreDrawer so tiles that mirror a
  /// bottom-nav tab (e.g. "Categories") can jump there instead of pushing a
  /// second, disconnected copy of that screen.
  void _jumpToTab(int index) {
    setState(() => _selectedIndex = index);
    _pageController.jumpToPage(index);
  }

  @override
  Widget build(BuildContext context) {
    final storeName = context.watch<AuthState>().storeName ?? 'Your store';
    return Scaffold(
      key: _scaffoldKey,
      drawer: StoreDrawer(storeName: storeName, onJumpToTab: _jumpToTab),
      body: PageView(
        physics: const NeverScrollableScrollPhysics(),
        controller: _pageController,
        children: [
          StorePlaceholderScreen(
            title: 'Chat',
            icon: Icons.chat_bubble_outline_rounded,
            description: 'A store-side AI assistant for sales questions '
                'and order lookups is coming soon.',
            onOpenDrawer: _openDrawer,
          ),
          StoreOrdersScreen(
            storeName: storeName,
            onOpenDrawer: _openDrawer,
          ),
          StoreCategoriesScreen(
            storeName: storeName,
            onOpenDrawer: _openDrawer,
          ),
          StoreReportsScreen(
            storeName: storeName,
            onOpenDrawer: _openDrawer,
          ),
          const SettingsScreen(),
        ],
      ),
      bottomNavigationBar: MrSalesBottomNav(
        items: _items(context),
        selectedIndex: _selectedIndex,
        onSelect: (index) {
          setState(() => _selectedIndex = index);
          _pageController.jumpToPage(index);
        },
      ),
    );
  }
}
