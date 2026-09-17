import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/admin/admin_store_detail_screen.dart';
import 'package:mr_sales/api/admin_api.dart';
import 'package:mr_sales/state/auth_state.dart';

class AdminStoresScreen extends StatefulWidget {
  const AdminStoresScreen({super.key});

  @override
  State<AdminStoresScreen> createState() => _AdminStoresScreenState();
}

class _AdminStoresScreenState extends State<AdminStoresScreen> {
  late final AdminApi _api = AdminApi(context.read<AuthState>().client);
  final _searchCtrl = TextEditingController();
  late Future<AdminPagedStores> _future;

  @override
  void initState() {
    super.initState();
    _future = _api.stores();
  }

  void _search(String value) {
    setState(() => _future = _api.stores(search: value));
  }

  @override
  void dispose() {
    _searchCtrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.all(12),
          child: TextField(
            controller: _searchCtrl,
            decoration: const InputDecoration(
              prefixIcon: Icon(Icons.search),
              hintText: 'Search store, owner, or email',
              border: OutlineInputBorder(),
              isDense: true,
            ),
            onSubmitted: _search,
          ),
        ),
        Expanded(
          child: FutureBuilder<AdminPagedStores>(
            future: _future,
            builder: (context, snapshot) {
              if (snapshot.connectionState != ConnectionState.done) {
                return const Center(child: CircularProgressIndicator());
              }
              if (snapshot.hasError) {
                return Center(child: Text('Failed to load: ${snapshot.error}'));
              }
              final result = snapshot.data!;
              if (result.stores.isEmpty) {
                return const Center(child: Text('No stores found.'));
              }
              return ListView.separated(
                itemCount: result.stores.length + (result.truncated ? 1 : 0),
                separatorBuilder: (_, __) => const Divider(height: 1),
                itemBuilder: (context, index) {
                  if (index == result.stores.length) {
                    return Padding(
                      padding: const EdgeInsets.all(16),
                      child: Text(
                        'Showing ${result.stores.length} of ${result.total}. '
                        'Refine your search to see more.',
                        style: const TextStyle(color: Colors.grey),
                      ),
                    );
                  }
                  final s = result.stores[index];
                  return ListTile(
                    title: Text(s.name),
                    subtitle: Text('${s.ownerName} · ${s.planName ?? 'Free'} · '
                        '${s.orders30d} orders (30d)'),
                    trailing: Icon(
                      s.isActive ? Icons.check_circle_outline : Icons.block,
                      color: s.isActive ? Colors.green : Colors.red,
                    ),
                    onTap: () => Navigator.push(
                      context,
                      MaterialPageRoute(
                        builder: (context) => AdminStoreDetailScreen(
                          storeId: s.id,
                          client: context.read<AuthState>().client,
                        ),
                      ),
                    ),
                  );
                },
              );
            },
          ),
        ),
      ],
    );
  }
}
