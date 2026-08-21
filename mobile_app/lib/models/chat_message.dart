enum ChatSender { customer, agent }

class ChatMessageData {
  const ChatMessageData({required this.sender, required this.text});

  final ChatSender sender;
  final String text;
}
