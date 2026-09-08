import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/api/api_exception.dart';
import 'package:mr_sales/api/order_dispatch_api.dart';
import 'package:mr_sales/components/custom_appbar.dart';
import 'package:mr_sales/l10n/app_strings.dart';
import 'package:mr_sales/state/auth_state.dart';

/// The store's delivery board. A delivery agent (or a manager) sees the
/// unclaimed queue and the deliveries they've claimed, and advances each one
/// picked up -> delivered. Backed by `app/api/v1/order_dispatch_routes.py`;
/// the server enforces `delivery_dispatch:handle`, so a plain cashier opening
/// this screen just gets an error rather than a board.
class StoreDeliveriesScreen extends StatefulWidget {
  const StoreDeliveriesScreen({super.key});

  @override
  State<StoreDeliveriesScreen> createState() => _StoreDeliveriesScreenState();
}

class _StoreDeliveriesScreenState extends State<StoreDeliveriesScreen> {
  late final OrderDispatchApi _api;
  Future<(List<DispatchWithOrder>, List<DispatchWithOrder>)>? _future;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    _api = OrderDispatchApi(context.read<AuthState>().client);
    _reload();
  }

  void _reload() {
    setState(() {
      _future = _load();
    });
  }

  Future<(List<DispatchWithOrder>, List<DispatchWithOrder>)> _load() async {
    final queue = await _api.queue();
    final mine = await _api.mine();
    return (queue, mine);
  }

  Future<void> _run(Future<void> Function() action) async {
    setState(() => _busy = true);
    try {
      await action();
      _reload();
    } on ApiException catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(e.message)));
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: CustomAppBar(title: context.tr('deliveries.title')),
      body: RefreshIndicator(
        onRefresh: () async => _reload(),
        child: FutureBuilder<(List<DispatchWithOrder>, List<DispatchWithOrder>)>(
          future: _future,
          builder: (context, snap) {
            if (snap.connectionState == ConnectionState.waiting) {
              return const Center(child: CircularProgressIndicator());
            }
            if (snap.hasError) {
              return ListView(
                children: [
                  const SizedBox(height: 80),
                  Center(
                    child: Text(
                      snap.error is ApiException
                          ? (snap.error as ApiException).message
                          : context.tr('deliveries.loadFailed'),
                    ),
                  ),
                ],
              );
            }
            final (queue, mine) = snap.data!;
            return ListView(
              padding: const EdgeInsets.all(12),
              children: [
                _Header('My deliveries (${mine.length})'),
                if (mine.isEmpty)
                  const _Empty('Nothing assigned to you yet.')
                else
                  ...mine.map(_mineCard),
                const SizedBox(height: 20),
                _Header('Unclaimed queue (${queue.length})'),
                if (queue.isEmpty)
                  _Empty(context.tr('deliveries.none'))
                else
                  ...queue
                      .where((d) => d.dispatch.isPending)
                      .map(_queueCard),
              ],
            );
          },
        ),
      ),
    );
  }

  Widget _queueCard(DispatchWithOrder d) {
    return Card(
      child: ListTile(
        title: Text(
          '${d.order.total.toStringAsFixed(2)} ${d.order.currency} '
          '· ${d.order.itemCount} item(s)',
        ),
        subtitle: Text(d.dispatch.shippingAddress ?? 'No address on file'),
        trailing: FilledButton(
          onPressed: _busy ? null : () => _run(() => _api.claim(d.dispatch.id)),
          child: const Text('Claim'),
        ),
      ),
    );
  }

  Widget _mineCard(DispatchWithOrder d) {
    final next = d.dispatch.isClaimed
        ? DispatchStatusValue.pickedUp
        : d.dispatch.isPickedUp
            ? DispatchStatusValue.delivered
            : null;
    final nextLabel = next == DispatchStatusValue.pickedUp
        ? 'Picked up'
        : next == DispatchStatusValue.delivered
            ? 'Delivered'
            : null;
    return Card(
      child: ListTile(
        title: Text(
          '${d.order.total.toStringAsFixed(2)} ${d.order.currency} '
          '· ${d.dispatch.status}',
        ),
        subtitle: Text(d.dispatch.shippingAddress ?? 'No address on file'),
        trailing: next == null
            ? const Icon(Icons.check_circle, color: Colors.green)
            : FilledButton(
                onPressed: _busy
                    ? null
                    : () => _run(() => _api.advance(d.dispatch.id, next)),
                child: Text(nextLabel!),
              ),
      ),
    );
  }
}

class _Header extends StatelessWidget {
  const _Header(this.text);
  final String text;
  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 8),
        child: Text(
          text,
          style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w700),
        ),
      );
}

class _Empty extends StatelessWidget {
  const _Empty(this.text);
  final String text;
  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 12),
        child: Text(text, style: const TextStyle(color: Colors.grey)),
      );
}
