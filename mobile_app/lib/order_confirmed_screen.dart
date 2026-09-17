import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_svg/flutter_svg.dart';
import 'package:mr_sales/api/order_api.dart';
import 'package:mr_sales/components/bottom_nav_button.dart';
import 'package:mr_sales/components/custom_appbar.dart';
import 'package:mr_sales/dashboard.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/l10n/app_strings.dart';

/// Bottom-nav index of the customer Orders tab in [Dashboard]'s PageView
/// (Chat, Shop, Orders, Settings).
const _ordersTabIndex = 2;

void _goToOrders(BuildContext context) {
  dashboardTabRequest.value = _ordersTabIndex;
  Navigator.popUntil(context, (route) => route.isFirst);
}

class OrderConfirmedScreen extends StatelessWidget {
  const OrderConfirmedScreen({super.key, required this.order});

  final Order order;

  @override
  Widget build(BuildContext context) {
    return AnnotatedRegion<SystemUiOverlayStyle>(
      value: context.theme.appBarTheme.systemOverlayStyle!,
      child: Scaffold(
        appBar: const CustomAppBar(),
        bottomNavigationBar: BottomNavButton(
          label: context.tr('orderOk.continueShopping'),
          onTap: () => Navigator.popUntil(context, (route) => route.isFirst),
        ),
        body: SafeArea(
            child: Stack(
          alignment: Alignment.center,
          children: [
            Image.asset('assets/images/mask_group.png'),
            Column(
              crossAxisAlignment: CrossAxisAlignment.center,
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                const Spacer(
                  flex: 3,
                ),
                Center(child: SvgPicture.asset('assets/images/order_confirmed.svg')),
                const SizedBox(height: 40.0),
                Column(
                  children: [
                    Text(
                      context.tr('orderOk.confirmed'),
                      style: context.headlineMedium,
                    ),
                    const SizedBox(height: 10.0),
                    Padding(
                      padding: const EdgeInsets.symmetric(horizontal: 25.0),
                      child: Text(
                        'Order #${order.id.substring(0, 8)} for ${order.formattedTotal} has been placed and is now ${order.status.toLowerCase()}.',
                        style: const TextStyle(fontSize: 15, color: Color(0xff8F959E)),
                        textAlign: TextAlign.center,
                      ),
                    ),
                  ],
                ),
                const Spacer(flex: 2),
                Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 20.0),
                  child: InkWell(
                    borderRadius: const BorderRadius.all(Radius.circular(10.0)),
                    onTap: () => _goToOrders(context),
                    child: Ink(
                      width: double.infinity,
                      height: 50,
                      decoration: const BoxDecoration(
                        borderRadius: BorderRadius.all(Radius.circular(10.0)),
                        color: Color(0xffF5F5F5),
                      ),
                      child: Center(
                          child: Text(
                        context.tr('orderOk.goToOrders'),
                        style: const TextStyle(fontSize: 17.0, color: Color(0xff8F959E), fontWeight: FontWeight.w500),
                      )),
                    ),
                  ),
                ),
                const Spacer(),
              ],
            ),
          ],
        )),
      ),
    );
  }
}
