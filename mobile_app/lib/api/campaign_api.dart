import 'package:mr_sales/api/api_client.dart';

/// The placeholder the target-audience field shows. Mirrors
/// `TARGET_AUDIENCE_PLACEHOLDER` in `app/schemas/campaign.py`.
const String kTargetAudiencePlaceholder =
    'e.g. Women 25-40 in Cairo & Giza, interested in skincare and wellness, '
    'who shop online';

/// The AI-generated ad the campaign workflow produced from the store's brief.
class AdCreative {
  AdCreative({
    required this.headline,
    required this.primaryText,
    required this.description,
    required this.callToAction,
    required this.targetingSummary,
    required this.hashtags,
  });

  factory AdCreative.fromJson(Map<String, dynamic> json) => AdCreative(
        headline: json['headline'] as String? ?? '',
        primaryText: json['primary_text'] as String? ?? '',
        description: json['description'] as String? ?? '',
        callToAction: json['call_to_action'] as String? ?? '',
        targetingSummary: json['targeting_summary'] as String? ?? '',
        hashtags: ((json['hashtags'] as List?) ?? const [])
            .map((e) => e.toString())
            .toList(),
      );

  final String headline;
  final String primaryText;
  final String description;
  final String callToAction;
  final String targetingSummary;
  final List<String> hashtags;
}

class CampaignProductSummary {
  CampaignProductSummary({
    required this.productId,
    required this.name,
    required this.price,
    required this.currency,
  });

  factory CampaignProductSummary.fromJson(Map<String, dynamic> json) =>
      CampaignProductSummary(
        productId: json['product_id'] as String,
        name: json['name'] as String,
        price: double.parse(json['price'].toString()),
        currency: json['currency'] as String,
      );

  final String productId;
  final String name;
  final double price;
  final String currency;
}

class Campaign {
  Campaign({
    required this.id,
    required this.storeId,
    required this.name,
    required this.status,
    required this.dailyBudget,
    required this.currency,
    required this.targetAudience,
    required this.durationDays,
    required this.facebookPage,
    required this.instagramPage,
    required this.tiktokPage,
    required this.whatsappBusinessNumber,
    required this.hasMetaKey,
    required this.startsAt,
    required this.endsAt,
    required this.adCreative,
    required this.creativeModel,
    required this.creativeGeneratedAt,
    required this.products,
  });

  factory Campaign.fromJson(Map<String, dynamic> json) => Campaign(
        id: json['id'] as String,
        storeId: json['store_id'] as String,
        name: json['name'] as String,
        status: json['status'] as String,
        dailyBudget: double.parse(json['daily_budget'].toString()),
        currency: json['currency'] as String,
        targetAudience: json['target_audience'] as String,
        durationDays: json['duration_days'] as int,
        facebookPage: json['facebook_page'] as String?,
        instagramPage: json['instagram_page'] as String?,
        tiktokPage: json['tiktok_page'] as String?,
        whatsappBusinessNumber: json['whatsapp_business_number'] as String?,
        hasMetaKey: json['has_meta_key'] as bool? ?? false,
        startsAt: json['starts_at'] == null
            ? null
            : DateTime.parse(json['starts_at'] as String),
        endsAt: json['ends_at'] == null
            ? null
            : DateTime.parse(json['ends_at'] as String),
        adCreative: json['ad_creative'] == null
            ? null
            : AdCreative.fromJson(json['ad_creative'] as Map<String, dynamic>),
        creativeModel: json['creative_model'] as String?,
        creativeGeneratedAt: json['creative_generated_at'] == null
            ? null
            : DateTime.parse(json['creative_generated_at'] as String),
        products: ((json['products'] as List?) ?? const [])
            .map((e) =>
                CampaignProductSummary.fromJson(e as Map<String, dynamic>))
            .toList(),
      );

  final String id;
  final String storeId;
  final String name;
  final String status;
  final double dailyBudget;
  final String currency;
  final String targetAudience;
  final int durationDays;
  final String? facebookPage;
  final String? instagramPage;
  final String? tiktokPage;
  final String? whatsappBusinessNumber;
  final bool hasMetaKey;
  final DateTime? startsAt;
  final DateTime? endsAt;
  final AdCreative? adCreative;
  final String? creativeModel;
  final DateTime? creativeGeneratedAt;
  final List<CampaignProductSummary> products;

  String get formattedBudget =>
      '${dailyBudget.toStringAsFixed(2)} $currency / day';

  bool get isEditable => status == 'DRAFT' || status == 'SCHEDULED';
}

/// Wraps the store-side campaign endpoints (`app/api/v1/campaign_routes.py`).
/// Every write requires `campaign:manage` (owner + manager) server-side and is
/// scoped to the authenticated store user's own store_id.
///
/// `POST /campaigns` runs the full workflow synchronously: it validates the
/// advertised products, generates ad creative from the brief via the LLM, and
/// returns the finished campaign (creative included).
class CampaignApi {
  CampaignApi(this._client);

  final ApiClient _client;

  Future<List<Campaign>> list({
    int limit = 50,
    int offset = 0,
    String? status,
  }) async {
    final data = await _client.get(
      '/campaigns',
      query: {
        'limit': limit,
        'offset': offset,
        if (status != null) 'campaign_status': status,
      },
    );
    final items = (data as Map<String, dynamic>)['items'] as List;
    return items
        .map((e) => Campaign.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  Future<Campaign> get(String campaignId) async {
    final data = await _client.get('/campaigns/$campaignId');
    return Campaign.fromJson(data as Map<String, dynamic>);
  }

  Future<Campaign> create({
    String? name,
    required List<String> productIds,
    required double dailyBudget,
    String currency = 'EGP',
    required String targetAudience,
    required int durationDays,
    String? facebookPage,
    String? instagramPage,
    String? tiktokPage,
    String? whatsappBusinessNumber,
    String? metaApiKey,
  }) async {
    final data = await _client.post(
      '/campaigns',
      body: {
        if (name != null && name.isNotEmpty) 'name': name,
        'product_ids': productIds,
        'daily_budget': dailyBudget,
        'currency': currency,
        'target_audience': targetAudience,
        'duration_days': durationDays,
        if (_notBlank(facebookPage)) 'facebook_page': facebookPage,
        if (_notBlank(instagramPage)) 'instagram_page': instagramPage,
        if (_notBlank(tiktokPage)) 'tiktok_page': tiktokPage,
        if (_notBlank(whatsappBusinessNumber))
          'whatsapp_business_number': whatsappBusinessNumber,
        if (_notBlank(metaApiKey)) 'meta_api_key': metaApiKey,
      },
    );
    return Campaign.fromJson(data as Map<String, dynamic>);
  }

  /// PATCH sends only the named fields. `productIds`, when given, replaces the
  /// advertised set wholesale. Pass `metaApiKey: ''` to clear stored credentials.
  Future<Campaign> update(
    String campaignId, {
    String? name,
    List<String>? productIds,
    double? dailyBudget,
    String? currency,
    String? targetAudience,
    int? durationDays,
    String? facebookPage,
    String? instagramPage,
    String? tiktokPage,
    String? whatsappBusinessNumber,
    String? metaApiKey,
  }) async {
    final data = await _client.patch(
      '/campaigns/$campaignId',
      body: {
        if (name != null) 'name': name,
        if (productIds != null) 'product_ids': productIds,
        if (dailyBudget != null) 'daily_budget': dailyBudget,
        if (currency != null) 'currency': currency,
        if (targetAudience != null) 'target_audience': targetAudience,
        if (durationDays != null) 'duration_days': durationDays,
        if (facebookPage != null) 'facebook_page': facebookPage,
        if (instagramPage != null) 'instagram_page': instagramPage,
        if (tiktokPage != null) 'tiktok_page': tiktokPage,
        if (whatsappBusinessNumber != null)
          'whatsapp_business_number': whatsappBusinessNumber,
        if (metaApiKey != null) 'meta_api_key': metaApiKey,
      },
    );
    return Campaign.fromJson(data as Map<String, dynamic>);
  }

  /// Re-runs ad generation against the stored brief.
  Future<Campaign> regenerate(String campaignId) async {
    final data = await _client.post('/campaigns/$campaignId/regenerate');
    return Campaign.fromJson(data as Map<String, dynamic>);
  }

  /// Moves a campaign through its lifecycle: SCHEDULED / RUNNING / ENDED /
  /// CANCELLED. The backend enforces which transitions are legal.
  Future<Campaign> setStatus(String campaignId, String status) async {
    final data = await _client.patch(
      '/campaigns/$campaignId/status',
      body: {'status': status},
    );
    return Campaign.fromJson(data as Map<String, dynamic>);
  }

  static bool _notBlank(String? s) => s != null && s.trim().isNotEmpty;
}
