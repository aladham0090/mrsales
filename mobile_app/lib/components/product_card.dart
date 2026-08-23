import 'package:flutter/material.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/api/product_api.dart';
import 'package:mr_sales/product_details.dart';
import 'colors.dart';

/// Products have no image field in the backend yet (Section 9's
/// PublicProductResponse is text/price only), so every card shows a neutral
/// placeholder tile instead of a real photo.
class ProductThumbnail extends StatelessWidget {
  const ProductThumbnail({super.key, required this.name});

  final String name;

  @override
  Widget build(BuildContext context) {
    return Container(
      decoration: BoxDecoration(
        color: ColorConstant.surface2,
        borderRadius: BorderRadius.circular(10.0),
      ),
      alignment: Alignment.center,
      child: Icon(
        Icons.shopping_bag_outlined,
        size: 32,
        color: ColorConstant.inkFaint,
      ),
    );
  }
}

class ProductCard extends StatelessWidget {
  const ProductCard({super.key, required this.product});

  final StoreProduct product;

  @override
  Widget build(BuildContext context) {
    return InkWell(
      borderRadius: const BorderRadius.all(Radius.circular(10.0)),
      onTap: () => Navigator.push(
        context,
        MaterialPageRoute(builder: (context) => ProductDetailsScreen(product: product)),
      ),
      child: Ink(
        height: 250,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: <Widget>[
            SizedBox(
              height: 150,
              width: double.infinity,
              child: ProductThumbnail(name: product.name),
            ),
            const SizedBox(height: 10.0),
            SizedBox(
              height: 90,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Flexible(
                    child: Text(
                      product.name,
                      style: context.bodyExtraSmallW500?.copyWith(overflow: TextOverflow.ellipsis),
                      maxLines: 3,
                    ),
                  ),
                  Text(product.formattedPrice),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
