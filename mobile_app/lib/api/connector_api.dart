import 'package:mr_sales/api/api_client.dart';

class ConnectorSettings {
  ConnectorSettings({
    required this.id,
    required this.whatsappEnabled,
    required this.facebookEnabled,
    required this.instagramEnabled,
    required this.xEnabled,
    required this.tiktokEnabled,
    required this.youtubeEnabled,
  });

  factory ConnectorSettings.fromJson(Map<String, dynamic> json) => ConnectorSettings(
        id: json['id'] as String,
        whatsappEnabled: json['whatsapp_enabled'] as bool,
        facebookEnabled: json['facebook_enabled'] as bool,
        instagramEnabled: json['instagram_enabled'] as bool,
        xEnabled: json['x_enabled'] as bool,
        tiktokEnabled: json['tiktok_enabled'] as bool,
        youtubeEnabled: json['youtube_enabled'] as bool,
      );

  final String id;
  final bool whatsappEnabled;
  final bool facebookEnabled;
  final bool instagramEnabled;
  final bool xEnabled;
  final bool tiktokEnabled;
  final bool youtubeEnabled;
}

/// Wraps the store-side connector toggle endpoints (Enhance.txt item 7).
/// Turning WhatsApp on tells the owner's n8n workflow (built separately)
/// this store is ready to receive messages on that number - this app only
/// stores the toggle, it never talks to WhatsApp/Meta/TikTok directly.
class ConnectorApi {
  ConnectorApi(this._client);

  final ApiClient _client;

  Future<ConnectorSettings> getSettings() async {
    final data = await _client.get('/connectors/settings');
    return ConnectorSettings.fromJson(data as Map<String, dynamic>);
  }

  Future<ConnectorSettings> updateSettings({
    bool? whatsappEnabled,
    bool? facebookEnabled,
    bool? instagramEnabled,
    bool? xEnabled,
    bool? tiktokEnabled,
    bool? youtubeEnabled,
  }) async {
    final data = await _client.put(
      '/connectors/settings',
      body: {
        if (whatsappEnabled != null) 'whatsapp_enabled': whatsappEnabled,
        if (facebookEnabled != null) 'facebook_enabled': facebookEnabled,
        if (instagramEnabled != null) 'instagram_enabled': instagramEnabled,
        if (xEnabled != null) 'x_enabled': xEnabled,
        if (tiktokEnabled != null) 'tiktok_enabled': tiktokEnabled,
        if (youtubeEnabled != null) 'youtube_enabled': youtubeEnabled,
      },
    );
    return ConnectorSettings.fromJson(data as Map<String, dynamic>);
  }
}
