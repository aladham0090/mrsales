import 'package:mr_sales/api/api_client.dart';

class StoreLocation {
  StoreLocation({
    required this.id,
    required this.storeId,
    required this.label,
    required this.address,
    required this.city,
    required this.country,
    required this.latitude,
    required this.longitude,
    required this.isActive,
  });

  factory StoreLocation.fromJson(Map<String, dynamic> json) => StoreLocation(
    id: json['id'] as String,
    storeId: json['store_id'] as String,
    label: json['label'] as String?,
    address: json['address'] as String,
    city: json['city'] as String?,
    country: json['country'] as String?,
    latitude: json['latitude'] == null ? null : double.parse(json['latitude'].toString()),
    longitude: json['longitude'] == null ? null : double.parse(json['longitude'].toString()),
    isActive: json['is_active'] as bool,
  );

  final String id;
  final String storeId;
  final String? label;
  final String address;
  final String? city;
  final String? country;
  final double? latitude;
  final double? longitude;
  final bool isActive;

  String get displayName => label?.isNotEmpty == true ? label! : address;
}

/// Wraps the store-side location endpoints (Section 11). Every call is
/// scoped to the authenticated store user's own store server-side.
class LocationApi {
  LocationApi(this._client);

  final ApiClient _client;

  Future<List<StoreLocation>> list({int limit = 50, int offset = 0}) async {
    final data = await _client.get(
      '/locations',
      query: {'limit': limit, 'offset': offset},
    );
    final items = (data as Map<String, dynamic>)['items'] as List;
    return items.map((e) => StoreLocation.fromJson(e as Map<String, dynamic>)).toList();
  }

  Future<StoreLocation> create({
    String? label,
    required String address,
    String? city,
    String? country,
    double? latitude,
    double? longitude,
  }) async {
    final data = await _client.post(
      '/locations',
      body: {
        if (label != null && label.isNotEmpty) 'label': label,
        'address': address,
        if (city != null && city.isNotEmpty) 'city': city,
        if (country != null && country.isNotEmpty) 'country': country,
        if (latitude != null) 'latitude': latitude,
        if (longitude != null) 'longitude': longitude,
      },
    );
    return StoreLocation.fromJson(data as Map<String, dynamic>);
  }

  Future<StoreLocation> update(
    String locationId, {
    String? label,
    String? address,
    String? city,
    String? country,
    bool? isActive,
  }) async {
    final data = await _client.patch(
      '/locations/$locationId',
      body: {
        if (label != null) 'label': label,
        if (address != null) 'address': address,
        if (city != null) 'city': city,
        if (country != null) 'country': country,
        if (isActive != null) 'is_active': isActive,
      },
    );
    return StoreLocation.fromJson(data as Map<String, dynamic>);
  }

  Future<StoreLocation> deactivate(String locationId) async {
    final data = await _client.post('/locations/$locationId/deactivate');
    return StoreLocation.fromJson(data as Map<String, dynamic>);
  }
}
