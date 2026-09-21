import 'package:flutter/material.dart';
import 'package:mr_sales/api/order_api.dart';
import 'package:mr_sales/api/product_api.dart';

class CartLine {
  CartLine({required this.product, required this.quantity});

  final StoreProduct product;
  int quantity;

  double get lineTotal => product.price * quantity;
}

/// Client-side cart, following the same ChangeNotifier + Provider pattern as
/// AuthState/ThemeNotifier. An order is always scoped to one store
/// (OrderCreateRequest.store_id), so the cart only ever holds lines from a
/// single store at a time - adding a product from a different store replaces
/// the cart rather than mixing stores into one checkout.
class CartState extends ChangeNotifier {
  final Map<String, CartLine> _lines = {};
  String? _storeId;

  String? get storeId => _storeId;
  List<CartLine> get lines => List.unmodifiable(_lines.values);
  bool get isEmpty => _lines.isEmpty;
  int get itemCount => _lines.values.fold(0, (sum, l) => sum + l.quantity);
  double get subtotal => _lines.values.fold(0.0, (sum, l) => sum + l.lineTotal);
  String get currency =>
      _lines.isEmpty ? '' : _lines.values.first.product.currency;

  void addProduct(StoreProduct product, {int quantity = 1}) {
    if (_storeId != null && _storeId != product.storeId) {
      _lines.clear();
    }
    _storeId = product.storeId;
    final existing = _lines[product.id];
    if (existing != null) {
      existing.quantity += quantity;
    } else {
      _lines[product.id] = CartLine(product: product, quantity: quantity);
    }
    notifyListeners();
  }

  void setQuantity(String productId, int quantity) {
    if (quantity <= 0) {
      _lines.remove(productId);
    } else {
      _lines[productId]?.quantity = quantity;
    }
    if (_lines.isEmpty) _storeId = null;
    notifyListeners();
  }

  void removeProduct(String productId) => setQuantity(productId, 0);

  void clear() {
    _lines.clear();
    _storeId = null;
    notifyListeners();
  }

  /// Places the order for the current cart via [orderApi], then clears the
  /// cart on success. Throws [ApiException]/[ApiConnectionException] on
  /// failure, same as the rest of the api/ layer - the caller is expected to
  /// catch and surface those.
  Future<Order> checkout(
    OrderApi orderApi, {
    String? shippingAddress,
    bool deliveryRequested = false,
    String paymentMethod = PaymentMethod.cash,
  }) async {
    if (_lines.isEmpty || _storeId == null) {
      throw StateError('Cannot checkout an empty cart.');
    }
    final idempotencyKey =
        '${_storeId}_${DateTime.now().microsecondsSinceEpoch}';
    final order = await orderApi.create(
      storeId: _storeId!,
      items: [
        for (final line in _lines.values)
          (productId: line.product.id, quantity: line.quantity),
      ],
      idempotencyKey: idempotencyKey,
      deliveryRequested: deliveryRequested,
      shippingAddress: shippingAddress,
      paymentMethod: paymentMethod,
    );
    clear();
    return order;
  }
}
