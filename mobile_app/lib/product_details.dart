import 'package:flutter/material.dart';
import 'package:fluttertoast/fluttertoast.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/api/product_api.dart';
import 'package:mr_sales/components/bottom_nav_button.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/l10n/app_strings.dart';
import 'package:mr_sales/state/cart_state.dart';
import 'package:mr_sales/theme.dart';

import 'cart_screen.dart';
import 'components/product_card.dart';

class ProductDetailsScreen extends StatefulWidget {
  const ProductDetailsScreen({super.key, required this.product});
  final StoreProduct product;

  @override
  State<ProductDetailsScreen> createState() => _ProductDetailsScreenState();
}

class _ProductDetailsScreenState extends State<ProductDetailsScreen> {
  int _quantity = 1;

  @override
  Widget build(BuildContext context) {
    final product = widget.product;
    final bottomPadding = context.bottomViewPadding == 0.0 ? 30.0 : context.bottomViewPadding;
    final total = product.price * _quantity;
    return Scaffold(
      bottomNavigationBar: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          const Divider(height: 0),
          Container(
            color: context.theme.scaffoldBackgroundColor,
            padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 10),
            child: Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Row(
                  children: [
                    _QuantityButton(
                      icon: Icons.remove,
                      onTap: () => setState(() => _quantity = _quantity > 1 ? _quantity - 1 : 1),
                    ),
                    Padding(
                      padding: const EdgeInsets.symmetric(horizontal: 14.0),
                      child: Text('$_quantity', style: context.bodyLargeW600),
                    ),
                    _QuantityButton(
                      icon: Icons.add,
                      onTap: () => setState(() => _quantity += 1),
                    ),
                  ],
                ),
                Column(
                  crossAxisAlignment: CrossAxisAlignment.end,
                  children: [
                    Text(context.tr('product.total'), style: context.bodyExtraSmall?.copyWith(color: ColorConstant.manatee)),
                    Text('${total.toStringAsFixed(2)} ${product.currency}', style: context.bodyLargeW600),
                  ],
                ),
              ],
            ),
          ),
          BottomNavButton(
            label: context.tr('product.addToCart'),
            onTap: () {
              context.read<CartState>().addProduct(product, quantity: _quantity);
              Fluttertoast.showToast(msg: context.trOnce('product.addedToCart'));
            },
          ),
        ],
      ),
      body: CustomScrollView(
        slivers: [
          SliverAppBar(
            leadingWidth: 0,
            leading: const SizedBox.shrink(),
            title: InkWell(
              borderRadius: BorderRadius.circular(56),
              radius: 56,
              onTap: () => Navigator.pop(context),
              child: Ink(
                width: 45,
                height: 45,
                decoration: ShapeDecoration(
                  color: AppTheme.lightTheme.cardColor,
                  shape: const CircleBorder(),
                ),
                child: const Icon(Icons.arrow_back_outlined),
              ),
            ),
            centerTitle: false,
            pinned: true,
            actions: [
              Padding(
                padding: const EdgeInsets.only(right: 20.0, left: 10.0),
                child: InkWell(
                  borderRadius: const BorderRadius.all(Radius.circular(50)),
                  onTap: () => Navigator.push(context, MaterialPageRoute(builder: (context) => const CartScreen())),
                  child: Ink(
                    width: 45,
                    height: 45,
                    decoration: ShapeDecoration(
                      color: AppTheme.lightTheme.cardColor,
                      shape: const CircleBorder(),
                    ),
                    child: const Icon(
                      Icons.shopping_bag_outlined,
                    ),
                  ),
                ),
              ),
            ],
            backgroundColor: const Color(0xffF2F2F2),
            surfaceTintColor: Colors.transparent,
            expandedHeight: 300,
            flexibleSpace: FlexibleSpaceBar(
              background: SafeArea(
                child: Padding(
                  padding: const EdgeInsets.all(40.0),
                  child: ProductThumbnail(name: product.name),
                ),
              ),
            ),
            systemOverlayStyle: context.theme.appBarTheme.systemOverlayStyle!.copyWith(
              statusBarIconBrightness: Brightness.dark,
              statusBarBrightness: Brightness.light,
            ),
          ),
          const SliverToBoxAdapter(child: SizedBox(height: 20)),
          SliverToBoxAdapter(
              child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 20.0),
            child: Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Flexible(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text('per ${product.unitQuantity.toStringAsFixed(product.unitQuantity % 1 == 0 ? 0 : 2)} ${product.unitName}', style: context.bodySmall),
                      const SizedBox(height: 5.0),
                      Text(
                        product.name,
                        style: context.headlineSmall,
                      ),
                    ],
                  ),
                ),
                Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(context.tr('product.price'), style: context.bodySmall),
                    const SizedBox(height: 5.0),
                    Text(
                      product.formattedPrice,
                      style: context.headlineSmall,
                    ),
                  ],
                ),
              ],
            ),
          )),
          const SliverToBoxAdapter(child: SizedBox(height: 20)),
          if (product.description != null && product.description!.isNotEmpty)
            SliverToBoxAdapter(
                child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 20.0),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(context.tr('product.description'), style: context.bodyLargeW600),
                  const SizedBox(height: 10.0),
                  Text(product.description!, style: context.bodyMedium?.copyWith(color: ColorConstant.manatee)),
                  const SizedBox(height: 20.0),
                ],
              ),
            )),
          SliverToBoxAdapter(child: SizedBox(height: bottomPadding)),
        ],
      ),
    );
  }
}

class _QuantityButton extends StatelessWidget {
  const _QuantityButton({required this.icon, required this.onTap});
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
          width: 32,
          height: 32,
          decoration: ShapeDecoration(
            color: context.theme.scaffoldBackgroundColor,
            shape: const CircleBorder(),
          ),
          child: Icon(icon, size: 16),
        ),
      ),
    );
  }
}
