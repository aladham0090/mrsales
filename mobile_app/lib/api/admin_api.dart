import 'package:mr_sales/api/api_client.dart';

num _num(dynamic v) => v == null ? 0 : num.parse(v.toString());

class AdminOverview {
  AdminOverview({
    required this.totalStores,
    required this.activeStores,
    required this.totalUsers,
    required this.totalCustomers,
    required this.totalStoreUsers,
    required this.orders30d,
    required this.revenue30d,
    required this.subscriptionMix,
  });

  factory AdminOverview.fromJson(Map<String, dynamic> json) => AdminOverview(
        totalStores: json['total_stores'] as int,
        activeStores: json['active_stores'] as int,
        totalUsers: json['total_users'] as int,
        totalCustomers: json['total_customers'] as int,
        totalStoreUsers: json['total_store_users'] as int,
        orders30d: json['orders_30d'] as int,
        revenue30d: _num(json['revenue_30d']),
        subscriptionMix: (json['subscription_mix'] as List)
            .map((e) => SubscriptionMixRow.fromJson(e as Map<String, dynamic>))
            .toList(),
      );

  final int totalStores;
  final int activeStores;
  final int totalUsers;
  final int totalCustomers;
  final int totalStoreUsers;
  final int orders30d;
  final num revenue30d;
  final List<SubscriptionMixRow> subscriptionMix;
}

class SubscriptionMixRow {
  SubscriptionMixRow({
    required this.planCode,
    required this.planName,
    required this.storeCount,
    required this.monthlyValue,
  });

  factory SubscriptionMixRow.fromJson(Map<String, dynamic> json) => SubscriptionMixRow(
        planCode: json['plan_code'] as String,
        planName: json['plan_name'] as String,
        storeCount: json['store_count'] as int,
        monthlyValue: _num(json['monthly_value']),
      );

  final String planCode;
  final String planName;
  final int storeCount;
  final num monthlyValue;
}

class AdminStoreRow {
  AdminStoreRow({
    required this.id,
    required this.name,
    required this.ownerName,
    required this.ownerEmail,
    required this.status,
    required this.isActive,
    required this.planName,
    required this.storeUserCount,
    required this.orders30d,
    required this.createdAt,
  });

  factory AdminStoreRow.fromJson(Map<String, dynamic> json) => AdminStoreRow(
        id: json['id'] as String,
        name: json['name'] as String,
        ownerName: json['owner_name'] as String,
        ownerEmail: json['owner_email'] as String,
        status: json['status'] as String,
        isActive: json['is_active'] as bool,
        planName: json['plan_name'] as String?,
        storeUserCount: json['store_user_count'] as int,
        orders30d: json['orders_30d'] as int,
        createdAt: DateTime.parse(json['created_at'] as String),
      );

  final String id;
  final String name;
  final String ownerName;
  final String ownerEmail;
  final String status;
  final bool isActive;
  final String? planName;
  final int storeUserCount;
  final int orders30d;
  final DateTime createdAt;
}

class AdminPagedStores {
  AdminPagedStores({
    required this.total,
    required this.limit,
    required this.offset,
    required this.truncated,
    required this.stores,
  });

  factory AdminPagedStores.fromJson(Map<String, dynamic> json) => AdminPagedStores(
        total: json['total'] as int,
        limit: json['limit'] as int,
        offset: json['offset'] as int,
        truncated: json['truncated'] as bool,
        stores: (json['stores'] as List)
            .map((e) => AdminStoreRow.fromJson(e as Map<String, dynamic>))
            .toList(),
      );

  final int total;
  final int limit;
  final int offset;
  final bool truncated;
  final List<AdminStoreRow> stores;
}

class AdminUserRow {
  AdminUserRow({
    required this.id,
    required this.email,
    required this.kind,
    required this.role,
    required this.storeName,
    required this.isActive,
    required this.createdAt,
    required this.lastLoginAt,
  });

  factory AdminUserRow.fromJson(Map<String, dynamic> json) => AdminUserRow(
        id: json['id'] as String,
        email: json['email'] as String,
        kind: json['kind'] as String,
        role: json['role'] as String?,
        storeName: json['store_name'] as String?,
        isActive: json['is_active'] as bool,
        createdAt: DateTime.parse(json['created_at'] as String),
        lastLoginAt: json['last_login_at'] == null
            ? null
            : DateTime.parse(json['last_login_at'] as String),
      );

  final String id;
  final String email;
  final String kind;
  final String? role;
  final String? storeName;
  final bool isActive;
  final DateTime createdAt;
  final DateTime? lastLoginAt;
}

class AdminPagedUsers {
  AdminPagedUsers({
    required this.total,
    required this.limit,
    required this.offset,
    required this.truncated,
    required this.users,
  });

  factory AdminPagedUsers.fromJson(Map<String, dynamic> json) => AdminPagedUsers(
        total: json['total'] as int,
        limit: json['limit'] as int,
        offset: json['offset'] as int,
        truncated: json['truncated'] as bool,
        users: (json['users'] as List)
            .map((e) => AdminUserRow.fromJson(e as Map<String, dynamic>))
            .toList(),
      );

  final int total;
  final int limit;
  final int offset;
  final bool truncated;
  final List<AdminUserRow> users;
}

class AdminBilling {
  AdminBilling({
    required this.activeSubscriptionValue,
    required this.paidStoreCount,
    required this.freeStoreCount,
    required this.expiringWithin7Days,
    required this.pastDueCount,
    required this.cancelled30d,
    required this.mix,
  });

  factory AdminBilling.fromJson(Map<String, dynamic> json) => AdminBilling(
        activeSubscriptionValue: _num(json['active_subscription_value']),
        paidStoreCount: json['paid_store_count'] as int,
        freeStoreCount: json['free_store_count'] as int,
        expiringWithin7Days: json['expiring_within_7_days'] as int,
        pastDueCount: json['past_due_count'] as int,
        cancelled30d: json['cancelled_30d'] as int,
        mix: (json['mix'] as List)
            .map((e) => SubscriptionMixRow.fromJson(e as Map<String, dynamic>))
            .toList(),
      );

  final num activeSubscriptionValue;
  final int paidStoreCount;
  final int freeStoreCount;
  final int expiringWithin7Days;
  final int pastDueCount;
  final int cancelled30d;
  final List<SubscriptionMixRow> mix;
}

class AdminAuditRow {
  AdminAuditRow({
    required this.id,
    required this.actorEmail,
    required this.storeName,
    required this.action,
    required this.entityType,
    required this.ipAddress,
    required this.createdAt,
  });

  factory AdminAuditRow.fromJson(Map<String, dynamic> json) => AdminAuditRow(
        id: json['id'] as String,
        actorEmail: json['actor_email'] as String?,
        storeName: json['store_name'] as String?,
        action: json['action'] as String,
        entityType: json['entity_type'] as String?,
        ipAddress: json['ip_address'] as String?,
        createdAt: DateTime.parse(json['created_at'] as String),
      );

  final String id;
  final String? actorEmail;
  final String? storeName;
  final String action;
  final String? entityType;
  final String? ipAddress;
  final DateTime createdAt;
}

class AdminPagedAudit {
  AdminPagedAudit({
    required this.total,
    required this.limit,
    required this.offset,
    required this.truncated,
    required this.entries,
  });

  factory AdminPagedAudit.fromJson(Map<String, dynamic> json) => AdminPagedAudit(
        total: json['total'] as int,
        limit: json['limit'] as int,
        offset: json['offset'] as int,
        truncated: json['truncated'] as bool,
        entries: (json['entries'] as List)
            .map((e) => AdminAuditRow.fromJson(e as Map<String, dynamic>))
            .toList(),
      );

  final int total;
  final int limit;
  final int offset;
  final bool truncated;
  final List<AdminAuditRow> entries;
}

/// Platform-wide admin reports (admin dashboard round). Every call here
/// assumes the caller already holds an admin-context token (see AuthState.
/// loginAdmin) - the backend rejects any other token type with 403.
class AdminApi {
  AdminApi(this._client);

  final ApiClient _client;

  Future<AdminOverview> overview() async {
    final data = await _client.get('/admin/reports/overview');
    return AdminOverview.fromJson(data as Map<String, dynamic>);
  }

  Future<AdminPagedStores> stores({
    String? search,
    int limit = 25,
    int offset = 0,
  }) async {
    final data = await _client.get('/admin/reports/stores', query: {
      if (search != null && search.isNotEmpty) 'search': search,
      'limit': limit,
      'offset': offset,
    });
    return AdminPagedStores.fromJson(data as Map<String, dynamic>);
  }

  Future<AdminPagedUsers> users({
    String? search,
    int limit = 25,
    int offset = 0,
  }) async {
    final data = await _client.get('/admin/reports/users', query: {
      if (search != null && search.isNotEmpty) 'search': search,
      'limit': limit,
      'offset': offset,
    });
    return AdminPagedUsers.fromJson(data as Map<String, dynamic>);
  }

  Future<AdminBilling> billing() async {
    final data = await _client.get('/admin/reports/billing');
    return AdminBilling.fromJson(data as Map<String, dynamic>);
  }

  Future<AdminPagedAudit> audit({
    String? actorEmail,
    String? action,
    int limit = 25,
    int offset = 0,
  }) async {
    final data = await _client.get('/admin/reports/audit', query: {
      if (actorEmail != null && actorEmail.isNotEmpty) 'actor_email': actorEmail,
      if (action != null && action.isNotEmpty) 'action': action,
      'limit': limit,
      'offset': offset,
    });
    return AdminPagedAudit.fromJson(data as Map<String, dynamic>);
  }
}
