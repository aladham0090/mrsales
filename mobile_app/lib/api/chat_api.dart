import 'package:mr_sales/api/api_client.dart';

enum ChatSender { customer, agent }

class ChatMessage {
  ChatMessage({
    required this.id,
    required this.sessionId,
    required this.sender,
    required this.content,
    required this.createdAt,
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

  /// Sends [content] to the assistant and returns its reply text. Persists
  /// both the customer message and the agent's reply server-side.
  Future<String> ask(String sessionId, String content) async {
    final data = await _client.post(
      '/chat/sessions/$sessionId/ask',
      body: {'content': content},
    );
    return (data as Map<String, dynamic>)['reply'] as String;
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
