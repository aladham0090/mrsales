import 'package:mr_sales/api/api_client.dart';
import 'package:mr_sales/api/api_exception.dart';
import 'package:mr_sales/api/purchase_order_api.dart' show ImportFailure;

class StoreOwnedProduct {
  StoreOwnedProduct({
    required this.id,
    required this.storeId,
    required this.categoryId,
    required this.name,
    required this.description,
    required this.sku,
    required this.price,
    required this.currency,
    required this.unitQuantity,
    required this.unitName,
    required this.isActive,
    required this.stockQuantity,
    required this.lowStockThreshold,
    required this.reorderPoint,
    required this.trackInventory,
  });

  factory StoreOwnedProduct.fromJson(Map<String, dynamic> json) => StoreOwnedProduct(
    id: json['id'] as String,
    storeId: json['store_id'] as String,
    categoryId: json['category_id'] as String?,
    name: json['name'] as String,
    description: json['description'] as String?,
    sku: json['sku'] as String?,
    price: double.parse(json['price'].toString()),
    currency: json['currency'] as String,
    unitQuantity: double.parse(json['unit_quantity'].toString()),
    unitName: json['unit_name'] as String,
    isActive: json['is_active'] as bool,
    stockQuantity: json['stock_quantity'] == null
        ? null
        : double.parse(json['stock_quantity'].toString()),
    lowStockThreshold: json['low_stock_threshold'] == null
        ? null
        : double.parse(json['low_stock_threshold'].toString()),
    reorderPoint: json['reorder_point'] == null
        ? null
        : double.parse(json['reorder_point'].toString()),
    trackInventory: json['track_inventory'] as bool? ?? true,
  );

  final String id;
  final String storeId;
  final String? categoryId;
  final String name;
  final String? description;
  final String? sku;
  final double price;
  final String currency;
  final double unitQuantity;
  final String unitName;
  final bool isActive;
  final double? stockQuantity;
  final double? lowStockThreshold;
  final double? reorderPoint;
  final bool trackInventory;

  String get formattedPrice => '${price.toStringAsFixed(2)} $currency';
}

class ProductImage {
  ProductImage({
    required this.id,
    required this.storageUrl,
    required this.sortOrder,
    required this.isPrimary,
  });

  factory ProductImage.fromJson(Map<String, dynamic> json) => ProductImage(
    id: json['id'] as String,
    storageUrl: json['storage_url'] as String,
    sortOrder: json['sort_order'] as int,
    isPrimary: json['is_primary'] as bool,
  );

  final String id;
  final String storageUrl;
  final int sortOrder;
  final bool isPrimary;
}

/// Wraps the store-side product CRUD endpoints (Section 9/10). Every call is
/// scoped to the authenticated store user's own store_id server-side - no
/// route here ever takes a store id.
class StoreProductApi {
  StoreProductApi(this._client);

  final ApiClient _client;

  /// Resolves a [ProductImage.storageUrl] (relative, e.g.
  /// `media/products/{store}/{product}/{file}`) into a fully-qualified URL
  /// the current build's configured API base can actually fetch, the same
  /// way every other relative resource in this app is resolved.
  Uri imageUrl(String storageUrl) => _client.buildUrl('/$storageUrl');

  Future<List<StoreOwnedProduct>> list({
    int limit = 50,
    int offset = 0,
    bool includeInactive = true,
    String? search,
    String? categoryId,
    bool uncategorised = false,
  }) async {
    final data = await _client.get(
      '/products',
      query: {
        'limit': limit,
        'offset': offset,
        'include_inactive': includeInactive,
        if (search != null && search.isNotEmpty) 'search': search,
        if (categoryId != null) 'category_id': categoryId,
        if (uncategorised) 'uncategorised': true,
      },
    );
    final items = (data as Map<String, dynamic>)['items'] as List;
    return items
        .map((e) => StoreOwnedProduct.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  Future<StoreOwnedProduct> create({
    required String name,
    String? description,
    String? sku,
    required double price,
    String currency = 'EGP',
    double unitQuantity = 1,
    String unitName = 'piece',
    String? categoryId,
    double? lowStockThreshold,
    double? reorderPoint,
    bool trackInventory = true,
  }) async {
    final data = await _client.post(
      '/products',
      body: {
        'name': name,
        if (description != null && description.isNotEmpty) 'description': description,
        if (sku != null && sku.isNotEmpty) 'sku': sku,
        'price': price,
        'currency': currency,
        'unit_quantity': unitQuantity,
        'unit_name': unitName,
        if (categoryId != null) 'category_id': categoryId,
        if (lowStockThreshold != null) 'low_stock_threshold': lowStockThreshold,
        if (reorderPoint != null) 'reorder_point': reorderPoint,
        'track_inventory': trackInventory,
      },
    );
    return StoreOwnedProduct.fromJson(data as Map<String, dynamic>);
  }

  /// `categoryId` semantics match the backend: omit to leave the category
  /// unchanged, pass a value to move the product, pass [clearCategory] to
  /// un-categorise it (sends an explicit null).
  Future<StoreOwnedProduct> update(
    String productId, {
    String? name,
    String? description,
    String? sku,
    double? price,
    bool? isActive,
    String? categoryId,
    bool clearCategory = false,
    double? lowStockThreshold,
    double? reorderPoint,
    bool? trackInventory,
  }) async {
    final data = await _client.patch(
      '/products/$productId',
      body: {
        if (name != null) 'name': name,
        if (description != null) 'description': description,
        if (sku != null) 'sku': sku,
        if (price != null) 'price': price,
        if (isActive != null) 'is_active': isActive,
        if (clearCategory) 'category_id': null
        else if (categoryId != null) 'category_id': categoryId,
        if (lowStockThreshold != null) 'low_stock_threshold': lowStockThreshold,
        if (reorderPoint != null) 'reorder_point': reorderPoint,
        if (trackInventory != null) 'track_inventory': trackInventory,
      },
    );
    return StoreOwnedProduct.fromJson(data as Map<String, dynamic>);
  }

  Future<void> delete(String productId) async {
    await _client.delete('/products/$productId');
  }

  /// Bulk-creates products from a .csv/.xlsx file. All-or-nothing: every row is
  /// validated before anything is saved, so a failure means nothing was
  /// imported. Throws [ImportFailure] carrying the backend's per-row
  /// complaints so the UI can list them by spreadsheet row number.
  ///
  /// Takes bytes rather than a path so the same code path works on web, where
  /// `dart:io File` does not exist.
  Future<List<StoreOwnedProduct>> importProducts({
    required String filename,
    required List<int> bytes,
  }) async {
    try {
      final data = await _client.postMultipart(
        '/products/import',
        field: 'file',
        filename: filename,
        bytes: bytes,
      );
      // The endpoint returns the created products; tolerate either a bare list
      // or a paged envelope so a later shape change doesn't crash the screen.
      final items = data is List
          ? data
          : ((data as Map<String, dynamic>)['items'] as List? ?? const []);
      return items
          .map((e) => StoreOwnedProduct.fromJson(e as Map<String, dynamic>))
          .toList();
    } on ApiException catch (e) {
      throw ImportFailure.fromApiException(e);
    }
  }

  Future<List<ProductImage>> listImages(String productId) async {
    final data = await _client.get('/products/$productId/images');
    return (data as List)
        .map((e) => ProductImage.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  /// Uploads a photo file (JPEG/PNG/WEBP) and attaches it to [productId] in
  /// one call. Takes bytes rather than a path so it works identically on web
  /// and native.
  Future<ProductImage> uploadImage(
    String productId, {
    required String filename,
    required List<int> bytes,
    bool isPrimary = false,
  }) async {
    final data = await _client.postMultipart(
      '/products/$productId/images/upload',
      field: 'file',
      filename: filename,
      bytes: bytes,
      fields: {'is_primary': isPrimary.toString()},
    );
    return ProductImage.fromJson(data as Map<String, dynamic>);
  }

  Future<void> deleteImage(String productId, String imageId) async {
    await _client.delete('/products/$productId/images/$imageId');
  }
}
