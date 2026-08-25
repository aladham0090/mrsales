import 'package:mr_sales/api/api_client.dart';

class Supplier {
  Supplier({
    required this.id,
    required this.storeId,
    required this.name,
    required this.contactPerson,
    required this.phone,
    required this.email,
    required this.address,
    required this.paymentTermsDays,
    required this.notes,
    required this.isActive,
  });

  factory Supplier.fromJson(Map<String, dynamic> json) => Supplier(
    id: json['id'] as String,
    storeId: json['store_id'] as String,
    name: json['name'] as String,
    contactPerson: json['contact_person'] as String?,
    phone: json['phone'] as String?,
    email: json['email'] as String?,
    address: json['address'] as String?,
    paymentTermsDays: json['payment_terms_days'] as int?,
    notes: json['notes'] as String?,
    isActive: json['is_active'] as bool,
  );

  final String id;
  final String storeId;
  final String name;
  final String? contactPerson;
  final String? phone;
  final String? email;
  final String? address;
  final int? paymentTermsDays;
  final String? notes;
  final bool isActive;

  /// "Net 30" in the owner's language; null when no terms are on file.
  String? get paymentTermsLabel =>
      paymentTermsDays == null ? null : 'Net $paymentTermsDays';
}

/// Wraps the store-side supplier endpoints (`app/api/v1/supplier_routes.py`).
/// Writes require `store:manage` (owner only) server-side; every call is
/// scoped to the authenticated store user's own store_id - no route here ever
/// takes a store id.
class SupplierApi {
  SupplierApi(this._client);

  final ApiClient _client;

  Future<List<Supplier>> list({
    int limit = 100,
    int offset = 0,
    bool includeInactive = true,
    String? search,
  }) async {
    final data = await _client.get(
      '/suppliers',
      query: {
        'limit': limit,
        'offset': offset,
        'include_inactive': includeInactive,
        if (search != null && search.isNotEmpty) 'search': search,
      },
    );
    final items = (data as Map<String, dynamic>)['items'] as List;
    return items
        .map((e) => Supplier.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  Future<Supplier> create({
    required String name,
    String? contactPerson,
    String? phone,
    String? email,
    String? address,
    int? paymentTermsDays,
    String? notes,
  }) async {
    final data = await _client.post(
      '/suppliers',
      body: {
        'name': name,
        if (contactPerson != null && contactPerson.isNotEmpty)
          'contact_person': contactPerson,
        if (phone != null && phone.isNotEmpty) 'phone': phone,
        if (email != null && email.isNotEmpty) 'email': email,
        if (address != null && address.isNotEmpty) 'address': address,
        if (paymentTermsDays != null) 'payment_terms_days': paymentTermsDays,
        if (notes != null && notes.isNotEmpty) 'notes': notes,
      },
    );
    return Supplier.fromJson(data as Map<String, dynamic>);
  }

  /// PATCH sends only the fields the caller names. Nullable text fields are
  /// sent as explicit `null` to clear them, which the backend's
  /// `SupplierUpdateRequest` accepts.
  Future<Supplier> update(
    String supplierId, {
    String? name,
    String? contactPerson,
    String? phone,
    String? email,
    String? address,
    int? paymentTermsDays,
    String? notes,
    bool? isActive,
  }) async {
    final data = await _client.patch(
      '/suppliers/$supplierId',
      body: {
        if (name != null) 'name': name,
        if (contactPerson != null) 'contact_person': contactPerson,
        if (phone != null) 'phone': phone,
        if (email != null) 'email': email,
        if (address != null) 'address': address,
        if (paymentTermsDays != null) 'payment_terms_days': paymentTermsDays,
        if (notes != null) 'notes': notes,
        if (isActive != null) 'is_active': isActive,
      },
    );
    return Supplier.fromJson(data as Map<String, dynamic>);
  }

  /// Soft delete. Suppliers are never hard-deleted because purchase orders
  /// point at them and that history has to keep resolving.
  Future<Supplier> deactivate(String supplierId) async {
    final data = await _client.post('/suppliers/$supplierId/deactivate');
    return Supplier.fromJson(data as Map<String, dynamic>);
  }
}
