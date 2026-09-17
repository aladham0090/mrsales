import 'package:flutter/material.dart';
import 'package:mr_sales/api/admin_api.dart';
import 'package:mr_sales/components/labeled_bar_chart.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/state/auth_state.dart';

class AdminOverviewScreen extends StatefulWidget {
  const AdminOverviewScreen({super.key});

  @override
  State<AdminOverviewScreen> createState() => _AdminOverviewScreenState();
}

class _AdminOverviewScreenState extends State<AdminOverviewScreen> {
  late final AdminApi _api = AdminApi(context.read<AuthState>().client);
  late Future<AdminOverview> _future;

  @override
  void initState() {
    super.initState();
    _future = _api.overview();
  }

  Future<void> _reload() async {
    setState(() => _future = _api.overview());
    await _future;
  }

  @override
  Widget build(BuildContext context) {
    return RefreshIndicator(
      onRefresh: _reload,
      child: FutureBuilder<AdminOverview>(
        future: _future,
        builder: (context, snapshot) {
          if (snapshot.connectionState != ConnectionState.done) {
            return const Center(child: CircularProgressIndicator());
          }
          if (snapshot.hasError) {
            return ListView(children: [
              const SizedBox(height: 80),
              Center(child: Text('Failed to load overview: ${snapshot.error}')),
            ]);
          }
          final o = snapshot.data!;
          return ListView(
            padding: const EdgeInsets.all(16),
            children: [
              GridView.count(
                crossAxisCount: 2,
                shrinkWrap: true,
                physics: const NeverScrollableScrollPhysics(),
                mainAxisSpacing: 10,
                crossAxisSpacing: 10,
                childAspectRatio: 1.6,
                children: [
                  _KpiCard(label: 'Total stores', value: '${o.totalStores}'),
                  _KpiCard(label: 'Active stores', value: '${o.activeStores}'),
                  _KpiCard(label: 'Total users', value: '${o.totalUsers}'),
                  _KpiCard(
                    label: 'Customers / Store users',
                    value: '${o.totalCustomers} / ${o.totalStoreUsers}',
                  ),
                  _KpiCard(label: 'Orders (30d)', value: '${o.orders30d}'),
                  _KpiCard(
                    label: 'Revenue (30d)',
                    value: o.revenue30d.toStringAsFixed(0),
                  ),
                ],
              ),
              const SizedBox(height: 24),
              const Text(
                'Subscription mix',
                style: TextStyle(fontSize: 16, fontWeight: FontWeight.w600),
              ),
              const SizedBox(height: 12),
              if (o.subscriptionMix.isEmpty)
                const Text('No active subscriptions.')
              else
                LabeledBarChart(
                  values: o.subscriptionMix
                      .map((m) => m.storeCount.toDouble())
                      .toList(),
                  labels: o.subscriptionMix.map((m) => m.planName).toList(),
                ),
            ],
          );
        },
      ),
    );
  }
}

class _KpiCard extends StatelessWidget {
  const _KpiCard({required this.label, required this.value});

  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Text(label, style: const TextStyle(fontSize: 12, color: Colors.grey)),
            const SizedBox(height: 6),
            Text(
              value,
              style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w700),
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
            ),
          ],
        ),
      ),
    );
  }
}
