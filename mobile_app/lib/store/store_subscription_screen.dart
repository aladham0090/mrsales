import 'package:flutter/material.dart';
import 'package:fluttertoast/fluttertoast.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/api/api_exception.dart';
import 'package:mr_sales/api/subscription_api.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/components/custom_appbar.dart';
import 'package:mr_sales/l10n/app_strings.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/platform/open_url.dart';
import 'package:mr_sales/state/auth_state.dart';

/// Placeholder WhatsApp number for the Enterprise "Contact Sales" action.
/// Swap for the real Mr.Sales sales line once one exists.
const String _salesWhatsAppNumber = '10000000000';

String _formatDate(DateTime dt) =>
    '${dt.year}-${dt.month.toString().padLeft(2, '0')}-${dt.day.toString().padLeft(2, '0')}';

String _statusLabel(String status) => switch (status) {
  'ACTIVE' => 'Active',
  'TRIALING' => 'Trial',
  'PAST_DUE' => 'Past due',
  'CANCELLED' => 'Cancelled',
  'EXPIRED' => 'Expired',
  _ => status,
};

/// Store Subscription screen (Section 17): the caller's current plan (if
/// any), the plan catalogue to subscribe/upgrade from, and past subscription
/// history. Plan pricing always comes from the backend catalogue.
class StoreSubscriptionScreen extends StatefulWidget {
  const StoreSubscriptionScreen({super.key});

  @override
  State<StoreSubscriptionScreen> createState() => _StoreSubscriptionScreenState();
}

class _StoreSubscriptionScreenState extends State<StoreSubscriptionScreen> {
  SubscriptionApi? _api;
  Future<(StoreSubscription?, List<SubscriptionPlan>, List<StoreSubscription>)>? _future;
  bool _busy = false;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _api ??= SubscriptionApi(context.read<AuthState>().client);
    _future ??= _load();
  }

  Future<(StoreSubscription?, List<SubscriptionPlan>, List<StoreSubscription>)> _load() async {
    final current = await _api!.getCurrent();
    final plans = await _api!.listPlans();
    final history = await _api!.listHistory();
    return (current, plans, history);
  }

  Future<void> _reload() {
    final future = _load();
    setState(() {
      _future = future;
    });
    return future;
  }

  Future<void> _subscribe(SubscriptionPlan plan) async {
    setState(() => _busy = true);
    try {
      await _api!.subscribe(plan.code);
      Fluttertoast.showToast(msg: 'Subscribed to ${plan.name}');
      await _reload();
    } on ApiException catch (e) {
      Fluttertoast.showToast(msg: e.message);
    } catch (e) {
      Fluttertoast.showToast(msg: "Couldn't subscribe to that plan.");
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _cancel(StoreSubscription subscription) async {
    setState(() => _busy = true);
    try {
      await _api!.cancel(subscription.id);
      Fluttertoast.showToast(msg: 'Subscription cancelled');
      await _reload();
    } on ApiException catch (e) {
      Fluttertoast.showToast(msg: e.message);
    } catch (e) {
      Fluttertoast.showToast(msg: "Couldn't cancel the subscription.");
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  void _contactSales() {
    final uri = Uri.parse(
      'https://wa.me/$_salesWhatsAppNumber?text=${Uri.encodeComponent("Hi, I'd like to talk about the Enterprise plan for my store.")}',
    );
    openUrlInNewTab(uri);
  }

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final surface = isDark ? ColorConstant.bgDark2 : ColorConstant.surface;
    final line = isDark ? ColorConstant.bgDark2 : ColorConstant.line;
    final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;
    final inkFaint = isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

    return Scaffold(
      appBar: CustomAppBar(title: context.tr('subscription.title')),
      body: RefreshIndicator(
        onRefresh: _reload,
        child: FutureBuilder<(StoreSubscription?, List<SubscriptionPlan>, List<StoreSubscription>)>(
          future: _future,
          builder: (context, snapshot) {
            if (snapshot.connectionState == ConnectionState.waiting) {
              return const Center(child: CircularProgressIndicator());
            }
            if (snapshot.hasError) {
              return ListView(
                children: [
                  const SizedBox(height: 60),
                  Center(
                    child: Column(
                      children: [
                        Text(context.tr('subscription.loadFailed'), style: TextStyle(color: inkFaint)),
                        const SizedBox(height: 12),
                        OutlinedButton(onPressed: _reload, child: Text(context.tr('common.retry'))),
                      ],
                    ),
                  ),
                ],
              );
            }
            final (current, plans, history) = snapshot.data!;
            final subscribablePlans = [
              for (final plan in plans)
                if (!plan.isContactSales) plan,
            ];
            final contactSalesPlans = plans.where((p) => p.isContactSales);
            final enterprisePlan = contactSalesPlans.isEmpty ? null : contactSalesPlans.first;
            final pastHistory = [
              for (final s in history)
                if (current == null || s.id != current.id) s,
            ];

            return ListView(
              padding: const EdgeInsets.fromLTRB(20, 16, 20, 90),
              children: [
                Text('Current plan', style: TextStyle(fontSize: 13, fontWeight: FontWeight.w700, color: ink)),
                const SizedBox(height: 10),
                if (current == null)
                  _EmptyCurrentPlanCard(surface: surface, line: line, inkFaint: inkFaint)
                else
                  _CurrentPlanCard(
                    subscription: current,
                    surface: surface,
                    line: line,
                    ink: ink,
                    inkFaint: inkFaint,
                    busy: _busy,
                    onCancel: current.isLive ? () => _cancel(current) : null,
                  ),
                const SizedBox(height: 24),
                Text('Plans', style: TextStyle(fontSize: 13, fontWeight: FontWeight.w700, color: ink)),
                const SizedBox(height: 10),
                for (final plan in subscribablePlans)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 10),
                    child: _PlanCard(
                      plan: plan,
                      surface: surface,
                      line: line,
                      ink: ink,
                      inkFaint: inkFaint,
                      isCurrent: current?.planCode == plan.code && current!.isLive,
                      busy: _busy,
                      onSubscribe: () => _subscribe(plan),
                    ),
                  ),
                if (enterprisePlan != null)
                  _EnterpriseCard(
                    plan: enterprisePlan,
                    surface: surface,
                    line: line,
                    ink: ink,
                    inkFaint: inkFaint,
                    onContactSales: _contactSales,
                  ),
                if (pastHistory.isNotEmpty) ...[
                  const SizedBox(height: 24),
                  Text('History', style: TextStyle(fontSize: 13, fontWeight: FontWeight.w700, color: ink)),
                  const SizedBox(height: 10),
                  for (final s in pastHistory)
                    Padding(
                      padding: const EdgeInsets.only(bottom: 8),
                      child: _HistoryTile(subscription: s, surface: surface, line: line, ink: ink, inkFaint: inkFaint),
                    ),
                ],
              ],
            );
          },
        ),
      ),
    );
  }
}

class _EmptyCurrentPlanCard extends StatelessWidget {
  const _EmptyCurrentPlanCard({required this.surface, required this.line, required this.inkFaint});

  final Color surface;
  final Color line;
  final Color inkFaint;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: surface,
        border: Border.all(color: line),
        borderRadius: BorderRadius.circular(18),
      ),
      child: Text(
        'No active subscription. Choose a plan below to get started.',
        style: TextStyle(fontSize: 13, color: inkFaint),
      ),
    );
  }
}

class _CurrentPlanCard extends StatelessWidget {
  const _CurrentPlanCard({
    required this.subscription,
    required this.surface,
    required this.line,
    required this.ink,
    required this.inkFaint,
    required this.busy,
    required this.onCancel,
  });

  final StoreSubscription subscription;
  final Color surface;
  final Color line;
  final Color ink;
  final Color inkFaint;
  final bool busy;
  final VoidCallback? onCancel;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: surface,
        border: Border.all(color: ColorConstant.accent.withValues(alpha: 0.4), width: 1.5),
        borderRadius: BorderRadius.circular(18),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Text(subscription.planName,
                    style: TextStyle(fontSize: 16, fontWeight: FontWeight.w700, color: ink)),
              ),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                decoration: BoxDecoration(
                  color: ColorConstant.accentSoft,
                  borderRadius: BorderRadius.circular(20),
                ),
                child: Text(
                  _statusLabel(subscription.status),
                  style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.w700, color: ColorConstant.accent),
                ),
              ),
            ],
          ),
          const SizedBox(height: 6),
          Text(
            '${subscription.planPrice.toStringAsFixed(0)} ${subscription.planCurrency} / month',
            style: TextStyle(fontSize: 13, color: inkFaint),
          ),
          const SizedBox(height: 4),
          if (subscription.renewalAt != null)
            Text(
              'Renews ${_formatDate(subscription.renewalAt!)}',
              style: TextStyle(fontSize: 12, color: inkFaint),
            ),
          if (onCancel != null) ...[
            const SizedBox(height: 14),
            SizedBox(
              width: double.infinity,
              child: OutlinedButton(
                onPressed: busy ? null : onCancel,
                child: const Text('Cancel subscription'),
              ),
            ),
          ],
        ],
      ),
    );
  }
}

class _PlanCard extends StatelessWidget {
  const _PlanCard({
    required this.plan,
    required this.surface,
    required this.line,
    required this.ink,
    required this.inkFaint,
    required this.isCurrent,
    required this.busy,
    required this.onSubscribe,
  });

  final SubscriptionPlan plan;
  final Color surface;
  final Color line;
  final Color ink;
  final Color inkFaint;
  final bool isCurrent;
  final bool busy;
  final VoidCallback onSubscribe;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: surface,
        border: Border.all(color: line),
        borderRadius: BorderRadius.circular(18),
      ),
      child: Row(
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(plan.name, style: TextStyle(fontSize: 14.5, fontWeight: FontWeight.w700, color: ink)),
                const SizedBox(height: 2),
                Text(
                  '${plan.price.toStringAsFixed(0)} ${plan.currency} / month',
                  style: TextStyle(fontSize: 12.5, color: inkFaint),
                ),
                if (plan.description != null && plan.description!.isNotEmpty) ...[
                  const SizedBox(height: 4),
                  Text(plan.description!, style: TextStyle(fontSize: 12, color: inkFaint)),
                ],
              ],
            ),
          ),
          const SizedBox(width: 12),
          if (isCurrent)
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
              decoration: BoxDecoration(color: ColorConstant.accentSoft, borderRadius: BorderRadius.circular(20)),
              child: const Text('Current', style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: ColorConstant.accent)),
            )
          else
            FilledButton(
              onPressed: busy ? null : onSubscribe,
              child: const Text('Subscribe'),
            ),
        ],
      ),
    );
  }
}

class _EnterpriseCard extends StatelessWidget {
  const _EnterpriseCard({
    required this.plan,
    required this.surface,
    required this.line,
    required this.ink,
    required this.inkFaint,
    required this.onContactSales,
  });

  final SubscriptionPlan plan;
  final Color surface;
  final Color line;
  final Color ink;
  final Color inkFaint;
  final VoidCallback onContactSales;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: surface,
        border: Border.all(color: line),
        borderRadius: BorderRadius.circular(18),
      ),
      child: Row(
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(plan.name, style: TextStyle(fontSize: 14.5, fontWeight: FontWeight.w700, color: ink)),
                const SizedBox(height: 2),
                Text(
                  plan.description ?? 'Contact sales for pricing.',
                  style: TextStyle(fontSize: 12.5, color: inkFaint),
                ),
              ],
            ),
          ),
          const SizedBox(width: 12),
          OutlinedButton.icon(
            onPressed: onContactSales,
            icon: const Icon(Icons.chat_outlined, size: 16),
            label: const Text('Contact Sales'),
          ),
        ],
      ),
    );
  }
}

class _HistoryTile extends StatelessWidget {
  const _HistoryTile({
    required this.subscription,
    required this.surface,
    required this.line,
    required this.ink,
    required this.inkFaint,
  });

  final StoreSubscription subscription;
  final Color surface;
  final Color line;
  final Color ink;
  final Color inkFaint;

  @override
  Widget build(BuildContext context) {
    final range = subscription.endAt == null
        ? 'Since ${_formatDate(subscription.startAt)}'
        : '${_formatDate(subscription.startAt)} - ${_formatDate(subscription.endAt!)}';
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: surface,
        border: Border.all(color: line),
        borderRadius: BorderRadius.circular(16),
      ),
      child: Row(
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(subscription.planName, style: TextStyle(fontSize: 13, fontWeight: FontWeight.w700, color: ink)),
                const SizedBox(height: 1),
                Text(range, style: TextStyle(fontSize: 11.5, color: inkFaint)),
              ],
            ),
          ),
          Text(_statusLabel(subscription.status), style: TextStyle(fontSize: 12, color: inkFaint)),
        ],
      ),
    );
  }
}
