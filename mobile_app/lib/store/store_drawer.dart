import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/api/entitlements_api.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/intro_screen.dart';
import 'package:mr_sales/l10n/app_strings.dart';
import 'package:mr_sales/state/auth_state.dart';
import 'package:mr_sales/store/store_assistant_screen.dart';
import 'package:mr_sales/store/store_batches_screen.dart';
import 'package:mr_sales/store/store_business_reports_screen.dart';
import 'package:mr_sales/store/store_campaigns_screen.dart';
import 'package:mr_sales/store/store_combos_screen.dart';
import 'package:mr_sales/store/store_connectors_screen.dart';
import 'package:mr_sales/store/store_discounts_screen.dart';
import 'package:mr_sales/store/store_items_screen.dart';
import 'package:mr_sales/store/store_inventory_report_screen.dart';
import 'package:mr_sales/store/store_locations_screen.dart';
import 'package:mr_sales/store/store_deliveries_screen.dart';
import 'package:mr_sales/store/store_hr_screen.dart';
import 'package:mr_sales/store/store_pos_history_screen.dart';
import 'package:mr_sales/store/store_pos_screen.dart';
import 'package:mr_sales/store/store_shifts_screen.dart';
import 'package:mr_sales/store/store_profile_screen.dart';
import 'package:mr_sales/store/store_purchase_orders_screen.dart';
import 'package:mr_sales/store/store_suppliers_screen.dart';
import 'package:mr_sales/store/store_staff_screen.dart';
import 'package:mr_sales/store/store_subscription_screen.dart';

/// Store-only slide-bar drawer: secondary management tools that don't fit
/// the 5-icon bottom nav (Chat, Orders, Categories, Reports, Settings).
///
/// Tiles are gated by the store's subscription tier (V1.0.0.4): a FREE-tier
/// store sees only Categories, Discounts, Locations, Subscription and Store
/// profile; everything else needs a paid plan. The gate is cosmetic — the
/// endpoints behind the paid tiles enforce the same entitlements server-side
/// (`GET /stores/me/entitlements` / 403 SUBSCRIPTION_REQUIRED).
class StoreDrawer extends StatelessWidget {
  const StoreDrawer({super.key, required this.storeName, required this.onJumpToTab});

  final String storeName;

  /// Jumps the parent StoreDashboard's bottom-nav PageView to a tab index,
  /// used by tiles (e.g. "Products") that mirror an existing bottom-nav tab
  /// instead of pushing a second, disconnected copy of that screen.
  final ValueChanged<int> onJumpToTab;

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final surface = isDark ? ColorConstant.bgDark2 : ColorConstant.surface;
    final line = isDark ? ColorConstant.bgDark2 : ColorConstant.line;
    final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;
    final inkFaint = isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;
    final ent = context.watch<AuthState>().storeEntitlements;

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
                        Text(context.tr('drawer.storeAccount'), style: TextStyle(fontSize: 12, color: inkFaint)),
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
                children: _tiles(context, ent, ink, inkFaint),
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
                    Text(context.tr('drawer.signOut'), style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: inkFaint)),
                  ],
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }

  /// Builds the drawer list, section by section, dropping any tile the store's
  /// tier doesn't unlock and any section left empty as a result.
  List<Widget> _tiles(
    BuildContext context,
    StoreEntitlements ent,
    Color ink,
    Color inkFaint,
  ) {
    void go(Widget screen) {
      Navigator.pop(context);
      Navigator.push(context, MaterialPageRoute(builder: (_) => screen));
    }

    List<Widget> section(String label, List<Widget> tiles) => tiles.isEmpty
        ? const []
        : [
            _SectionLabel(label, color: inkFaint),
            ...tiles,
            const SizedBox(height: 8),
          ];

    final manage = <Widget>[
      _DrawerTile(
        icon: Icons.category_outlined,
        label: context.tr('drawer.categories'),
        ink: ink,
        active: true,
        onTap: () {
          Navigator.pop(context);
          onJumpToTab(2);
        },
      ),
      _DrawerTile(
        icon: Icons.kitchen_outlined,
        label: context.tr('drawer.items'),
        ink: ink,
        onTap: () => go(const StoreItemsScreen()),
      ),
      _DrawerTile(
        icon: Icons.blender_outlined,
        label: context.tr('drawer.batches'),
        ink: ink,
        onTap: () => go(const StoreBatchesScreen()),
      ),
      _DrawerTile(
        icon: Icons.inventory_2_outlined,
        label: context.tr('drawer.combos'),
        ink: ink,
        onTap: () => go(const StoreCombosScreen()),
      ),
      if (ent.can(StoreFeature.posOrders))
        _DrawerTile(
          icon: Icons.point_of_sale_outlined,
          label: context.tr('drawer.createOrder'),
          ink: ink,
          onTap: () => go(const StorePosScreen()),
        ),
      if (ent.can(StoreFeature.posOrders))
        _DrawerTile(
          icon: Icons.receipt_long_outlined,
          label: context.tr('drawer.posSales'),
          ink: ink,
          onTap: () => go(const StorePosHistoryScreen()),
        ),
      if (ent.can(StoreFeature.posOrders))
        _DrawerTile(
          icon: Icons.timer_outlined,
          label: context.tr('drawer.shifts'),
          ink: ink,
          onTap: () => go(const StoreShiftsScreen()),
        ),
      if (ent.can(StoreFeature.posOrders))
        _DrawerTile(
          icon: Icons.delivery_dining_outlined,
          label: context.tr('drawer.deliveries'),
          ink: ink,
          onTap: () => go(const StoreDeliveriesScreen()),
        ),
      if (ent.can(StoreFeature.locations))
        _DrawerTile(
          icon: Icons.location_on_outlined,
          label: context.tr('drawer.locations'),
          ink: ink,
          onTap: () => go(const StoreLocationsScreen()),
        ),
      if (ent.can(StoreFeature.discounts))
        _DrawerTile(
          icon: Icons.local_offer_outlined,
          label: context.tr('drawer.discounts'),
          ink: ink,
          onTap: () => go(const StoreDiscountsScreen()),
        ),
      if (ent.can(StoreFeature.subscription))
        _DrawerTile(
          icon: Icons.grid_view_rounded,
          label: context.tr('drawer.subscription'),
          ink: ink,
          onTap: () => go(const StoreSubscriptionScreen()),
        ),
    ];

    final grow = <Widget>[
      if (ent.can(StoreFeature.campaigns))
        _DrawerTile(
          icon: Icons.campaign_outlined,
          label: context.tr('drawer.campaigns'),
          ink: ink,
          onTap: () => go(const StoreCampaignsScreen()),
        ),
      if (ent.can(StoreFeature.connectors))
        _DrawerTile(
          icon: Icons.hub_outlined,
          label: context.tr('drawer.connectors'),
          ink: ink,
          onTap: () => go(const StoreConnectorsScreen()),
        ),
    ];

    final insights = <Widget>[
      if (ent.can(StoreFeature.assistant))
        _DrawerTile(
          icon: Icons.auto_awesome_outlined,
          label: context.tr('drawer.assistant'),
          ink: ink,
          onTap: () => go(const StoreAssistantScreen()),
        ),
      _DrawerTile(
        icon: Icons.insights_outlined,
        label: context.tr('drawer.businessReports'),
        ink: ink,
        onTap: () => go(const StoreBusinessReportsScreen()),
      ),
    ];

    final stock = <Widget>[
      if (ent.can(StoreFeature.inventory))
        _DrawerTile(
          icon: Icons.warehouse_outlined,
          label: context.tr('drawer.inventory'),
          ink: ink,
          onTap: () => go(const StoreInventoryReportScreen()),
        ),
      if (ent.can(StoreFeature.suppliers))
        _DrawerTile(
          icon: Icons.local_shipping_outlined,
          label: context.tr('drawer.suppliers'),
          ink: ink,
          onTap: () => go(const StoreSuppliersScreen()),
        ),
      if (ent.can(StoreFeature.purchaseOrders))
        _DrawerTile(
          icon: Icons.receipt_long_outlined,
          label: context.tr('drawer.purchaseOrders'),
          ink: ink,
          onTap: () => go(const StorePurchaseOrdersScreen()),
        ),
    ];

    final team = <Widget>[
      if (ent.can(StoreFeature.staff))
        _DrawerTile(
          icon: Icons.group_outlined,
          label: context.tr('drawer.staffRoles'),
          ink: ink,
          onTap: () => go(const StoreStaffScreen()),
        ),
      if (ent.can(StoreFeature.hr))
        _DrawerTile(
          icon: Icons.payments_outlined,
          label: context.tr('drawer.hr'),
          ink: ink,
          onTap: () => go(const StoreHrScreen()),
        ),
      if (ent.can(StoreFeature.storeProfile))
        _DrawerTile(
          icon: Icons.storefront_outlined,
          label: context.tr('drawer.storeProfile'),
          ink: ink,
          onTap: () => go(const StoreProfileScreen()),
        ),
    ];

    return [
      ...section(context.tr('drawer.sectionManage'), manage),
      ...section(context.tr('drawer.sectionGrow'), grow),
      ...section(context.tr('drawer.sectionInsights'), insights),
      ...section(context.tr('drawer.sectionStock'), stock),
      ...section(context.tr('drawer.sectionTeam'), team),
    ];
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
