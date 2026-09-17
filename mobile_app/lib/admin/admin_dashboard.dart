import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/admin/admin_audit_screen.dart';
import 'package:mr_sales/admin/admin_billing_screen.dart';
import 'package:mr_sales/admin/admin_login_screen.dart';
import 'package:mr_sales/admin/admin_overview_screen.dart';
import 'package:mr_sales/admin/admin_stores_screen.dart';
import 'package:mr_sales/admin/admin_users_screen.dart';
import 'package:mr_sales/components/mr_sales_bottom_nav.dart';
import 'package:mr_sales/state/auth_state.dart';

/// Admin dashboard shell: Overview, Stores, Users, Billing, Security/Audit -
/// the 5 sections scoped for this round (System Health and Support are
/// explicitly deferred, no monitoring/ticketing infrastructure exists yet
/// for either, so no nav entries for them either - a dead-end tile is worse
/// than no tile).
///
/// Same bottom-nav shell pattern as StoreDashboard, standalone rather than
/// nested inside it - this is a different identity context entirely
/// (AuthStatus.admin), not a store-side screen.
class AdminDashboard extends StatefulWidget {
  const AdminDashboard({super.key});

  @override
  State<AdminDashboard> createState() => _AdminDashboardState();
}

class _AdminDashboardState extends State<AdminDashboard> {
  final _pageController = PageController();
  int _selectedIndex = 0;

  static const _items = [
    MrSalesNavItem(icon: Icons.dashboard_outlined, label: 'Overview'),
    MrSalesNavItem(icon: Icons.storefront_outlined, label: 'Stores'),
    MrSalesNavItem(icon: Icons.people_outline, label: 'Users'),
    MrSalesNavItem(icon: Icons.payments_outlined, label: 'Billing'),
    MrSalesNavItem(icon: Icons.shield_outlined, label: 'Audit'),
  ];

  Future<void> _signOut() async {
    await context.read<AuthState>().signOut();
    if (!mounted) return;
    Navigator.pushAndRemoveUntil(
      context,
      MaterialPageRoute(builder: (context) => const AdminLoginScreen()),
      (route) => false,
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Admin Command Center'),
        actions: [
          IconButton(
            icon: const Icon(Icons.logout),
            tooltip: 'Sign out',
            onPressed: _signOut,
          ),
        ],
      ),
      body: PageView(
        physics: const NeverScrollableScrollPhysics(),
        controller: _pageController,
        children: const [
          AdminOverviewScreen(),
          AdminStoresScreen(),
          AdminUsersScreen(),
          AdminBillingScreen(),
          AdminAuditScreen(),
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
