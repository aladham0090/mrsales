import 'package:mr_sales/api/api_client.dart';

enum ChatSender { customer, agent }

/// One product surfaced in an assistant reply - every field comes straight
/// from the backend's real product/pricing lookups, never invented by the
/// model (mirrors `app/schemas/chat.py`'s `ProductCard`).
class ChatProductCard {
  ChatProductCard({
    required this.id,
    required this.storeId,
    required this.name,
    required this.price,
    required this.discountedPrice,
    required this.currency,
  });

  factory ChatProductCard.fromJson(Map<String, dynamic> json) => ChatProductCard(
    id: json['id'] as String,
    storeId: json['store_id'] as String,
    name: json['name'] as String,
    price: double.parse(json['price'].toString()),
    discountedPrice: json['discounted_price'] == null
        ? null
        : double.parse(json['discounted_price'].toString()),
    currency: json['currency'] as String,
  );

  final String id;
  final String storeId;
  final String name;
  final double price;
  final double? discountedPrice;
  final String currency;

  bool get hasDiscount => discountedPrice != null;
}

class ChatMessage {
  ChatMessage({
    required this.id,
    required this.sessionId,
    required this.sender,
    required this.content,
    required this.createdAt,
    this.products = const [],
  });

  factory ChatMessage.fromJson(Map<String, dynamic> json) => ChatMessage(
    id: json['id'] as String,
    sessionId: json['session_id'] as String,
    sender: (json['sender_type'] as String) == 'CUSTOMER'
        ? ChatSender.customer
        : ChatSender.agent,
    content: json['content'] as String,
    createdAt: DateTime.parse(json['created_at'] as String),
  );

  final String id;
  final String sessionId;
  final ChatSender sender;
  final String content;
  final DateTime createdAt;
  //: Only ever set on locally-built agent messages from `ChatApi.ask()` -
  //: the message-history endpoint doesn't replay these (Section 24: they're
  //: relayed from a tool call in the moment, not stored as part of the log).
  final List<ChatProductCard> products;
}

class ChatSession {
  ChatSession({
    required this.id,
    required this.status,
    required this.selectedStoreId,
  });

  factory ChatSession.fromJson(Map<String, dynamic> json) => ChatSession(
    id: json['id'] as String,
    status: json['status'] as String,
    selectedStoreId: json['selected_store_id'] as String?,
  );

  final String id;
  final String status;
  final String? selectedStoreId;
}

/// Wraps the customer-facing chat endpoints (Section 14/23). The `/ask`
/// call is the one that reaches the AI gateway and returns a real reply;
/// everything else here only manages the session/message log.
class ChatApi {
  ChatApi(this._client);

  final ApiClient _client;

  Future<ChatSession> startSession() async {
    final data = await _client.post('/chat/sessions');
    return ChatSession.fromJson(data as Map<String, dynamic>);
  }

  Future<List<ChatMessage>> listMessages(String sessionId) async {
    final data = await _client.get('/chat/sessions/$sessionId/messages');
    return (data as List)
        .map((e) => ChatMessage.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  /// Sends [content] to the assistant and returns its reply text plus any
  /// product cards from this turn's search. Persists both the customer
  /// message and the agent's reply server-side.
  Future<(String reply, List<ChatProductCard> products)> ask(
    String sessionId,
    String content,
  ) async {
    final data = await _client.post(
      '/chat/sessions/$sessionId/ask',
      body: {'content': content},
    ) as Map<String, dynamic>;
    final rawProducts = data['products'] as List?;
    final products = rawProducts == null
        ? const <ChatProductCard>[]
        : rawProducts
            .map((e) => ChatProductCard.fromJson(e as Map<String, dynamic>))
            .toList();
    return (data['reply'] as String, products);
  }

  Future<void> selectStore(String sessionId, String? storeId) async {
    await _client.put(
      '/chat/sessions/$sessionId/store',
      body: {'store_id': storeId},
    );
  }

  Future<void> endSession(String sessionId) async {
    await _client.post('/chat/sessions/$sessionId/end');
  }
}
