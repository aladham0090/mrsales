import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/api/admin_api.dart';
import 'package:mr_sales/state/auth_state.dart';

class AdminAuditScreen extends StatefulWidget {
  const AdminAuditScreen({super.key});

  @override
  State<AdminAuditScreen> createState() => _AdminAuditScreenState();
}

class _AdminAuditScreenState extends State<AdminAuditScreen> {
  late final AdminApi _api = AdminApi(context.read<AuthState>().client);
  late Future<AdminPagedAudit> _future;

  @override
  void initState() {
    super.initState();
    _future = _api.audit();
  }

  Future<void> _reload() async {
    setState(() => _future = _api.audit());
    await _future;
  }

  @override
  Widget build(BuildContext context) {
    return RefreshIndicator(
      onRefresh: _reload,
      child: FutureBuilder<AdminPagedAudit>(
        future: _future,
        builder: (context, snapshot) {
          if (snapshot.connectionState != ConnectionState.done) {
            return const Center(child: CircularProgressIndicator());
          }
          if (snapshot.hasError) {
            return ListView(children: [
              const SizedBox(height: 80),
              Center(child: Text('Failed to load audit log: ${snapshot.error}')),
            ]);
          }
          final result = snapshot.data!;
          if (result.entries.isEmpty) {
            return ListView(children: const [
              SizedBox(height: 80),
              Center(child: Text('No audit entries yet.')),
            ]);
          }
          return ListView.separated(
            itemCount: result.entries.length + (result.truncated ? 1 : 0),
            separatorBuilder: (_, __) => const Divider(height: 1),
            itemBuilder: (context, index) {
              if (index == result.entries.length) {
                return Padding(
                  padding: const EdgeInsets.all(16),
                  child: Text(
                    'Showing ${result.entries.length} of ${result.total}.',
                    style: const TextStyle(color: Colors.grey),
                  ),
                );
              }
              final e = result.entries[index];
              return ListTile(
                title: Text(e.action),
                subtitle: Text(
                  [
                    if (e.actorEmail != null) e.actorEmail!,
                    if (e.storeName != null) e.storeName!,
                    if (e.ipAddress != null) e.ipAddress!,
                  ].join(' · '),
                ),
                trailing: Text(
                  '${e.createdAt.toLocal()}'.substring(0, 16),
                  style: const TextStyle(fontSize: 11, color: Colors.grey),
                ),
              );
            },
          );
        },
      ),
    );
  }
}
