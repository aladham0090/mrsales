import 'package:flutter/material.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/extensions/context_extension.dart';

/// One tab in [MrSalesBottomNav].
class MrSalesNavItem {
  const MrSalesNavItem({required this.icon, required this.label});

  final IconData icon;
  final String label;
}

/// The app's shared bottom navigation bar.
///
/// Used with 4 items for the customer flow (Chat, Shop, Orders, Settings)
/// and 5 items for the store flow (Chat, Orders, Products, Reports,
/// Settings), per the approved design concept. The active tab gets a soft
/// pill background behind its icon, matching the design's accent-soft chip.
class MrSalesBottomNav extends StatelessWidget {
  const MrSalesBottomNav({
    super.key,
    required this.items,
    required this.selectedIndex,
    required this.onSelect,
  });

  final List<MrSalesNavItem> items;
  final int selectedIndex;
  final ValueChanged<int> onSelect;

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final surface = isDark ? ColorConstant.bgDark2 : ColorConstant.surface;
    final line = isDark ? ColorConstant.bgDark2 : ColorConstant.line;
    final inactive = isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

    return Container(
      decoration: BoxDecoration(
        color: surface,
        border: Border(top: BorderSide(color: line)),
      ),
      padding: EdgeInsets.only(
        top: 8,
        bottom: 8 + context.bottomViewPadding,
        left: 8,
        right: 8,
      ),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceAround,
        children: [
          for (var i = 0; i < items.length; i++)
            _NavButton(
              item: items[i],
              active: i == selectedIndex,
              inactiveColor: inactive,
              onTap: () => onSelect(i),
            ),
        ],
      ),
    );
  }
}

class _NavButton extends StatelessWidget {
  const _NavButton({
    required this.item,
    required this.active,
    required this.inactiveColor,
    required this.onTap,
  });

  final MrSalesNavItem item;
  final bool active;
  final Color inactiveColor;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final color = active ? ColorConstant.accent : inactiveColor;

    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(14),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            AnimatedContainer(
              duration: const Duration(milliseconds: 180),
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
              decoration: BoxDecoration(
                color: active ? ColorConstant.accentSoft : Colors.transparent,
                borderRadius: BorderRadius.circular(12),
              ),
              child: Icon(item.icon, size: 20, color: color),
            ),
            const SizedBox(height: 3),
            Text(
              item.label,
              style: TextStyle(
                fontSize: 10.5,
                fontWeight: active ? FontWeight.w700 : FontWeight.w600,
                color: color,
              ),
            ),
          ],
        ),
      ),
    );
  }
}
