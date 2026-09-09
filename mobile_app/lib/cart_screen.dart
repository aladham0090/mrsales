import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:fluttertoast/fluttertoast.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/api/api_exception.dart';
import 'package:mr_sales/api/order_api.dart';
import 'package:mr_sales/components/bottom_nav_button.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/components/custom_appbar.dart';
import 'package:mr_sales/components/product_card.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/l10n/app_strings.dart';
import 'package:mr_sales/order_confirmed_screen.dart';
import 'package:mr_sales/state/auth_state.dart';
import 'package:mr_sales/state/cart_state.dart';

class CartScreen extends StatefulWidget {
  const CartScreen({super.key});

  @override
  State<CartScreen> createState() => _CartScreenState();
}

class _CartScreenState extends State<CartScreen> {
  OrderApi? _api;
  bool _placing = false;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _api ??= OrderApi(context.read<AuthState>().client);
  }

  Future<void> _checkout(CartState cart) async {
    setState(() => _placing = true);
    try {
      final order = await cart.checkout(_api!);
      if (!mounted) return;
      Navigator.pushReplacement(
        context,
        MaterialPageRoute(builder: (_) => OrderConfirmedScreen(order: order)),
      );
    } on ApiException catch (e) {
      Fluttertoast.showToast(msg: e.message);
    } on ApiConnectionException catch (e) {
      Fluttertoast.showToast(msg: e.message);
    } finally {
      if (mounted) setState(() => _placing = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return AnnotatedRegion<SystemUiOverlayStyle>(
      value: context.theme.appBarTheme.systemOverlayStyle!,
      child: Consumer<CartState>(
        builder: (context, cart, _) {
          return Scaffold(
            appBar: CustomAppBar(title: context.tr('cart.title')),
            bottomNavigationBar: cart.isEmpty
                ? null
                : BottomNavButton(
                    label: _placing
                        ? context.tr('cart.placingOrder')
                        : context.tr('cart.checkout'),
                    onTap: _placing ? () {} : () => _checkout(cart),
                  ),
            body: cart.isEmpty
                ? Center(
                    child: Text(
                      context.tr('cart.empty'),
                      style: context.bodyMedium?.copyWith(color: ColorConstant.manatee),
                    ),
                  )
                : ListView(
                    padding: const EdgeInsets.symmetric(horizontal: 20.0, vertical: 25.0),
                    children: [
                      for (final line in cart.lines)
                        Padding(
                          padding: const EdgeInsets.only(bottom: 16.0),
                          child: Container(
                            padding: const EdgeInsets.all(10.0),
                            decoration: BoxDecoration(
                              color: context.theme.cardColor,
                              borderRadius: const BorderRadius.all(Radius.circular(10.0)),
                            ),
                            child: Row(
                              children: [
                                SizedBox(
                                  height: 80,
                                  width: 80,
                                  child: ProductThumbnail(name: line.product.name),
                                ),
                                const SizedBox(width: 10.0),
                                Expanded(
                                  child: Column(
                                    crossAxisAlignment: CrossAxisAlignment.start,
                                    mainAxisAlignment: MainAxisAlignment.spaceAround,
                                    children: [
                                      Text(
                                        line.product.name,
                                        style: context.bodySmallW500,
                                        maxLines: 2,
                                        overflow: TextOverflow.ellipsis,
                                      ),
                                      Text(
                                        '${line.product.formattedPrice} ${context.tr('cart.each')}',
                                        style: context.bodyExtraSmall?.copyWith(color: ColorConstant.manatee),
                                      ),
                                      Row(
                                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                        children: [
                                          Row(
                                            children: [
                                              _StepperButton(
                                                icon: Icons.remove,
                                                onTap: () => cart.setQuantity(
                                                    line.product.id, line.quantity - 1),
                                              ),
                                              const SizedBox(width: 12.0),
                                              Text('${line.quantity}'),
                                              const SizedBox(width: 12.0),
                                              _StepperButton(
                                                icon: Icons.add,
                                                onTap: () => cart.setQuantity(
                                                    line.product.id, line.quantity + 1),
                                              ),
                                            ],
                                          ),
                                          Text(
                                            '${line.lineTotal.toStringAsFixed(2)} ${line.product.currency}',
                                            style: context.bodyMediumW600,
                                          ),
                                        ],
                                      ),
                                    ],
                                  ),
                                ),
                              ],
                            ),
                          ),
                        ),
                      const SizedBox(height: 10.0),
                      Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(context.tr('cart.orderInfo'), style: context.bodyLargeW500),
                          const SizedBox(height: 15.0),
                          Row(
                            mainAxisAlignment: MainAxisAlignment.spaceBetween,
                            children: [
                              Text(context.tr('cart.subtotal'), style: context.bodyMedium?.copyWith(color: ColorConstant.manatee)),
                              Text(
                                '${cart.subtotal.toStringAsFixed(2)} ${cart.currency}',
                                style: context.bodyMediumW500,
                              ),
                            ],
                          ),
                          const SizedBox(height: 10.0),
                          Text(
                            context.tr('cart.deliveryNote'),
                            style: context.bodyExtraSmall?.copyWith(color: ColorConstant.manatee),
                          ),
                        ],
                      ),
                    ],
                  ),
          );
        },
      ),
    );
  }
}

class _StepperButton extends StatelessWidget {
  const _StepperButton({required this.icon, required this.onTap});
  final IconData icon;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Material(
      color: Colors.transparent,
      child: InkWell(
        borderRadius: const BorderRadius.all(Radius.circular(50)),
        onTap: onTap,
        child: Ink(
          width: 26,
          height: 26,
          decoration: ShapeDecoration(
            color: context.theme.scaffoldBackgroundColor,
            shape: const CircleBorder(),
          ),
          child: Icon(icon, size: 14),
        ),
      ),
    );
  }
}
