import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/intro_screen.dart';
import 'package:mr_sales/state/auth_state.dart';
import 'package:mr_sales/store/store_assistant_screen.dart';
import 'package:mr_sales/store/store_discounts_screen.dart';
import 'package:mr_sales/store/store_inventory_report_screen.dart';
import 'package:mr_sales/store/store_locations_screen.dart';
import 'package:mr_sales/store/store_profile_screen.dart';
import 'package:mr_sales/store/store_purchase_orders_screen.dart';
import 'package:mr_sales/store/store_suppliers_screen.dart';
import 'package:mr_sales/store/store_staff_screen.dart';
import 'package:mr_sales/store/store_subscription_screen.dart';

/// Store-only slide-bar drawer: secondary management tools that don't fit
/// the 5-icon bottom nav (Chat, Orders, Products, Reports, Settings).
///
/// UI-only for this pass - items are not wired to real screens yet (that is
/// tomorrow's backend-wiring pass per the founder's plan).
class StoreDrawer extends StatelessWidget {
  const StoreDrawer({super.key, required this.storeName});

  final String storeName;

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final surface = isDark ? ColorConstant.bgDark2 : ColorConstant.surface;
    final line = isDark ? ColorConstant.bgDark2 : ColorConstant.line;
    final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;
    final inkFaint = isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

    return Drawer(
      backgroundColor: surface,
      surfaceTintColor: surface,
      width: 308,
      child: SafeArea(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(22, 8, 22, 20),
              child: Row(
                children: [
                  Container(
                    width: 46,
                    height: 46,
                    decoration: BoxDecoration(
                      gradient: const LinearGradient(
                        begin: Alignment.topLeft,
                        end: Alignment.bottomRight,
                        colors: [ColorConstant.accent, ColorConstant.accentDark],
                      ),
                      borderRadius: BorderRadius.circular(16),
                    ),
                    alignment: Alignment.center,
                    child: Text(
                      storeName.isNotEmpty ? storeName[0].toUpperCase() : '?',
                      style: const TextStyle(color: Colors.white, fontSize: 18, fontWeight: FontWeight.w600),
                    ),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(storeName, style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700, color: ink)),
                        Text('Store account', style: TextStyle(fontSize: 12, color: inkFaint)),
                      ],
                    ),
                  ),
                ],
              ),
            ),
            Divider(height: 1, color: line),
            Expanded(
              child: ListView(
                padding: const EdgeInsets.symmetric(vertical: 14, horizontal: 10),
                children: [
                  _SectionLabel('Manage', color: inkFaint),
                  _DrawerTile(icon: Icons.inventory_2_outlined, label: 'Products', ink: ink, active: true),
                  _DrawerTile(
                    icon: Icons.location_on_outlined,
                    label: 'Locations',
                    ink: ink,
                    onTap: () {
                      Navigator.pop(context);
                      Navigator.push(
                        context,
                        MaterialPageRoute(builder: (context) => const StoreLocationsScreen()),
                      );
                    },
                  ),
                  _DrawerTile(
                    icon: Icons.local_offer_outlined,
                    label: 'Discounts',
                    ink: ink,
                    onTap: () {
                      Navigator.pop(context);
                      Navigator.push(
                        context,
                        MaterialPageRoute(builder: (context) => const StoreDiscountsScreen()),
                      );
                    },
                  ),
                  _DrawerTile(
                    icon: Icons.grid_view_rounded,
                    label: 'Subscription',
                    ink: ink,
                    onTap: () {
                      Navigator.pop(context);
                      Navigator.push(
                        context,
                        MaterialPageRoute(builder: (context) => const StoreSubscriptionScreen()),
                      );
                    },
                  ),
                  const SizedBox(height: 8),
                  _SectionLabel('Insights', color: inkFaint),
                  _DrawerTile(
                    icon: Icons.auto_awesome_outlined,
                    label: 'Assistant',
                    ink: ink,
                    onTap: () {
                      Navigator.pop(context);
                      Navigator.push(
                        context,
                        MaterialPageRoute(
                            builder: (context) => const StoreAssistantScreen()),
                      );
                    },
                  ),
                  const SizedBox(height: 8),
                  _SectionLabel('Stock & purchasing', color: inkFaint),
                  _DrawerTile(
                    icon: Icons.warehouse_outlined,
                    label: 'Inventory',
                    ink: ink,
                    onTap: () {
                      Navigator.pop(context);
                      Navigator.push(
                        context,
                        MaterialPageRoute(
                            builder: (context) =>
                                const StoreInventoryReportScreen()),
                      );
                    },
                  ),
                  _DrawerTile(
                    icon: Icons.local_shipping_outlined,
                    label: 'Suppliers',
                    ink: ink,
                    onTap: () {
                      Navigator.pop(context);
                      Navigator.push(
                        context,
                        MaterialPageRoute(
                            builder: (context) => const StoreSuppliersScreen()),
                      );
                    },
                  ),
                  _DrawerTile(
                    icon: Icons.receipt_long_outlined,
                    label: 'Purchase orders',
                    ink: ink,
                    onTap: () {
                      Navigator.pop(context);
                      Navigator.push(
                        context,
                        MaterialPageRoute(
                            builder: (context) =>
                                const StorePurchaseOrdersScreen()),
                      );
                    },
                  ),
                  const SizedBox(height: 8),
                  _SectionLabel('Team', color: inkFaint),
                  _DrawerTile(
                    icon: Icons.group_outlined,
                    label: 'Staff & roles',
                    ink: ink,
                    onTap: () {
                      Navigator.pop(context);
                      Navigator.push(
                        context,
                        MaterialPageRoute(builder: (context) => const StoreStaffScreen()),
                      );
                    },
                  ),
                  _DrawerTile(
                    icon: Icons.storefront_outlined,
                    label: 'Store profile',
                    ink: ink,
                    onTap: () {
                      Navigator.pop(context);
                      Navigator.push(
                        context,
                        MaterialPageRoute(builder: (context) => const StoreProfileScreen()),
                      );
                    },
                  ),
                ],
              ),
            ),
            Divider(height: 1, color: line),
            Padding(
              padding: const EdgeInsets.fromLTRB(22, 14, 22, 20),
              child: InkWell(
                onTap: () async {
                  await context.read<AuthState>().signOut();
                  if (!context.mounted) return;
                  Navigator.pushAndRemoveUntil(
                    context,
                    MaterialPageRoute(builder: (context) => const IntroductionScreen()),
                    (route) => false,
                  );
                },
                child: Row(
                  children: [
                    Icon(Icons.logout_rounded, size: 17, color: inkFaint),
                    const SizedBox(width: 10),
                    Text('Sign out', style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: inkFaint)),
                  ],
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _SectionLabel extends StatelessWidget {
  const _SectionLabel(this.label, {required this.color});

  final String label;
  final Color color;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(14, 8, 14, 6),
      child: Text(
        label.toUpperCase(),
        style: TextStyle(fontSize: 11, fontWeight: FontWeight.w700, letterSpacing: 0.6, color: color),
      ),
    );
  }
}

class _DrawerTile extends StatelessWidget {
  const _DrawerTile({
    required this.icon,
    required this.label,
    required this.ink,
    this.active = false,
    this.onTap,
  });

  final IconData icon;
  final String label;
  final Color ink;
  final bool active;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 1),
      child: Material(
        color: active ? ColorConstant.accentSoft : Colors.transparent,
        borderRadius: BorderRadius.circular(14),
        child: InkWell(
          borderRadius: BorderRadius.circular(14),
          onTap: onTap ?? () => Navigator.pop(context),
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
            child: Row(
              children: [
                Icon(icon, size: 19, color: active ? ColorConstant.accent : ink),
                const SizedBox(width: 13),
                Text(
                  label,
                  style: TextStyle(
                    fontSize: 14,
                    fontWeight: active ? FontWeight.w700 : FontWeight.w600,
                    color: active ? ColorConstant.accent : ink,
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
