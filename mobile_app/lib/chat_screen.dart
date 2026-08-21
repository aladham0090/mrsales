import 'package:flutter/material.dart';
import 'package:mr_sales/components/assistant_avatar.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/models/chat_message.dart';
import 'package:mr_sales/voice_conversation_screen.dart';
import 'package:mr_sales/voice_entry_screen.dart';

/// The AI conversational shopping screen for Mr.Sales.
///
/// UI-only for now: messages are held in local state and there is no real
/// backend call yet (that lands in a later pass, wiring this to the
/// Mr.Sales FastAPI `/chat` + AI gateway endpoints). This screen owns the
/// animated [AssistantAvatar] and the message thread/input bar.
class ChatScreen extends StatefulWidget {
  const ChatScreen({super.key, this.onOpenDrawer});

  /// When set (store context), shows a hamburger icon that opens the
  /// store-only slide-bar drawer instead of leaving the leading slot empty.
  final VoidCallback? onOpenDrawer;

  @override
  State<ChatScreen> createState() => _ChatScreenState();
}

class _ChatScreenState extends State<ChatScreen> {
  final _inputController = TextEditingController();
  final _scrollController = ScrollController();
  bool _isReplying = true;

  final List<ChatMessageData> _messages = const [
    ChatMessageData(
      sender: ChatSender.agent,
      text: "Hi! I'm here to help you shop. What are you looking for today?",
    ),
    ChatMessageData(
      sender: ChatSender.customer,
      text: 'Do you have any running shoes under 1000 EGP?',
    ),
    ChatMessageData(
      sender: ChatSender.agent,
      text: 'Found a few! Trail Runner Pro at Cairo Sports Co. is 850 EGP - '
          'want the details or shall I check for any active discounts?',
    ),
  ];

  @override
  void dispose() {
    _inputController.dispose();
    _scrollController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final surface = isDark ? ColorConstant.bgDark2 : ColorConstant.surface;
    final line = isDark ? ColorConstant.bgDark2 : ColorConstant.line;
    final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;
    final inkFaint = isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

    return SafeArea(
      child: Column(
        children: [
          // top bar
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 4),
            child: Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                widget.onOpenDrawer != null
                    ? InkWell(
                        borderRadius: BorderRadius.circular(20),
                        onTap: widget.onOpenDrawer,
                        child: Icon(Icons.menu_rounded, size: 20, color: inkFaint),
                      )
                    : const SizedBox(width: 20),
                Row(
                  children: [
                    Container(
                      width: 7,
                      height: 7,
                      decoration: BoxDecoration(
                        color: ColorConstant.good,
                        shape: BoxShape.circle,
                      ),
                    ),
                    const SizedBox(width: 7),
                    Text(
                      'Mr.Sales Assistant',
                      style: TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600, color: inkFaint),
                    ),
                  ],
                ),
                InkWell(
                  borderRadius: BorderRadius.circular(20),
                  onTap: () => Navigator.push(
                    context,
                    MaterialPageRoute(builder: (context) => const VoiceConversationScreen()),
                  ),
                  child: Padding(
                    padding: const EdgeInsets.all(2.0),
                    child: Icon(Icons.mic_none_rounded, size: 20, color: inkFaint),
                  ),
                ),
              ],
            ),
          ),

          // floating assistant character
          Padding(
            padding: const EdgeInsets.only(top: 4, bottom: 4),
            child: Column(
              children: [
                AssistantAvatar(isReplying: _isReplying),
                if (_isReplying) ...[
                  const SizedBox(height: 6),
                  Text(
                    'typing...',
                    style: TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: inkFaint),
                  ),
                ],
              ],
            ),
          ),

          // message thread
          Expanded(
            child: ListView.separated(
              controller: _scrollController,
              padding: const EdgeInsets.fromLTRB(18, 12, 18, 8),
              itemCount: _messages.length,
              separatorBuilder: (_, __) => const SizedBox(height: 12),
              itemBuilder: (context, index) => _MessageBubble(
                message: _messages[index],
                surface: surface,
                line: line,
                ink: ink,
              ),
            ),
          ),

          // quick chips + input bar
          Padding(
            padding: const EdgeInsets.fromLTRB(18, 6, 18, 6),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                SingleChildScrollView(
                  scrollDirection: Axis.horizontal,
                  child: Row(
                    children: [
                      _QuickChip(label: 'Show discounts', surface: surface, line: line, textColor: context.theme.colorScheme.onSurface),
                      const SizedBox(width: 8),
                      _QuickChip(label: 'Add to cart', surface: surface, line: line, textColor: context.theme.colorScheme.onSurface),
                      const SizedBox(width: 8),
                      _QuickChip(label: 'More options', surface: surface, line: line, textColor: context.theme.colorScheme.onSurface),
                    ],
                  ),
                ),
                const SizedBox(height: 10),
                Row(
                  children: [
                    Expanded(
                      child: Container(
                        padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 4),
                        decoration: BoxDecoration(
                          color: surface,
                          border: Border.all(color: line),
                          borderRadius: BorderRadius.circular(24),
                        ),
                        child: TextField(
                          controller: _inputController,
                          decoration: InputDecoration(
                            hintText: 'Message Mr.Sales...',
                            hintStyle: TextStyle(color: inkFaint, fontSize: 14),
                            border: InputBorder.none,
                          ),
                          style: TextStyle(color: ink, fontSize: 14),
                        ),
                      ),
                    ),
                    const SizedBox(width: 8),
                    InkWell(
                      borderRadius: BorderRadius.circular(20),
                      onTap: () => Navigator.push(
                        context,
                        MaterialPageRoute(builder: (context) => const VoiceEntryScreen()),
                      ),
                      child: Container(
                        width: 40,
                        height: 40,
                        decoration: BoxDecoration(color: surface, shape: BoxShape.circle, border: Border.all(color: line)),
                        child: Icon(Icons.mic_none_rounded, size: 17, color: context.theme.colorScheme.onSurface),
                      ),
                    ),
                    const SizedBox(width: 8),
                    InkWell(
                      borderRadius: BorderRadius.circular(20),
                      onTap: _sendMessage,
                      child: Container(
                        width: 40,
                        height: 40,
                        decoration: const BoxDecoration(color: ColorConstant.accent, shape: BoxShape.circle),
                        child: const Icon(Icons.arrow_forward_rounded, size: 17, color: Colors.white),
                      ),
                    ),
                  ],
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  void _sendMessage() {
    final text = _inputController.text.trim();
    if (text.isEmpty) return;
    setState(() {
      _messages.add(ChatMessageData(sender: ChatSender.customer, text: text));
      _inputController.clear();
      _isReplying = true;
    });
  }
}

class _MessageBubble extends StatelessWidget {
  const _MessageBubble({
    required this.message,
    required this.surface,
    required this.line,
    required this.ink,
  });

  final ChatMessageData message;
  final Color surface;
  final Color line;
  final Color ink;

  @override
  Widget build(BuildContext context) {
    final isCustomer = message.sender == ChatSender.customer;
    return Align(
      alignment: isCustomer ? Alignment.centerRight : Alignment.centerLeft,
      child: ConstrainedBox(
        constraints: BoxConstraints(maxWidth: MediaQuery.of(context).size.width * 0.78),
        child: Container(
          padding: const EdgeInsets.symmetric(horizontal: 15, vertical: 12),
          decoration: BoxDecoration(
            color: isCustomer ? ColorConstant.accent : surface,
            border: isCustomer ? null : Border.all(color: line),
            borderRadius: BorderRadius.only(
              topLeft: const Radius.circular(18),
              topRight: const Radius.circular(18),
              bottomLeft: Radius.circular(isCustomer ? 18 : 4),
              bottomRight: Radius.circular(isCustomer ? 4 : 18),
            ),
          ),
          child: Text(
            message.text,
            style: TextStyle(
              fontSize: 14,
              height: 1.5,
              color: isCustomer ? Colors.white : ink,
            ),
          ),
        ),
      ),
    );
  }
}

class _QuickChip extends StatelessWidget {
  const _QuickChip({
    required this.label,
    required this.surface,
    required this.line,
    required this.textColor,
  });

  final String label;
  final Color surface;
  final Color line;
  final Color textColor;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 13, vertical: 7),
      decoration: BoxDecoration(
        color: surface,
        border: Border.all(color: line),
        borderRadius: BorderRadius.circular(100),
      ),
      child: Text(
        label,
        style: TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600, color: textColor),
      ),
    );
  }
}
