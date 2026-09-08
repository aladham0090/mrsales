import 'package:flutter/material.dart';
import 'package:fluttertoast/fluttertoast.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/api/location_api.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/components/custom_appbar.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/l10n/app_strings.dart';
import 'package:mr_sales/state/auth_state.dart';

/// Store Locations screen (Section 11): the caller's own pickup/delivery
/// locations, including inactive ones so the owner can reactivate them.
class StoreLocationsScreen extends StatefulWidget {
  const StoreLocationsScreen({super.key});

  @override
  State<StoreLocationsScreen> createState() => _StoreLocationsScreenState();
}

class _StoreLocationsScreenState extends State<StoreLocationsScreen> {
  LocationApi? _api;
  Future<List<StoreLocation>>? _future;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _api ??= LocationApi(context.read<AuthState>().client);
    _future ??= _api!.list();
  }

  Future<void> _reload() {
    final future = _api!.list();
    setState(() {
      _future = future;
    });
    return future;
  }

  Future<void> _openCreateSheet() async {
    final createdMsg = context.trOnce('locations.created');
    final created = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (_) => _LocationFormSheet(api: _api!),
    );
    if (created == true) {
      Fluttertoast.showToast(msg: createdMsg);
      await _reload();
    }
  }

  Future<void> _toggleActive(StoreLocation location) async {
    try {
      if (location.isActive) {
        await _api!.deactivate(location.id);
      } else {
        await _api!.update(location.id, isActive: true);
      }
      await _reload();
    } catch (e) {
      Fluttertoast.showToast(msg: "Couldn't update the location.");
    }
  }

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final surface = isDark ? ColorConstant.bgDark2 : ColorConstant.surface;
    final line = isDark ? ColorConstant.bgDark2 : ColorConstant.line;
    final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;
    final inkFaint = isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

    return Scaffold(
      appBar: CustomAppBar(title: context.tr('locations.title')),
      floatingActionButton: FloatingActionButton(
        onPressed: _openCreateSheet,
        backgroundColor: ColorConstant.accent,
        child: const Icon(Icons.add, color: Colors.white),
      ),
      body: RefreshIndicator(
        onRefresh: _reload,
        child: FutureBuilder<List<StoreLocation>>(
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
                        Text(context.tr('locations.loadFailed'), style: TextStyle(color: inkFaint)),
                        const SizedBox(height: 12),
                        OutlinedButton(onPressed: _reload, child: Text(context.tr('common.retry'))),
                      ],
                    ),
                  ),
                ],
              );
            }
            final locations = snapshot.data ?? const [];
            if (locations.isEmpty) {
              return ListView(
                children: [
                  const SizedBox(height: 60),
                  Center(
                    child: Text(
                      context.tr('locations.none'),
                      style: TextStyle(color: inkFaint),
                      textAlign: TextAlign.center,
                    ),
                  ),
                ],
              );
            }
            return ListView(
              padding: const EdgeInsets.fromLTRB(20, 16, 20, 90),
              children: [
                for (final location in locations)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 10),
                    child: _LocationTile(
                      location: location,
                      surface: surface,
                      line: line,
                      ink: ink,
                      inkFaint: inkFaint,
                      onToggleActive: () => _toggleActive(location),
                    ),
                  ),
              ],
            );
          },
        ),
      ),
    );
  }
}

class _LocationTile extends StatelessWidget {
  const _LocationTile({
    required this.location,
    required this.surface,
    required this.line,
    required this.ink,
    required this.inkFaint,
    required this.onToggleActive,
  });

  final StoreLocation location;
  final Color surface;
  final Color line;
  final Color ink;
  final Color inkFaint;
  final VoidCallback onToggleActive;

  @override
  Widget build(BuildContext context) {
    final subtitle = [
      location.address,
      if (location.city != null && location.city!.isNotEmpty) location.city,
      if (location.country != null && location.country!.isNotEmpty) location.country,
    ].join(', ');

    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: surface,
        border: Border.all(color: line),
        borderRadius: BorderRadius.circular(18),
      ),
      child: Row(
        children: [
          Container(
            width: 42,
            height: 42,
            decoration: BoxDecoration(color: ColorConstant.surface2, borderRadius: BorderRadius.circular(12)),
            alignment: Alignment.center,
            child: Icon(Icons.location_on_outlined, size: 18, color: inkFaint),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(location.displayName,
                    style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.w700, color: ink),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis),
                const SizedBox(height: 1),
                Text(subtitle,
                    style: TextStyle(fontSize: 12, color: inkFaint),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis),
              ],
            ),
          ),
          IconButton(
            onPressed: onToggleActive,
            icon: Icon(
              location.isActive ? Icons.visibility_outlined : Icons.visibility_off_outlined,
              size: 19,
              color: location.isActive ? ColorConstant.good : inkFaint,
            ),
            tooltip: location.isActive ? 'Active - tap to deactivate' : 'Inactive - tap to activate',
          ),
        ],
      ),
    );
  }
}

class _LocationFormSheet extends StatefulWidget {
  const _LocationFormSheet({required this.api});

  final LocationApi api;

  @override
  State<_LocationFormSheet> createState() => _LocationFormSheetState();
}

class _LocationFormSheetState extends State<_LocationFormSheet> {
  final formKey = GlobalKey<FormState>();
  final labelCtrl = TextEditingController();
  final addressCtrl = TextEditingController();
  final cityCtrl = TextEditingController();
  final countryCtrl = TextEditingController();
  bool _submitting = false;

  @override
  void dispose() {
    labelCtrl.dispose();
    addressCtrl.dispose();
    cityCtrl.dispose();
    countryCtrl.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (!formKey.currentState!.validate()) return;
    setState(() => _submitting = true);
    try {
      await widget.api.create(
        label: labelCtrl.text.trim().isEmpty ? null : labelCtrl.text.trim(),
        address: addressCtrl.text.trim(),
        city: cityCtrl.text.trim().isEmpty ? null : cityCtrl.text.trim(),
        country: countryCtrl.text.trim().isEmpty ? null : countryCtrl.text.trim(),
      );
      if (!mounted) return;
      Navigator.pop(context, true);
    } catch (e) {
      if (!mounted) return;
      Fluttertoast.showToast(msg: "Couldn't add the location.");
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.of(context).viewInsets.bottom),
      child: Container(
        decoration: BoxDecoration(
          color: context.theme.scaffoldBackgroundColor,
          borderRadius: const BorderRadius.vertical(top: Radius.circular(24)),
        ),
        padding: const EdgeInsets.fromLTRB(20, 20, 20, 24),
        child: Form(
          key: formKey,
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(context.tr('locations.newLocation'), style: context.headlineSmall),
              const SizedBox(height: 16),
              TextFormField(
                controller: labelCtrl,
                decoration: const InputDecoration(labelText: 'Label (e.g. Main branch)'),
              ),
              const SizedBox(height: 12),
              TextFormField(
                controller: addressCtrl,
                decoration: const InputDecoration(labelText: 'Address'),
                maxLines: 2,
                validator: (v) => (v == null || v.trim().isEmpty) ? 'Required' : null,
              ),
              const SizedBox(height: 12),
              Row(
                children: [
                  Expanded(
                    child: TextFormField(
                      controller: cityCtrl,
                      decoration: const InputDecoration(labelText: 'City (optional)'),
                    ),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: TextFormField(
                      controller: countryCtrl,
                      decoration: const InputDecoration(labelText: 'Country (optional)'),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 20),
              SizedBox(
                width: double.infinity,
                height: 48,
                child: FilledButton(
                  onPressed: _submitting ? null : _submit,
                  child: Text(_submitting
                      ? context.tr('common.loading')
                      : context.tr('common.add')),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
