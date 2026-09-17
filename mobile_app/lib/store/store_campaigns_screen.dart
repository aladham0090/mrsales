import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:fluttertoast/fluttertoast.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/api/api_exception.dart';
import 'package:mr_sales/api/business_report_api.dart';
import 'package:mr_sales/api/campaign_api.dart';
import 'package:mr_sales/api/store_product_api.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/components/custom_appbar.dart';
import 'package:mr_sales/l10n/app_strings.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/state/auth_state.dart';

/// Advertising campaigns. The store fills in a brief — which of its own
/// products to advertise, a daily budget, a target audience, how long to run,
/// and its social/messaging handles — and the campaign workflow turns that
/// brief into an AI-generated ad (headline, body, description, call to action,
/// targeting summary, hashtags) shown right back here.
///
/// `campaign:manage` (owner + manager) is required server-side; this screen is
/// only reachable from the store drawer for those roles and (once tiers land)
/// only on a paid subscription.
class StoreCampaignsScreen extends StatefulWidget {
  const StoreCampaignsScreen({super.key});

  @override
  State<StoreCampaignsScreen> createState() => _StoreCampaignsScreenState();
}

class _StoreCampaignsScreenState extends State<StoreCampaignsScreen> {
  CampaignApi? _api;
  StoreProductApi? _productApi;
  Future<List<Campaign>>? _future;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final client = context.read<AuthState>().client;
    _api ??= CampaignApi(client);
    _productApi ??= StoreProductApi(client);
    _future ??= _api!.list();
  }

  Future<void> _reload() {
    final future = _api!.list();
    setState(() => _future = future);
    return future;
  }

  Future<void> _openForm({Campaign? existing}) async {
    final saved = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (_) => _CampaignFormSheet(
        api: _api!,
        productApi: _productApi!,
        existing: existing,
      ),
    );
    if (saved == true) {
      Fluttertoast.showToast(
        msg: existing == null
            ? 'Campaign created and ad generated'
            : 'Campaign updated',
      );
      await _reload();
    }
  }

  Future<void> _openDetail(Campaign campaign) async {
    await Navigator.push(
      context,
      MaterialPageRoute(
        builder: (_) => _CampaignDetailScreen(api: _api!, campaignId: campaign.id),
      ),
    );
    // The detail screen can launch / end / cancel / regenerate a campaign, so
    // refresh the list unconditionally on return rather than threading a
    // result back through the shared CustomAppBar's plain back button.
    if (mounted) await _reload();
  }

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;
    final inkFaint =
        isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

    return Scaffold(
      appBar: CustomAppBar(title: context.tr('campaigns.title')),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: () => _openForm(),
        backgroundColor: ColorConstant.accent,
        icon: const Icon(Icons.auto_awesome, color: Colors.white, size: 18),
        label: Text(context.tr('campaigns.newCampaign'),
            style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w700)),
      ),
      body: RefreshIndicator(
        onRefresh: _reload,
        child: FutureBuilder<List<Campaign>>(
          future: _future,
          builder: (context, snapshot) {
            if (snapshot.connectionState == ConnectionState.waiting) {
              return const Center(child: CircularProgressIndicator());
            }
            if (snapshot.hasError) {
              return ListView(
                padding: const EdgeInsets.all(24),
                children: [
                  const SizedBox(height: 80),
                  Icon(Icons.error_outline, size: 40, color: inkFaint),
                  const SizedBox(height: 12),
                  Text(
                    _errorText(snapshot.error),
                    textAlign: TextAlign.center,
                    style: TextStyle(color: inkFaint),
                  ),
                ],
              );
            }
            final campaigns = snapshot.data ?? const [];
            if (campaigns.isEmpty) {
              return ListView(
                padding: const EdgeInsets.all(24),
                children: [
                  const SizedBox(height: 72),
                  Icon(Icons.campaign_outlined, size: 44, color: inkFaint),
                  const SizedBox(height: 14),
                  Text(context.tr('campaigns.none'),
                      textAlign: TextAlign.center,
                      style: TextStyle(
                          fontSize: 15,
                          fontWeight: FontWeight.w700,
                          color: ink)),
                  const SizedBox(height: 6),
                  Text(
                    'Create one and Mr.Sales writes the ad for you from the '
                    'products, budget and audience you choose.',
                    textAlign: TextAlign.center,
                    style: TextStyle(fontSize: 13, height: 1.5, color: inkFaint),
                  ),
                ],
              );
            }
            return ListView.separated(
              padding: const EdgeInsets.fromLTRB(16, 12, 16, 96),
              itemCount: campaigns.length,
              separatorBuilder: (_, __) => const SizedBox(height: 10),
              itemBuilder: (context, i) => _CampaignCard(
                campaign: campaigns[i],
                onTap: () => _openDetail(campaigns[i]),
              ),
            );
          },
        ),
      ),
    );
  }
}

String _errorText(Object? error) {
  if (error is ApiException) return error.message;
  if (error is ApiConnectionException) return error.message;
  return "Couldn't load campaigns.";
}

class _CampaignCard extends StatelessWidget {
  const _CampaignCard({required this.campaign, required this.onTap});

  final Campaign campaign;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final surface = isDark ? ColorConstant.bgDark2 : ColorConstant.surface;
    final line = isDark ? ColorConstant.bgDark2 : ColorConstant.line;
    final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;
    final inkFaint =
        isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

    return Material(
      color: surface,
      borderRadius: BorderRadius.circular(18),
      child: InkWell(
        borderRadius: BorderRadius.circular(18),
        onTap: onTap,
        child: Container(
          padding: const EdgeInsets.all(14),
          decoration: BoxDecoration(
            border: Border.all(color: line),
            borderRadius: BorderRadius.circular(18),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Expanded(
                    child: Text(campaign.name,
                        style: TextStyle(
                            fontSize: 14,
                            fontWeight: FontWeight.w700,
                            color: ink),
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis),
                  ),
                  _StatusBadge(status: campaign.status),
                ],
              ),
              const SizedBox(height: 6),
              Text(
                campaign.adCreative?.headline ?? 'Ad not generated yet',
                style: TextStyle(fontSize: 12.5, color: inkFaint),
                maxLines: 2,
                overflow: TextOverflow.ellipsis,
              ),
              const SizedBox(height: 8),
              Wrap(
                spacing: 6,
                runSpacing: 6,
                children: [
                  _Pill(label: campaign.formattedBudget, color: inkFaint),
                  _Pill(
                      label: '${campaign.durationDays} days', color: inkFaint),
                  _Pill(
                      label:
                          '${campaign.products.length} product${campaign.products.length == 1 ? '' : 's'}',
                      color: inkFaint),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _StatusBadge extends StatelessWidget {
  const _StatusBadge({required this.status});

  final String status;

  @override
  Widget build(BuildContext context) {
    final color = switch (status) {
      'RUNNING' => ColorConstant.good,
      'SCHEDULED' => ColorConstant.accent,
      'ENDED' => ColorConstant.inkFaint,
      'CANCELLED' => Colors.red.shade400,
      _ => ColorConstant.inkFaint,
    };
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.14),
        borderRadius: BorderRadius.circular(8),
      ),
      child: Text(
        status[0] + status.substring(1).toLowerCase(),
        style: TextStyle(
            fontSize: 10.5, fontWeight: FontWeight.w700, color: color),
      ),
    );
  }
}

class _Pill extends StatelessWidget {
  const _Pill({required this.label, required this.color});

  final String label;
  final Color color;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.10),
        borderRadius: BorderRadius.circular(7),
      ),
      child: Text(label,
          style: TextStyle(
              fontSize: 11, fontWeight: FontWeight.w600, color: color)),
    );
  }
}

// ---------------------------------------------------------------------------
// Detail screen: full generated ad + lifecycle controls.
// ---------------------------------------------------------------------------

class _CampaignDetailScreen extends StatefulWidget {
  const _CampaignDetailScreen({required this.api, required this.campaignId});

  final CampaignApi api;
  final String campaignId;

  @override
  State<_CampaignDetailScreen> createState() => _CampaignDetailScreenState();
}

class _CampaignDetailScreenState extends State<_CampaignDetailScreen> {
  late Future<Campaign> _future;
  bool _busy = false;

  late final BusinessReportApi _reportApi =
      BusinessReportApi(context.read<AuthState>().client);
  Future<CampaignPerformanceList>? _performanceFuture;

  @override
  void initState() {
    super.initState();
    _future = widget.api.get(widget.campaignId);
    _performanceFuture = _reportApi.campaignPerformance(widget.campaignId);
  }

  Future<void> _reloadPerformance() {
    final future = _reportApi.campaignPerformance(widget.campaignId);
    setState(() => _performanceFuture = future);
    return future;
  }

  Future<void> _addPerformanceEntry() async {
    final savedMsg = context.trOnce('bizReports.campaignPerformanceSaved');
    final saved = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (_) => _CampaignPerformanceFormSheet(
        api: _reportApi,
        campaignId: widget.campaignId,
      ),
    );
    if (saved == true) {
      Fluttertoast.showToast(msg: savedMsg);
      if (!mounted) return;
      await _reloadPerformance();
    }
  }

  Future<void> _run(Future<Campaign> Function() action, String okMsg) async {
    setState(() => _busy = true);
    try {
      final updated = await action();
      setState(() => _future = Future.value(updated));
      Fluttertoast.showToast(msg: okMsg);
    } on ApiException catch (e) {
      Fluttertoast.showToast(msg: e.message);
    } on ApiConnectionException catch (e) {
      Fluttertoast.showToast(msg: e.message);
    } catch (_) {
      Fluttertoast.showToast(msg: 'Something went wrong.');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;
    final inkFaint =
        isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

    return Scaffold(
        appBar: CustomAppBar(title: context.tr('campaigns.title')),
        body: FutureBuilder<Campaign>(
          future: _future,
          builder: (context, snapshot) {
            if (snapshot.connectionState == ConnectionState.waiting) {
              return const Center(child: CircularProgressIndicator());
            }
            if (snapshot.hasError || !snapshot.hasData) {
              return Center(child: Text(_errorText(snapshot.error)));
            }
            final c = snapshot.data!;
            final ad = c.adCreative;
            return ListView(
              padding: const EdgeInsets.fromLTRB(20, 16, 20, 32),
              children: [
                Row(
                  children: [
                    Expanded(
                      child: Text(c.name,
                          style: TextStyle(
                              fontSize: 18,
                              fontWeight: FontWeight.w800,
                              color: ink)),
                    ),
                    _StatusBadge(status: c.status),
                  ],
                ),
                const SizedBox(height: 4),
                Text(
                  '${c.formattedBudget}  ·  ${c.durationDays} days'
                  '${c.startsAt != null ? '  ·  starts ${_d(c.startsAt!)}' : ''}',
                  style: TextStyle(fontSize: 12.5, color: inkFaint),
                ),
                const SizedBox(height: 20),

                _SectionLabel('Generated ad', color: inkFaint),
                if (ad == null)
                  Text('No ad has been generated yet.',
                      style: TextStyle(color: inkFaint))
                else
                  _AdPreview(ad: ad, model: c.creativeModel),

                const SizedBox(height: 20),
                _SectionLabel('Advertised products', color: inkFaint),
                ...c.products.map((p) => Padding(
                      padding: const EdgeInsets.symmetric(vertical: 3),
                      child: Row(
                        children: [
                          Icon(Icons.inventory_2_outlined,
                              size: 15, color: inkFaint),
                          const SizedBox(width: 8),
                          Expanded(
                              child: Text(p.name,
                                  style: TextStyle(fontSize: 13, color: ink))),
                          Text('${p.price.toStringAsFixed(2)} ${p.currency}',
                              style:
                                  TextStyle(fontSize: 12.5, color: inkFaint)),
                        ],
                      ),
                    )),

                const SizedBox(height: 20),
                _SectionLabel('Channels', color: inkFaint),
                _channelRow('Facebook', c.facebookPage, inkFaint, ink),
                _channelRow('Instagram', c.instagramPage, inkFaint, ink),
                _channelRow('TikTok', c.tiktokPage, inkFaint, ink),
                _channelRow(
                    'WhatsApp', c.whatsappBusinessNumber, inkFaint, ink),
                _channelRow(
                    'Meta API key',
                    c.hasMetaKey ? 'On file' : null,
                    inkFaint,
                    ink),

                const SizedBox(height: 20),
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    _SectionLabel(context.tr('bizReports.tabPerformance'), color: inkFaint),
                    TextButton.icon(
                      onPressed: _addPerformanceEntry,
                      icon: const Icon(Icons.add, size: 16),
                      label: Text(context.tr('bizReports.logPerformance')),
                    ),
                  ],
                ),
                FutureBuilder<CampaignPerformanceList>(
                  future: _performanceFuture,
                  builder: (context, snap) {
                    if (snap.connectionState == ConnectionState.waiting) {
                      return const Padding(
                        padding: EdgeInsets.symmetric(vertical: 12),
                        child: Center(child: CircularProgressIndicator()),
                      );
                    }
                    if (!snap.hasData) {
                      return Text(context.tr('bizReports.noPerformanceYet'),
                          style: TextStyle(fontSize: 12.5, color: inkFaint));
                    }
                    final perf = snap.data!;
                    if (perf.entries.isEmpty) {
                      return Text(context.tr('bizReports.noPerformanceYet'),
                          style: TextStyle(fontSize: 12.5, color: inkFaint));
                    }
                    return Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Container(
                          padding: const EdgeInsets.all(12),
                          decoration: BoxDecoration(
                            border: Border.all(color: inkFaint.withValues(alpha: 0.3)),
                            borderRadius: BorderRadius.circular(12),
                          ),
                          child: Row(
                            mainAxisAlignment: MainAxisAlignment.spaceBetween,
                            children: [
                              Text(
                                '${context.tr('bizReports.totalSpent')}: '
                                '${perf.totalSpent.toStringAsFixed(2)} ${perf.currency}',
                                style: TextStyle(fontSize: 12, color: ink),
                              ),
                              Text(
                                perf.overallRoas != null
                                    ? 'ROAS ${perf.overallRoas!.toStringAsFixed(2)}x'
                                    : 'ROAS —',
                                style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: ColorConstant.accent),
                              ),
                            ],
                          ),
                        ),
                        const SizedBox(height: 6),
                        Text(context.tr('bizReports.manualEntryNote'),
                            style: TextStyle(fontSize: 10.5, color: inkFaint, fontStyle: FontStyle.italic)),
                      ],
                    );
                  },
                ),

                const SizedBox(height: 26),
                if (_busy)
                  const Center(child: CircularProgressIndicator())
                else
                  _actions(c),
              ],
            );
          },
        ),
    );
  }

  Widget _actions(Campaign c) {
    final buttons = <Widget>[];
    if (c.isEditable) {
      buttons.add(OutlinedButton.icon(
        onPressed: () => _run(
            () => widget.api.regenerate(c.id), 'Ad regenerated'),
        icon: const Icon(Icons.refresh, size: 16),
        label: const Text('Regenerate ad'),
      ));
    }
    switch (c.status) {
      case 'DRAFT':
      case 'SCHEDULED':
        buttons.add(FilledButton.icon(
          onPressed: () =>
              _run(() => widget.api.setStatus(c.id, 'RUNNING'), 'Campaign live'),
          icon: const Icon(Icons.play_arrow_rounded, size: 18),
          label: const Text('Launch now'),
        ));
        buttons.add(TextButton(
          onPressed: () => _run(
              () => widget.api.setStatus(c.id, 'CANCELLED'), 'Campaign cancelled'),
          child: const Text('Cancel campaign'),
        ));
      case 'RUNNING':
        buttons.add(FilledButton.icon(
          onPressed: () =>
              _run(() => widget.api.setStatus(c.id, 'ENDED'), 'Campaign ended'),
          icon: const Icon(Icons.stop_rounded, size: 18),
          label: const Text('End campaign'),
        ));
        buttons.add(TextButton(
          onPressed: () => _run(
              () => widget.api.setStatus(c.id, 'CANCELLED'), 'Campaign cancelled'),
          child: const Text('Cancel campaign'),
        ));
      default:
        buttons.add(Text(
          'This campaign is ${c.status.toLowerCase()} and can no longer change.',
          style: const TextStyle(fontSize: 12.5, color: ColorConstant.inkFaint),
        ));
    }
    return Wrap(spacing: 10, runSpacing: 10, children: buttons);
  }

  Widget _channelRow(String label, String? value, Color faint, Color ink) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 3),
      child: Row(
        children: [
          SizedBox(
              width: 110,
              child: Text(label,
                  style: TextStyle(fontSize: 12.5, color: faint))),
          Expanded(
            child: Text(
              value ?? '—',
              style: TextStyle(
                  fontSize: 13,
                  color: value == null ? faint : ink,
                  fontWeight: value == null ? FontWeight.w400 : FontWeight.w600),
            ),
          ),
        ],
      ),
    );
  }

  static String _d(DateTime dt) =>
      '${dt.year}-${dt.month.toString().padLeft(2, '0')}-${dt.day.toString().padLeft(2, '0')}';
}

class _AdPreview extends StatelessWidget {
  const _AdPreview({required this.ad, this.model});

  final AdCreative ad;
  final String? model;

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final surface = isDark ? ColorConstant.bgDark2 : ColorConstant.surface;
    final line = isDark ? ColorConstant.bgDark2 : ColorConstant.line;
    final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;
    final inkFaint =
        isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

    return Container(
      decoration: BoxDecoration(
        color: surface,
        border: Border.all(color: line),
        borderRadius: BorderRadius.circular(16),
      ),
      padding: const EdgeInsets.all(14),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(ad.headline,
              style: TextStyle(
                  fontSize: 15.5, fontWeight: FontWeight.w800, color: ink)),
          const SizedBox(height: 8),
          Text(ad.primaryText,
              style: TextStyle(fontSize: 13, height: 1.5, color: ink)),
          const SizedBox(height: 10),
          Text(ad.description,
              style: TextStyle(
                  fontSize: 12.5,
                  fontStyle: FontStyle.italic,
                  color: inkFaint)),
          const SizedBox(height: 12),
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 7),
            decoration: BoxDecoration(
              color: ColorConstant.accent,
              borderRadius: BorderRadius.circular(8),
            ),
            child: Text(ad.callToAction,
                style: const TextStyle(
                    fontSize: 12.5,
                    fontWeight: FontWeight.w700,
                    color: Colors.white)),
          ),
          if (ad.hashtags.isNotEmpty) ...[
            const SizedBox(height: 12),
            Wrap(
              spacing: 6,
              runSpacing: 6,
              children: ad.hashtags
                  .map((h) => Text('#$h',
                      style: TextStyle(
                          fontSize: 12,
                          fontWeight: FontWeight.w600,
                          color: ColorConstant.accent)))
                  .toList(),
            ),
          ],
          const SizedBox(height: 12),
          const Divider(height: 1),
          const SizedBox(height: 10),
          Text('Targeting', style: TextStyle(fontSize: 11, color: inkFaint)),
          const SizedBox(height: 3),
          Text(ad.targetingSummary,
              style: TextStyle(fontSize: 12.5, height: 1.4, color: ink)),
          if (model != null) ...[
            const SizedBox(height: 10),
            Text(
              model == 'template-fallback'
                  ? 'Generated from a template (AI was unavailable).'
                  : 'Generated by $model.',
              style: TextStyle(fontSize: 10.5, color: inkFaint),
            ),
          ],
        ],
      ),
    );
  }
}

class _SectionLabel extends StatelessWidget {
  const _SectionLabel(this.label, {required this.color});

  final String label;
  final Color color;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: Text(label.toUpperCase(),
          style: TextStyle(
              fontSize: 11,
              fontWeight: FontWeight.w700,
              letterSpacing: 0.6,
              color: color)),
    );
  }
}

// ---------------------------------------------------------------------------
// Create / edit sheet — the 9-field brief.
// ---------------------------------------------------------------------------

class _CampaignFormSheet extends StatefulWidget {
  const _CampaignFormSheet({
    required this.api,
    required this.productApi,
    this.existing,
  });

  final CampaignApi api;
  final StoreProductApi productApi;
  final Campaign? existing;

  @override
  State<_CampaignFormSheet> createState() => _CampaignFormSheetState();
}

class _CampaignFormSheetState extends State<_CampaignFormSheet> {
  final _formKey = GlobalKey<FormState>();
  final _nameCtrl = TextEditingController();
  final _budgetCtrl = TextEditingController();
  final _audienceCtrl = TextEditingController();
  final _durationCtrl = TextEditingController();
  final _metaKeyCtrl = TextEditingController();
  final _fbCtrl = TextEditingController();
  final _igCtrl = TextEditingController();
  final _ttCtrl = TextEditingController();
  final _waCtrl = TextEditingController();

  Future<List<StoreOwnedProduct>>? _productsFuture;
  final Set<String> _selectedProductIds = {};
  bool _submitting = false;

  bool get _isEditing => widget.existing != null;

  @override
  void initState() {
    super.initState();
    _productsFuture = widget.productApi.list(includeInactive: false);
    final e = widget.existing;
    if (e != null) {
      _nameCtrl.text = e.name;
      _budgetCtrl.text = e.dailyBudget.toStringAsFixed(2);
      _audienceCtrl.text = e.targetAudience;
      _durationCtrl.text = e.durationDays.toString();
      _fbCtrl.text = e.facebookPage ?? '';
      _igCtrl.text = e.instagramPage ?? '';
      _ttCtrl.text = e.tiktokPage ?? '';
      _waCtrl.text = e.whatsappBusinessNumber ?? '';
      _selectedProductIds.addAll(e.products.map((p) => p.productId));
    }
  }

  @override
  void dispose() {
    for (final c in [
      _nameCtrl,
      _budgetCtrl,
      _audienceCtrl,
      _durationCtrl,
      _metaKeyCtrl,
      _fbCtrl,
      _igCtrl,
      _ttCtrl,
      _waCtrl,
    ]) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _submit() async {
    if (!_formKey.currentState!.validate()) return;
    if (_selectedProductIds.isEmpty) {
      Fluttertoast.showToast(msg: 'Choose at least one product to advertise.');
      return;
    }
    setState(() => _submitting = true);
    final budget = double.parse(_budgetCtrl.text.trim());
    final duration = int.parse(_durationCtrl.text.trim());
    try {
      if (_isEditing) {
        await widget.api.update(
          widget.existing!.id,
          name: _nameCtrl.text.trim().isEmpty ? null : _nameCtrl.text.trim(),
          productIds: _selectedProductIds.toList(),
          dailyBudget: budget,
          targetAudience: _audienceCtrl.text.trim(),
          durationDays: duration,
          facebookPage: _fbCtrl.text.trim(),
          instagramPage: _igCtrl.text.trim(),
          tiktokPage: _ttCtrl.text.trim(),
          whatsappBusinessNumber: _waCtrl.text.trim(),
          metaApiKey: _metaKeyCtrl.text.trim().isEmpty
              ? null
              : _metaKeyCtrl.text.trim(),
        );
      } else {
        await widget.api.create(
          name: _nameCtrl.text.trim(),
          productIds: _selectedProductIds.toList(),
          dailyBudget: budget,
          targetAudience: _audienceCtrl.text.trim(),
          durationDays: duration,
          facebookPage: _fbCtrl.text.trim(),
          instagramPage: _igCtrl.text.trim(),
          tiktokPage: _ttCtrl.text.trim(),
          whatsappBusinessNumber: _waCtrl.text.trim(),
          metaApiKey: _metaKeyCtrl.text.trim(),
        );
      }
      if (!mounted) return;
      Navigator.pop(context, true);
    } on ApiException catch (e) {
      if (!mounted) return;
      Fluttertoast.showToast(msg: e.message);
    } on ApiConnectionException catch (e) {
      if (!mounted) return;
      Fluttertoast.showToast(msg: e.message);
    } catch (_) {
      if (!mounted) return;
      Fluttertoast.showToast(
        msg: _isEditing
            ? "Couldn't update the campaign."
            : "Couldn't create the campaign.",
      );
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final inkFaint =
        isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.of(context).viewInsets.bottom),
      child: Container(
        constraints: BoxConstraints(
            maxHeight: MediaQuery.of(context).size.height * 0.92),
        decoration: BoxDecoration(
          color: context.theme.scaffoldBackgroundColor,
          borderRadius: const BorderRadius.vertical(top: Radius.circular(24)),
        ),
        padding: const EdgeInsets.fromLTRB(20, 18, 20, 24),
        child: SingleChildScrollView(
          child: Form(
            key: _formKey,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(_isEditing ? 'Edit campaign' : 'New campaign',
                    style: context.headlineSmall),
                const SizedBox(height: 4),
                Text(
                  _isEditing
                      ? 'Editing the brief. Regenerate the ad afterwards to '
                          'match your changes.'
                      : 'Fill in the brief. Mr.Sales writes the ad from it.',
                  style: TextStyle(fontSize: 12.5, color: inkFaint),
                ),
                const SizedBox(height: 16),

                // 1 — products
                _FieldLabel('1. Which products to advertise?'),
                _ProductPicker(
                  future: _productsFuture!,
                  selected: _selectedProductIds,
                  onToggle: (id) => setState(() {
                    _selectedProductIds.contains(id)
                        ? _selectedProductIds.remove(id)
                        : _selectedProductIds.add(id);
                  }),
                ),
                const SizedBox(height: 14),

                // 2 — daily budget
                _FieldLabel('2. Daily budget'),
                TextFormField(
                  controller: _budgetCtrl,
                  keyboardType:
                      const TextInputType.numberWithOptions(decimal: true),
                  inputFormatters: [
                    FilteringTextInputFormatter.allow(RegExp(r'[0-9.]')),
                  ],
                  decoration: const InputDecoration(
                    hintText: '250',
                    suffixText: 'EGP / day',
                  ),
                  validator: (v) {
                    final d = double.tryParse((v ?? '').trim());
                    if (d == null || d <= 0) return 'Enter an amount above 0';
                    return null;
                  },
                ),
                const SizedBox(height: 14),

                // 3 — target audience (with placeholder)
                _FieldLabel('3. Target audience'),
                TextFormField(
                  controller: _audienceCtrl,
                  minLines: 2,
                  maxLines: 4,
                  decoration: const InputDecoration(
                    hintText: kTargetAudiencePlaceholder,
                  ),
                  validator: (v) => (v == null || v.trim().isEmpty)
                      ? 'Describe who the ad is for'
                      : null,
                ),
                const SizedBox(height: 14),

                // 4 — duration
                _FieldLabel('4. How many days should it run?'),
                TextFormField(
                  controller: _durationCtrl,
                  keyboardType: TextInputType.number,
                  inputFormatters: [
                    FilteringTextInputFormatter.digitsOnly,
                  ],
                  decoration: const InputDecoration(hintText: '7'),
                  validator: (v) {
                    final n = int.tryParse((v ?? '').trim());
                    if (n == null || n < 1) return 'Enter a number of days';
                    if (n > 3650) return 'That is too long';
                    return null;
                  },
                ),
                const SizedBox(height: 14),

                // 5 — Meta business API key
                _FieldLabel('5. Meta business API key'),
                TextFormField(
                  controller: _metaKeyCtrl,
                  obscureText: true,
                  decoration: InputDecoration(
                    hintText: _isEditing && widget.existing!.hasMetaKey
                        ? 'On file — leave blank to keep, or type a new one'
                        : 'Paste your Meta business API key (optional)',
                  ),
                ),
                const SizedBox(height: 14),

                // 6-9 — handles
                _FieldLabel('6. Facebook page name or URL'),
                TextFormField(
                  controller: _fbCtrl,
                  decoration: const InputDecoration(hintText: 'mystore  or  facebook.com/mystore'),
                ),
                const SizedBox(height: 12),
                _FieldLabel('7. Instagram page name or URL'),
                TextFormField(
                  controller: _igCtrl,
                  decoration: const InputDecoration(hintText: '@mystore'),
                ),
                const SizedBox(height: 12),
                _FieldLabel('8. TikTok page name or URL'),
                TextFormField(
                  controller: _ttCtrl,
                  decoration: const InputDecoration(hintText: '@mystore'),
                ),
                const SizedBox(height: 12),
                _FieldLabel('9. WhatsApp business number'),
                TextFormField(
                  controller: _waCtrl,
                  keyboardType: TextInputType.phone,
                  decoration: const InputDecoration(hintText: '01018606778'),
                ),
                const SizedBox(height: 12),
                _FieldLabel('Campaign name (optional)'),
                TextFormField(
                  controller: _nameCtrl,
                  decoration: const InputDecoration(
                      hintText: 'Auto-named from your products if left blank'),
                ),

                const SizedBox(height: 22),
                SizedBox(
                  width: double.infinity,
                  child: FilledButton(
                    onPressed: _submitting ? null : _submit,
                    style: FilledButton.styleFrom(
                      backgroundColor: ColorConstant.accent,
                      padding: const EdgeInsets.symmetric(vertical: 14),
                    ),
                    child: _submitting
                        ? const SizedBox(
                            height: 18,
                            width: 18,
                            child: CircularProgressIndicator(
                                strokeWidth: 2, color: Colors.white),
                          )
                        : Text(
                            _isEditing ? 'Save changes' : 'Create & generate ad',
                            style: const TextStyle(
                                fontWeight: FontWeight.w700,
                                color: Colors.white),
                          ),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _FieldLabel extends StatelessWidget {
  const _FieldLabel(this.text);

  final String text;

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;
    return Padding(
      padding: const EdgeInsets.only(bottom: 6),
      child: Text(text,
          style: TextStyle(
              fontSize: 12.5, fontWeight: FontWeight.w700, color: ink)),
    );
  }
}

class _ProductPicker extends StatelessWidget {
  const _ProductPicker({
    required this.future,
    required this.selected,
    required this.onToggle,
  });

  final Future<List<StoreOwnedProduct>> future;
  final Set<String> selected;
  final void Function(String id) onToggle;

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final line = isDark ? ColorConstant.bgDark2 : ColorConstant.line;
    final inkFaint =
        isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

    return Container(
      decoration: BoxDecoration(
        border: Border.all(color: line),
        borderRadius: BorderRadius.circular(12),
      ),
      constraints: const BoxConstraints(maxHeight: 180),
      child: FutureBuilder<List<StoreOwnedProduct>>(
        future: future,
        builder: (context, snapshot) {
          if (snapshot.connectionState == ConnectionState.waiting) {
            return const Padding(
              padding: EdgeInsets.all(20),
              child: Center(child: CircularProgressIndicator()),
            );
          }
          final products = snapshot.data ?? const [];
          if (products.isEmpty) {
            return Padding(
              padding: const EdgeInsets.all(16),
              child: Text(
                'You have no active products to advertise yet. Add products '
                'first.',
                style: TextStyle(fontSize: 12.5, color: inkFaint),
              ),
            );
          }
          return ListView(
            shrinkWrap: true,
            children: products.map((p) {
              final on = selected.contains(p.id);
              return CheckboxListTile(
                dense: true,
                value: on,
                onChanged: (_) => onToggle(p.id),
                controlAffinity: ListTileControlAffinity.leading,
                activeColor: ColorConstant.accent,
                title: Text(p.name, style: const TextStyle(fontSize: 13)),
                subtitle: Text(p.formattedPrice,
                    style: TextStyle(fontSize: 11.5, color: inkFaint)),
              );
            }).toList(),
          );
        },
      ),
    );
  }
}

// ---------------------------------------------------------------------------
// Manual campaign-performance entry (SQL reporting round item #12). No
// ad-platform integration exists to pull real spend/leads/conversions in
// automatically, so the owner logs what a campaign actually did after
// running it elsewhere (Facebook Ads Manager etc.) - ROAS is computed from
// whatever is entered here and always shown as a manually-reported figure.
// ---------------------------------------------------------------------------

class _CampaignPerformanceFormSheet extends StatefulWidget {
  const _CampaignPerformanceFormSheet({required this.api, required this.campaignId});

  final BusinessReportApi api;
  final String campaignId;

  @override
  State<_CampaignPerformanceFormSheet> createState() =>
      _CampaignPerformanceFormSheetState();
}

class _CampaignPerformanceFormSheetState
    extends State<_CampaignPerformanceFormSheet> {
  final _formKey = GlobalKey<FormState>();
  final _spentCtrl = TextEditingController();
  final _leadsCtrl = TextEditingController(text: '0');
  final _conversionsCtrl = TextEditingController(text: '0');
  final _revenueCtrl = TextEditingController(text: '0');
  DateTime _reportedOn = DateTime.now();
  bool _submitting = false;

  @override
  void dispose() {
    _spentCtrl.dispose();
    _leadsCtrl.dispose();
    _conversionsCtrl.dispose();
    _revenueCtrl.dispose();
    super.dispose();
  }

  Future<void> _pickDate() async {
    final picked = await showDatePicker(
      context: context,
      initialDate: _reportedOn,
      firstDate: DateTime(DateTime.now().year - 2),
      lastDate: DateTime.now(),
    );
    if (picked != null) setState(() => _reportedOn = picked);
  }

  Future<void> _submit() async {
    if (!_formKey.currentState!.validate()) return;
    setState(() => _submitting = true);
    try {
      await widget.api.recordCampaignPerformance(
        widget.campaignId,
        reportedOn: _reportedOn,
        amountSpent: double.parse(_spentCtrl.text.trim()),
        leads: int.tryParse(_leadsCtrl.text.trim()) ?? 0,
        conversions: int.tryParse(_conversionsCtrl.text.trim()) ?? 0,
        attributedRevenue: double.tryParse(_revenueCtrl.text.trim()) ?? 0,
      );
      if (!mounted) return;
      Navigator.pop(context, true);
    } on ApiException catch (e) {
      Fluttertoast.showToast(msg: e.message);
    } catch (_) {
      Fluttertoast.showToast(msg: context.trOnce('bizReports.campaignPerformanceSaveFailed'));
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final inkFaint = isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.of(context).viewInsets.bottom),
      child: Container(
        constraints: BoxConstraints(maxHeight: MediaQuery.of(context).size.height * 0.9),
        decoration: BoxDecoration(
          color: context.theme.scaffoldBackgroundColor,
          borderRadius: const BorderRadius.vertical(top: Radius.circular(24)),
        ),
        padding: const EdgeInsets.fromLTRB(20, 18, 20, 24),
        child: SingleChildScrollView(
          child: Form(
            key: _formKey,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(context.tr('bizReports.logPerformance'), style: context.headlineSmall),
                const SizedBox(height: 4),
                Text(context.tr('bizReports.manualEntryNote'),
                    style: TextStyle(fontSize: 12, color: inkFaint)),
                const SizedBox(height: 16),
                InkWell(
                  onTap: _pickDate,
                  child: InputDecorator(
                    decoration: InputDecoration(labelText: context.tr('bizReports.reportedOn')),
                    child: Text(
                        '${_reportedOn.year}-${_reportedOn.month.toString().padLeft(2, '0')}-${_reportedOn.day.toString().padLeft(2, '0')}'),
                  ),
                ),
                const SizedBox(height: 12),
                TextFormField(
                  controller: _spentCtrl,
                  keyboardType: const TextInputType.numberWithOptions(decimal: true),
                  inputFormatters: [FilteringTextInputFormatter.allow(RegExp(r'[0-9.]'))],
                  decoration: InputDecoration(labelText: context.tr('bizReports.amountSpent')),
                  validator: (v) {
                    final n = double.tryParse((v ?? '').trim());
                    if (n == null || n < 0) return context.trOnce('hr.invalidAmount');
                    return null;
                  },
                ),
                const SizedBox(height: 12),
                TextFormField(
                  controller: _leadsCtrl,
                  keyboardType: TextInputType.number,
                  inputFormatters: [FilteringTextInputFormatter.digitsOnly],
                  decoration: InputDecoration(labelText: context.tr('bizReports.leads')),
                ),
                const SizedBox(height: 12),
                TextFormField(
                  controller: _conversionsCtrl,
                  keyboardType: TextInputType.number,
                  inputFormatters: [FilteringTextInputFormatter.digitsOnly],
                  decoration: InputDecoration(labelText: context.tr('bizReports.conversions')),
                ),
                const SizedBox(height: 12),
                TextFormField(
                  controller: _revenueCtrl,
                  keyboardType: const TextInputType.numberWithOptions(decimal: true),
                  inputFormatters: [FilteringTextInputFormatter.allow(RegExp(r'[0-9.]'))],
                  decoration: InputDecoration(labelText: context.tr('bizReports.attributedRevenue')),
                ),
                const SizedBox(height: 16),
                SizedBox(
                  width: double.infinity,
                  child: FilledButton(
                    onPressed: _submitting ? null : _submit,
                    style: FilledButton.styleFrom(backgroundColor: ColorConstant.accent, padding: const EdgeInsets.symmetric(vertical: 14)),
                    child: _submitting
                        ? const SizedBox(height: 18, width: 18, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
                        : Text(context.tr('common.save'), style: const TextStyle(fontWeight: FontWeight.w700, color: Colors.white)),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
