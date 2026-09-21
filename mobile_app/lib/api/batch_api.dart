import 'package:mr_sales/api/api_client.dart';

class BatchRecipeLine {
  BatchRecipeLine({required this.itemId, required this.quantityRequired});

  factory BatchRecipeLine.fromJson(Map<String, dynamic> json) => BatchRecipeLine(
    itemId: json['item_id'] as String,
    quantityRequired: double.parse(json['quantity_required'].toString()),
  );

  final String itemId;
  final double quantityRequired;

  Map<String, dynamic> toJson() => {
    'item_id': itemId,
    'quantity_required': quantityRequired,
  };
}

/// One batch (recipe): a fixed list of item quantities that, when produced,
/// are consumed and credited onto `outputProductId`. Mirrors `BatchResponse`
/// in `app/schemas/batch.py`.
class StoreBatch {
  StoreBatch({
    required this.id,
    required this.name,
    required this.outputProductId,
    required this.outputQuantity,
    required this.isActive,
    required this.recipe,
  });

  factory StoreBatch.fromJson(Map<String, dynamic> json) => StoreBatch(
    id: json['id'] as String,
    name: json['name'] as String,
    outputProductId: json['output_product_id'] as String,
    outputQuantity: double.parse(json['output_quantity'].toString()),
    isActive: json['is_active'] as bool,
    recipe: (json['recipe'] as List)
        .map((e) => BatchRecipeLine.fromJson(e as Map<String, dynamic>))
        .toList(),
  );

  final String id;
  final String name;
  final String outputProductId;
  final double outputQuantity;
  final bool isActive;
  final List<BatchRecipeLine> recipe;
}

class BatchProductionResult {
  BatchProductionResult({required this.id, required this.outputQuantityProduced});

  factory BatchProductionResult.fromJson(Map<String, dynamic> json) =>
      BatchProductionResult(
        id: json['id'] as String,
        outputQuantityProduced:
            double.parse(json['output_quantity_produced'].toString()),
      );

  final String id;
  final double outputQuantityProduced;
}

/// Wraps the store-side batch CRUD + produce endpoints (Items/Batches/Combos
/// round). Every call is scoped to the authenticated store user's own
/// store_id server-side.
class BatchApi {
  BatchApi(this._client);

  final ApiClient _client;

  Future<List<StoreBatch>> list({
    int limit = 100,
    int offset = 0,
    bool includeInactive = true,
    String? search,
  }) async {
    final data = await _client.get(
      '/batches',
      query: {
        'limit': limit,
        'offset': offset,
        'include_inactive': includeInactive,
        if (search != null && search.isNotEmpty) 'search': search,
      },
    );
    final items = (data as Map<String, dynamic>)['items'] as List;
    return items.map((e) => StoreBatch.fromJson(e as Map<String, dynamic>)).toList();
  }

  Future<StoreBatch> create({
    required String name,
    required String outputProductId,
    required double outputQuantity,
    required List<BatchRecipeLine> recipe,
  }) async {
    final data = await _client.post(
      '/batches',
      body: {
        'name': name,
        'output_product_id': outputProductId,
        'output_quantity': outputQuantity,
        'recipe': recipe.map((line) => line.toJson()).toList(),
      },
    );
    return StoreBatch.fromJson(data as Map<String, dynamic>);
  }

  Future<StoreBatch> update(
    String batchId, {
    String? name,
    String? outputProductId,
    double? outputQuantity,
    bool? isActive,
    List<BatchRecipeLine>? recipe,
  }) async {
    final data = await _client.patch(
      '/batches/$batchId',
      body: {
        if (name != null) 'name': name,
        if (outputProductId != null) 'output_product_id': outputProductId,
        if (outputQuantity != null) 'output_quantity': outputQuantity,
        if (isActive != null) 'is_active': isActive,
        if (recipe != null) 'recipe': recipe.map((line) => line.toJson()).toList(),
      },
    );
    return StoreBatch.fromJson(data as Map<String, dynamic>);
  }

  Future<void> delete(String batchId) async {
    await _client.delete('/batches/$batchId');
  }

  Future<BatchProductionResult> produce(String batchId, {int runs = 1}) async {
    final data = await _client.post(
      '/batches/$batchId/produce',
      body: {'runs': runs},
    );
    return BatchProductionResult.fromJson(data as Map<String, dynamic>);
  }
}
