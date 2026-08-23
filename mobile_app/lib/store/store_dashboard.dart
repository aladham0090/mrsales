import 'package:flutter/material.dart';
import 'package:mr_sales/components/mr_sales_bottom_nav.dart';
import 'package:mr_sales/settings_screen.dart';
import 'package:mr_sales/store/store_drawer.dart';
import 'package:mr_sales/store/store_orders_screen.dart';
import 'package:mr_sales/store/store_placeholder_screen.dart';

/// Store bottom-nav shell: Chat, Orders, Products, Reports, Settings (5
/// icons - one more than the customer shell), plus the store-only slide-bar
/// drawer for secondary tools (Locations, Discounts, Subscription, etc).
class StoreDashboard extends StatefulWidget {
  const StoreDashboard({super.key, this.storeName = 'Nile Grocers'});

  final String storeName;

  @override
  State<StoreDashboard> createState() => _StoreDashboardState();
}

class _StoreDashboardState extends State<StoreDashboard> {
  final _scaffoldKey = GlobalKey<ScaffoldState>();
  final _pageController = PageController();
  int _selectedIndex = 0;

  static const _items = [
    MrSalesNavItem(icon: Icons.chat_bubble_outline_rounded, label: 'Chat'),
    MrSalesNavItem(icon: Icons.receipt_long_outlined, label: 'Orders'),
    MrSalesNavItem(icon: Icons.inventory_2_outlined, label: 'Products'),
    MrSalesNavItem(icon: Icons.bar_chart_rounded, label: 'Reports'),
    MrSalesNavItem(icon: Icons.settings_outlined, label: 'Settings'),
  ];

  void _openDrawer() => _scaffoldKey.currentState?.openDrawer();

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      key: _scaffoldKey,
      drawer: StoreDrawer(storeName: widget.storeName),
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
            storeName: widget.storeName,
            onOpenDrawer: _openDrawer,
          ),
          StorePlaceholderScreen(
            title: 'Products',
            icon: Icons.inventory_2_outlined,
            description: 'Manage your product catalog - add items, set '
                'prices, and track availability.',
            onOpenDrawer: _openDrawer,
          ),
          StorePlaceholderScreen(
            title: 'Reports',
            icon: Icons.bar_chart_rounded,
            description: 'Sales summaries, top products, and customer '
                'insights for your store.',
            onOpenDrawer: _openDrawer,
          ),
          const SettingsScreen(),
        ],
      ),
      bottomNavigationBar: MrSalesBottomNav(
        items: _items,
        selectedIndex: _selectedIndex,
        onSelect: (index) {
          setState(() => _selectedIndex = index);
          _pageController.jumpToPage(index);
        },
      ),
    );
  }
}
