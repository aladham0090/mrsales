import 'package:mr_sales/api/api_client.dart';

enum OwnerChatSender { owner, agent }

class OwnerChatMessage {
  OwnerChatMessage({
    required this.id,
    required this.sessionId,
    required this.sender,
    required this.content,
    required this.createdAt,
  });

  factory OwnerChatMessage.fromJson(Map<String, dynamic> json) =>
      OwnerChatMessage(
        id: json['id'] as String,
        sessionId: json['session_id'] as String,
        // Anything not written by the assistant is the store user's own turn.
        sender: (json['sender_type'] as String) == 'AI_AGENT'
            ? OwnerChatSender.agent
            : OwnerChatSender.owner,
        content: json['content'] as String,
        createdAt: DateTime.parse(json['created_at'] as String),
      );

  final String id;
  final String sessionId;
  final OwnerChatSender sender;
  final String content;
  final DateTime createdAt;
}

class OwnerChatSession {
  OwnerChatSession({
    required this.id,
    required this.storeId,
    required this.status,
  });

  factory OwnerChatSession.fromJson(Map<String, dynamic> json) =>
      OwnerChatSession(
        id: json['id'] as String,
        storeId: json['store_id'] as String,
        status: json['status'] as String,
      );

  final String id;
  final String storeId;
  final String status;
}

/// Wraps the store-owner chat endpoints. Separate from [ChatApi] because the
/// two surfaces use different token families - a customer token is rejected
/// here and a store token is rejected there, by design.
///
/// The assistant behind `/ask` is read-only: it answers questions about the
/// store's own sales, inventory, and suppliers using the same services the
/// report screens call, and cannot spend money or change stock.
class OwnerChatApi {
  OwnerChatApi(this._client);

  final ApiClient _client;

  Future<OwnerChatSession> startSession() async {
    final data = await _client.post('/owner-chat/sessions');
    return OwnerChatSession.fromJson(data as Map<String, dynamic>);
  }

  Future<List<OwnerChatMessage>> listMessages(String sessionId) async {
    final data = await _client.get('/owner-chat/sessions/$sessionId/messages');
    return (data as List)
        .map((e) => OwnerChatMessage.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  /// Sends [content] to the assistant and returns its reply text. Persists
  /// both the owner's message and the reply server-side.
  Future<String> ask(String sessionId, String content) async {
    final data = await _client.post(
      '/owner-chat/sessions/$sessionId/ask',
      body: {'content': content},
    );
    return (data as Map<String, dynamic>)['reply'] as String;
  }

  Future<void> endSession(String sessionId) async {
    await _client.post('/owner-chat/sessions/$sessionId/end');
  }
}
