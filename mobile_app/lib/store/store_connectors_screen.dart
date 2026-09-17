import 'package:flutter/material.dart';
import 'package:fluttertoast/fluttertoast.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/api/api_exception.dart';
import 'package:mr_sales/api/connector_api.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/components/custom_appbar.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/l10n/app_strings.dart';
import 'package:mr_sales/state/auth_state.dart';
import 'package:mr_sales/theme.dart';

/// Connectors (Enhance.txt item 7): one on/off toggle per social/messaging
/// platform, same pattern as the Settings notification switch. Turning
/// WhatsApp on means this store is ready to receive messages on its
/// `whatsapp_number` - the owner's own n8n workflow is what actually talks
/// to WhatsApp/Meta/TikTok and relays messages into this platform.
class StoreConnectorsScreen extends StatefulWidget {
  const StoreConnectorsScreen({super.key});

  @override
  State<StoreConnectorsScreen> createState() => _StoreConnectorsScreenState();
}

class _StoreConnectorsScreenState extends State<StoreConnectorsScreen> {
  ConnectorApi? _api;
  Future<ConnectorSettings>? _future;
  bool _busy = false;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _api ??= ConnectorApi(context.read<AuthState>().client);
    _future ??= _api!.getSettings();
  }

  Future<void> _reload() {
    final future = _api!.getSettings();
    setState(() => _future = future);
    return future;
  }

  Future<void> _toggle(_Platform platform, bool value) async {
    final failedMsg = context.trOnce('connectors.updateFailed');
    setState(() => _busy = true);
    try {
      final updated = await _updateOne(platform, value);
      if (mounted) setState(() => _future = Future.value(updated));
    } on ApiException catch (e) {
      Fluttertoast.showToast(msg: e.message);
    } catch (e) {
      Fluttertoast.showToast(msg: failedMsg);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<ConnectorSettings> _updateOne(_Platform platform, bool value) => switch (platform) {
        _Platform.whatsapp => _api!.updateSettings(whatsappEnabled: value),
        _Platform.facebook => _api!.updateSettings(facebookEnabled: value),
        _Platform.instagram => _api!.updateSettings(instagramEnabled: value),
        _Platform.x => _api!.updateSettings(xEnabled: value),
        _Platform.tiktok => _api!.updateSettings(tiktokEnabled: value),
        _Platform.youtube => _api!.updateSettings(youtubeEnabled: value),
      };

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final surface = isDark ? ColorConstant.bgDark2 : ColorConstant.surface;
    final line = isDark ? ColorConstant.bgDark2 : ColorConstant.line;
    final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;
    final inkFaint = isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

    return Scaffold(
      appBar: CustomAppBar(title: context.tr('connectors.title')),
      body: RefreshIndicator(
        onRefresh: _reload,
        child: FutureBuilder<ConnectorSettings>(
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
                        Text(context.tr('connectors.loadFailed'), style: TextStyle(color: inkFaint)),
                        const SizedBox(height: 12),
                        OutlinedButton(onPressed: _reload, child: Text(context.tr('common.retry'))),
                      ],
                    ),
                  ),
                ],
              );
            }
            final settings = snapshot.data!;
            return ListView(
              padding: const EdgeInsets.fromLTRB(20, 16, 20, 24),
              children: [
                Text(context.tr('connectors.subtitle'),
                    style: TextStyle(fontSize: 12.5, color: inkFaint, height: 1.4)),
                const SizedBox(height: 16),
                Container(
                  decoration: BoxDecoration(
                    color: surface,
                    border: Border.all(color: line),
                    borderRadius: BorderRadius.circular(18),
                  ),
                  child: Column(
                    children: [
                      for (final platform in _Platform.values) ...[
                        _ConnectorTile(
                          platform: platform,
                          value: _valueFor(settings, platform),
                          busy: _busy,
                          ink: ink,
                          onChanged: (v) => _toggle(platform, v),
                        ),
                        if (platform != _Platform.values.last) Divider(height: 1, color: line),
                      ],
                    ],
                  ),
                ),
                if (settings.whatsappEnabled) ...[
                  const SizedBox(height: 16),
                  Container(
                    padding: const EdgeInsets.all(14),
                    decoration: BoxDecoration(
                      color: ColorConstant.accentSoft,
                      borderRadius: BorderRadius.circular(14),
                    ),
                    child: Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Icon(Icons.info_outline_rounded, size: 18, color: ColorConstant.accent),
                        const SizedBox(width: 10),
                        Expanded(
                          child: Text(
                            context.tr('connectors.whatsappHint'),
                            style: TextStyle(fontSize: 12, color: ink, height: 1.4),
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
              ],
            );
          },
        ),
      ),
    );
  }

  bool _valueFor(ConnectorSettings s, _Platform p) => switch (p) {
        _Platform.whatsapp => s.whatsappEnabled,
        _Platform.facebook => s.facebookEnabled,
        _Platform.instagram => s.instagramEnabled,
        _Platform.x => s.xEnabled,
        _Platform.tiktok => s.tiktokEnabled,
        _Platform.youtube => s.youtubeEnabled,
      };
}

enum _Platform { whatsapp, facebook, instagram, x, tiktok, youtube }

extension on _Platform {
  IconData get icon => switch (this) {
        _Platform.whatsapp => Icons.chat_outlined,
        _Platform.facebook => Icons.facebook_outlined,
        _Platform.instagram => Icons.camera_alt_outlined,
        _Platform.x => Icons.alternate_email_rounded,
        _Platform.tiktok => Icons.music_note_outlined,
        _Platform.youtube => Icons.smart_display_outlined,
      };

  String labelFor(BuildContext context) => switch (this) {
        _Platform.whatsapp => context.tr('connectors.whatsapp'),
        _Platform.facebook => context.tr('connectors.facebook'),
        _Platform.instagram => context.tr('connectors.instagram'),
        _Platform.x => context.tr('connectors.x'),
        _Platform.tiktok => context.tr('connectors.tiktok'),
        _Platform.youtube => context.tr('connectors.youtube'),
      };
}

class _ConnectorTile extends StatelessWidget {
  const _ConnectorTile({
    required this.platform,
    required this.value,
    required this.busy,
    required this.ink,
    required this.onChanged,
  });

  final _Platform platform;
  final bool value;
  final bool busy;
  final Color ink;
  final ValueChanged<bool> onChanged;

  @override
  Widget build(BuildContext context) {
    return SwitchListTile(
      contentPadding: const EdgeInsets.symmetric(horizontal: 14),
      secondary: Icon(platform.icon, size: 20, color: ink),
      title: Text(platform.labelFor(context),
          style: AppTheme.headlineSmall.copyWith(color: ink, fontSize: 14)),
      value: value,
      activeThumbColor: ColorConstant.accent,
      onChanged: busy ? null : onChanged,
    );
  }
}
