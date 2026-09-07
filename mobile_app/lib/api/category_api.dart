import 'package:mr_sales/api/api_client.dart';

/// One product category owned by the caller's store. Mirrors
/// `CategoryResponse` in `app/schemas/category.py`.
class Category {
  Category({
    required this.id,
    required this.name,
    required this.sortOrder,
    required this.isActive,
  });

  factory Category.fromJson(Map<String, dynamic> json) => Category(
        id: json['id'] as String,
        name: json['name'] as String,
        sortOrder: json['sort_order'] as int? ?? 0,
        isActive: json['is_active'] as bool? ?? true,
      );

  final String id;
  final String name;
  final int sortOrder;
  final bool isActive;
}

/// Wraps the store-side category CRUD endpoints (V1.0.0.7). Every call is
/// scoped to the authenticated store user's own store_id server-side - no
/// route here ever takes a store id.
class CategoryApi {
  CategoryApi(this._client);

  final ApiClient _client;

  Future<List<Category>> list({
    int limit = 200,
    int offset = 0,
    bool includeInactive = true,
    String? search,
  }) async {
    final data = await _client.get(
      '/categories',
      query: {
        'limit': limit,
        'offset': offset,
        'include_inactive': includeInactive,
        if (search != null && search.isNotEmpty) 'search': search,
      },
    );
    final items = (data as Map<String, dynamic>)['items'] as List;
    return items
        .map((e) => Category.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  Future<Category> create({required String name, int sortOrder = 0}) async {
    final data = await _client.post(
      '/categories',
      body: {'name': name, 'sort_order': sortOrder},
    );
    return Category.fromJson(data as Map<String, dynamic>);
  }

  Future<Category> update(
    String categoryId, {
    String? name,
    int? sortOrder,
    bool? isActive,
  }) async {
    final data = await _client.patch(
      '/categories/$categoryId',
      body: {
        if (name != null) 'name': name,
        if (sortOrder != null) 'sort_order': sortOrder,
        if (isActive != null) 'is_active': isActive,
      },
    );
    return Category.fromJson(data as Map<String, dynamic>);
  }

  /// Soft-delete. Products filed under this category keep existing; their
  /// category link is cleared server-side.
  Future<void> delete(String categoryId) async {
    await _client.delete('/categories/$categoryId');
  }
}
