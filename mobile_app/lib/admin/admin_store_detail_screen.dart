import 'package:flutter/material.dart';
import 'package:mr_sales/api/api_client.dart';

class AdminStoreDetailScreen extends StatefulWidget {
  const AdminStoreDetailScreen({super.key, required this.storeId, required this.client});

  final String storeId;
  final ApiClient client;

  @override
  State<AdminStoreDetailScreen> createState() => _AdminStoreDetailScreenState();
}

class _AdminStoreDetailScreenState extends State<AdminStoreDetailScreen> {
  late Future<Map<String, dynamic>> _future;

  @override
  void initState() {
    super.initState();
    _future = _load();
  }

  Future<Map<String, dynamic>> _load() async {
    final data = await widget.client.get('/admin/reports/stores/${widget.storeId}');
    return data as Map<String, dynamic>;
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Store detail')),
      body: FutureBuilder<Map<String, dynamic>>(
        future: _future,
        builder: (context, snapshot) {
          if (snapshot.connectionState != ConnectionState.done) {
            return const Center(child: CircularProgressIndicator());
          }
          if (snapshot.hasError) {
            return Center(child: Text('Failed to load: ${snapshot.error}'));
          }
          final s = snapshot.data!;
          final subs = (s['subscriptions'] as List).cast<Map<String, dynamic>>();
          return ListView(
            padding: const EdgeInsets.all(16),
            children: [
              Text(s['name'] as String,
                  style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w700)),
              const SizedBox(height: 4),
              Text('${s['owner_name']} · ${s['owner_email']}'),
              const SizedBox(height: 16),
              _row('Status', '${s['status']}${s['is_active'] == true ? '' : ' (inactive)'}'),
              _row('Business category', s['business_category'] as String? ?? '—'),
              _row('Store users', '${s['store_user_count']}'),
              _row('Orders (30d)', '${s['orders_30d']}'),
              _row('Revenue (30d)', '${s['revenue_30d']}'),
              _row('Created', s['created_at'] as String),
              const SizedBox(height: 20),
              const Text('Subscriptions',
                  style: TextStyle(fontSize: 16, fontWeight: FontWeight.w600)),
              const SizedBox(height: 8),
              if (subs.isEmpty) const Text('No subscription history.'),
              for (final sub in subs)
                ListTile(
                  contentPadding: EdgeInsets.zero,
                  title: Text(sub['plan_name'] as String),
                  subtitle: Text('${sub['store_count']} row(s)'),
                  trailing: Text('${sub['monthly_value']}'),
                ),
            ],
          );
        },
      ),
    );
  }

  Widget _row(String label, String value) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 4),
        child: Row(
          children: [
            SizedBox(
              width: 140,
              child: Text(label, style: const TextStyle(color: Colors.grey)),
            ),
            Expanded(child: Text(value)),
          ],
        ),
      );
}
