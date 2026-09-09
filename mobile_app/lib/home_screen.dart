import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/api/product_api.dart';
import 'package:mr_sales/cart_screen.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/l10n/app_strings.dart';
import 'package:mr_sales/search_screen.dart';
import 'package:mr_sales/state/auth_state.dart';
import 'package:mr_sales/state/cart_state.dart';

import 'components/product_card.dart';

class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key});

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  ProductApi? _api;
  Future<List<StoreProduct>>? _future;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _api ??= ProductApi(context.read<AuthState>().client);
    _future ??= _api!.search();
  }

  Future<void> _reload() {
    final future = _api!.search();
    setState(() {
      _future = future;
    });
    return future;
  }

  @override
  Widget build(BuildContext context) {
    const inputBorder = OutlineInputBorder(
        borderRadius: BorderRadius.all(Radius.circular(10.0)),
        borderSide: BorderSide(width: 0, color: Colors.transparent));
    return Scaffold(
      appBar: const HomeAppBar(),
      body: SafeArea(
        child: RefreshIndicator(
          onRefresh: _reload,
          child: ListView(
            children: [
              Padding(
                padding: const EdgeInsets.symmetric(horizontal: 20.0, vertical: 20.0),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      context.tr('home.hello'),
                      style: context.headlineMedium,
                    ),
                    Text(
                      context.tr('home.welcome'),
                      style: context.bodyMedium?.copyWith(color: ColorConstant.manatee),
                    ),
                  ],
                ),
              ),
              Padding(
                padding: const EdgeInsets.symmetric(horizontal: 20.0),
                child: Row(
                  children: [
                    Expanded(
                      child: Hero(
                        tag: 'search',
                        child: Material(
                          color: Colors.transparent,
                          child: TextField(
                            onTap: () => Navigator.push(context,
                                MaterialPageRoute(builder: (context) => const SearchScreen(), fullscreenDialog: true)),
                            readOnly: true,
                            decoration: InputDecoration(
                                filled: true,
                                hintText: context.tr('home.searchShort'),
                                contentPadding: EdgeInsets.zero,
                                border: inputBorder,
                                enabledBorder: inputBorder,
                                focusedBorder: inputBorder,
                                hintStyle: TextStyle(color: ColorConstant.manatee),
                                fillColor: context.theme.cardColor,
                                prefixIcon: Icon(Icons.search, color: ColorConstant.manatee)),
                          ),
                        ),
                      ),
                    ),
                    const SizedBox(width: 10.0),
                    Hero(
                      tag: 'voice',
                      child: Material(
                        color: Colors.transparent,
                        child: InkWell(
                          borderRadius: const BorderRadius.all(Radius.circular(10.0)),
                          onTap: () {},
                          child: Ink(
                            width: 45,
                            height: 45,
                            decoration: BoxDecoration(
                                color: ColorConstant.primary, borderRadius: const BorderRadius.all(Radius.circular(10.0))),
                            child: const Icon(Icons.mic, color: Colors.white, size: 22),
                          ),
                        ),
                      ),
                    )
                  ],
                ),
              ),
              const SizedBox(height: 10.0),
              Headline(headline: context.tr('home.products'), onViewAllTap: () {}),
              FutureBuilder<List<StoreProduct>>(
                future: _future,
                builder: (context, snapshot) {
                  if (snapshot.connectionState == ConnectionState.waiting) {
                    return const Padding(
                      padding: EdgeInsets.symmetric(vertical: 60.0),
                      child: Center(child: CircularProgressIndicator()),
                    );
                  }
                  if (snapshot.hasError) {
                    return Padding(
                      padding: const EdgeInsets.symmetric(horizontal: 20.0, vertical: 40.0),
                      child: Column(
                        children: [
                          Text(
                            context.tr('home.loadFailed'),
                            style: context.bodyMedium,
                            textAlign: TextAlign.center,
                          ),
                          const SizedBox(height: 12.0),
                          OutlinedButton(
                              onPressed: _reload, child: Text(context.tr('common.retry'))),
                        ],
                      ),
                    );
                  }
                  final products = snapshot.data ?? const [];
                  if (products.isEmpty) {
                    return Padding(
                      padding: const EdgeInsets.symmetric(horizontal: 20.0, vertical: 40.0),
                      child: Text(
                        context.tr('home.noProducts'),
                        style: context.bodyMedium?.copyWith(color: ColorConstant.manatee),
                        textAlign: TextAlign.center,
                      ),
                    );
                  }
                  return GridView.builder(
                      shrinkWrap: true,
                      itemCount: products.length,
                      padding: const EdgeInsets.symmetric(horizontal: 20.0),
                      physics: const NeverScrollableScrollPhysics(),
                      gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
                        crossAxisCount: 3,
                        mainAxisExtent: 250,
                        crossAxisSpacing: 15.0,
                        mainAxisSpacing: 15.0,
                      ),
                      itemBuilder: (context, index) {
                        return ProductCard(product: products[index]);
                      });
                },
              ),
              const SizedBox(height: 20.0),
            ],
          ),
        ),
      ),
    );
  }
}

class Headline extends StatelessWidget {
  const Headline({super.key, required this.headline, this.onViewAllTap});
  final String headline;
  final void Function()? onViewAllTap;
  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 20.0),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Text(
            headline,
            style: context.bodyLargeW500,
          ),
        ],
      ),
    );
  }
}

class HomeAppBar extends StatelessWidget implements PreferredSizeWidget {
  const HomeAppBar({super.key});

  @override
  Widget build(BuildContext context) {
    return Material(
      color: Theme.of(context).scaffoldBackgroundColor,
      child: Container(
        alignment: Alignment.bottomLeft,
        child: Padding(
          padding: const EdgeInsets.fromLTRB(20, 0, 20, 5),
          child: Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              // Customer nav has no slide-bar drawer (store-only, see
              // StoreDashboard) - this spot just shows the brand wordmark.
              Container(
                height: 45,
                alignment: Alignment.centerLeft,
                child: Text(
                  'Mr.Sales',
                  style: TextStyle(
                    fontSize: 18,
                    fontWeight: FontWeight.w800,
                    letterSpacing: -0.5,
                    color: context.theme.brightness == Brightness.dark
                        ? Colors.white
                        : Colors.black,
                  ),
                ),
              ),
              Consumer<CartState>(
                builder: (context, cart, _) => InkWell(
                  borderRadius: const BorderRadius.all(Radius.circular(50)),
                  onTap: () {
                    Navigator.push(context, MaterialPageRoute(builder: (context) => const CartScreen()));
                  },
                  child: Ink(
                    width: 45,
                    height: 45,
                    decoration: ShapeDecoration(
                      color: context.theme.cardColor,
                      shape: const CircleBorder(),
                    ),
                    child: Stack(
                      alignment: Alignment.center,
                      children: [
                        const Icon(Icons.shopping_bag_outlined),
                        if (cart.itemCount > 0)
                          Positioned(
                            top: 8,
                            right: 8,
                            child: Container(
                              width: 16,
                              height: 16,
                              alignment: Alignment.center,
                              decoration: BoxDecoration(
                                color: ColorConstant.accent,
                                shape: BoxShape.circle,
                              ),
                              child: Text(
                                '${cart.itemCount}',
                                style: const TextStyle(fontSize: 9, color: Colors.white, fontWeight: FontWeight.w700),
                              ),
                            ),
                          ),
                      ],
                    ),
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  @override
  Size get preferredSize => const Size.fromHeight(kToolbarHeight);
}
