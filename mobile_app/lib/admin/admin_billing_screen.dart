import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/api/admin_api.dart';
import 'package:mr_sales/components/labeled_bar_chart.dart';
import 'package:mr_sales/state/auth_state.dart';

class AdminBillingScreen extends StatefulWidget {
  const AdminBillingScreen({super.key});

  @override
  State<AdminBillingScreen> createState() => _AdminBillingScreenState();
}

class _AdminBillingScreenState extends State<AdminBillingScreen> {
  late final AdminApi _api = AdminApi(context.read<AuthState>().client);
  late Future<AdminBilling> _future;

  @override
  void initState() {
    super.initState();
    _future = _api.billing();
  }

  Future<void> _reload() async {
    setState(() => _future = _api.billing());
    await _future;
  }

  @override
  Widget build(BuildContext context) {
    return RefreshIndicator(
      onRefresh: _reload,
      child: FutureBuilder<AdminBilling>(
        future: _future,
        builder: (context, snapshot) {
          if (snapshot.connectionState != ConnectionState.done) {
            return const Center(child: CircularProgressIndicator());
          }
          if (snapshot.hasError) {
            return ListView(children: [
              const SizedBox(height: 80),
              Center(child: Text('Failed to load billing: ${snapshot.error}')),
            ]);
          }
          final b = snapshot.data!;
          return ListView(
            padding: const EdgeInsets.all(16),
            children: [
              const _Notice(
                text:
                    'This is a subscription-value rollup of currently active/'
                    'trialing rows, not a reconciled payment-gateway figure - '
                    'no payment integration exists yet.',
              ),
              const SizedBox(height: 16),
              GridView.count(
                crossAxisCount: 2,
                shrinkWrap: true,
                physics: const NeverScrollableScrollPhysics(),
                mainAxisSpacing: 10,
                crossAxisSpacing: 10,
                childAspectRatio: 1.6,
                children: [
                  _KpiCard(
                    label: 'Active subscription value',
                    value: b.activeSubscriptionValue.toStringAsFixed(0),
                  ),
                  _KpiCard(label: 'Paid stores', value: '${b.paidStoreCount}'),
                  _KpiCard(label: 'Free stores', value: '${b.freeStoreCount}'),
                  _KpiCard(
                    label: 'Expiring (7d)',
                    value: '${b.expiringWithin7Days}',
                  ),
                  _KpiCard(label: 'Past due', value: '${b.pastDueCount}'),
                  _KpiCard(
                    label: 'Cancelled (30d)',
                    value: '${b.cancelled30d}',
                  ),
                ],
              ),
              const SizedBox(height: 24),
              const Text(
                'Plan mix',
                style: TextStyle(fontSize: 16, fontWeight: FontWeight.w600),
              ),
              const SizedBox(height: 12),
              if (b.mix.isEmpty)
                const Text('No active subscriptions.')
              else
                LabeledBarChart(
                  values: b.mix.map((m) => m.storeCount.toDouble()).toList(),
                  labels: b.mix.map((m) => m.planName).toList(),
                ),
            ],
          );
        },
      ),
    );
  }
}

class _Notice extends StatelessWidget {
  const _Notice({required this.text});

  final String text;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: Colors.amber.withValues(alpha: 0.15),
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: Colors.amber),
      ),
      child: Text(text, style: const TextStyle(fontSize: 12)),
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
