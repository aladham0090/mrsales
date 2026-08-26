import 'package:mr_sales/api/api_client.dart';

class CustomerProfile {
  CustomerProfile({
    required this.id,
    required this.firstName,
    required this.lastName,
    required this.phone,
    required this.email,
    required this.address,
    required this.isActive,
  });

  factory CustomerProfile.fromJson(Map<String, dynamic> json) => CustomerProfile(
    id: json['id'] as String,
    firstName: json['first_name'] as String,
    lastName: json['last_name'] as String?,
    phone: json['phone'] as String?,
    email: json['email'] as String?,
    address: json['address'] as String?,
    isActive: json['is_active'] as bool,
  );

  final String id;
  final String firstName;
  final String? lastName;
  final String? phone;
  final String? email;
  final String? address;
  final bool isActive;

  String get fullName => lastName == null || lastName!.isEmpty ? firstName : '$firstName $lastName';
}

/// Wraps the customer-side profile endpoints (Section 6). Every call is
/// scoped to the authenticated customer's own record server-side - no route
/// here ever takes a customer id.
class CustomerApi {
  CustomerApi(this._client);

  final ApiClient _client;

  Future<CustomerProfile> getOwn() async {
    final data = await _client.get('/customers/me');
    return CustomerProfile.fromJson(data as Map<String, dynamic>);
  }

  Future<CustomerProfile> update({
    String? firstName,
    String? lastName,
    String? phone,
    String? email,
    String? address,
  }) async {
    final data = await _client.patch(
      '/customers/me',
      body: {
        if (firstName != null) 'first_name': firstName,
        if (lastName != null) 'last_name': lastName,
        if (phone != null) 'phone': phone,
        if (email != null) 'email': email,
        if (address != null) 'address': address,
      },
    );
    return CustomerProfile.fromJson(data as Map<String, dynamic>);
  }
}
