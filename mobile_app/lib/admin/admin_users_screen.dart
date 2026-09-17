import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/api/admin_api.dart';
import 'package:mr_sales/state/auth_state.dart';

class AdminUsersScreen extends StatefulWidget {
  const AdminUsersScreen({super.key});

  @override
  State<AdminUsersScreen> createState() => _AdminUsersScreenState();
}

class _AdminUsersScreenState extends State<AdminUsersScreen> {
  late final AdminApi _api = AdminApi(context.read<AuthState>().client);
  final _searchCtrl = TextEditingController();
  late Future<AdminPagedUsers> _future;

  @override
  void initState() {
    super.initState();
    _future = _api.users();
  }

  void _search(String value) {
    setState(() => _future = _api.users(search: value));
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
              hintText: 'Search by email',
              border: OutlineInputBorder(),
              isDense: true,
            ),
            onSubmitted: _search,
          ),
        ),
        Expanded(
          child: FutureBuilder<AdminPagedUsers>(
            future: _future,
            builder: (context, snapshot) {
              if (snapshot.connectionState != ConnectionState.done) {
                return const Center(child: CircularProgressIndicator());
              }
              if (snapshot.hasError) {
                return Center(child: Text('Failed to load: ${snapshot.error}'));
              }
              final result = snapshot.data!;
              if (result.users.isEmpty) {
                return const Center(child: Text('No users found.'));
              }
              return ListView.separated(
                itemCount: result.users.length + (result.truncated ? 1 : 0),
                separatorBuilder: (_, __) => const Divider(height: 1),
                itemBuilder: (context, index) {
                  if (index == result.users.length) {
                    return Padding(
                      padding: const EdgeInsets.all(16),
                      child: Text(
                        'Showing ${result.users.length} of ${result.total}. '
                        'Refine your search to see more.',
                        style: const TextStyle(color: Colors.grey),
                      ),
                    );
                  }
                  final u = result.users[index];
                  final subtitle = u.kind == 'store_user'
                      ? '${u.role ?? ''} at ${u.storeName ?? '—'}'
                      : 'Customer';
                  return ListTile(
                    title: Text(u.email),
                    subtitle: Text(subtitle),
                    trailing: Icon(
                      u.isActive ? Icons.check_circle_outline : Icons.block,
                      color: u.isActive ? Colors.green : Colors.red,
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
