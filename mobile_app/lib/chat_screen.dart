import 'package:flutter/material.dart';
import 'package:fluttertoast/fluttertoast.dart';
import 'package:mr_sales/api/api_exception.dart';
import 'package:mr_sales/api/chat_api.dart';
import 'package:mr_sales/api/product_api.dart';
import 'package:mr_sales/components/assistant_avatar.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/l10n/app_strings.dart';
import 'package:mr_sales/state/auth_state.dart';
import 'package:mr_sales/state/cart_state.dart';
import 'package:mr_sales/voice_conversation_screen.dart';
import 'package:mr_sales/voice_entry_screen.dart';
import 'package:provider/provider.dart';

/// The AI conversational shopping screen for Mr.Sales.
///
/// Starts a real chat session on the backend, loads its message history,
/// and sends each customer message to the AI gateway via `/ask`. This
/// screen owns the animated [AssistantAvatar] and the message thread/input
/// bar.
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

  ChatApi? _api;
  String? _sessionId;
  final List<ChatMessage> _messages = [];
  bool _isReplying = false;
  bool _isLoadingSession = true;
  String? _loadError;

  /// Off by default: cards show the plain price until the customer asks to
  /// see discounts (Section 24 - the AI never invents a discount; this only
  /// toggles whether the already-computed `discountedPrice` is displayed).
  bool _showDiscounts = false;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    // ChatApi depends on the shared ApiClient from AuthState; build it once
    // per screen instance, on first frame, not per rebuild.
    _api ??= ChatApi(context.read<AuthState>().client);
  }

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _startSession());
  }

  Future<void> _startSession() async {
    setState(() {
      _isLoadingSession = true;
      _loadError = null;
    });
    try {
      final api = _api!;
      final session = await api.startSession();
      final history = await api.listMessages(session.id);
      if (!mounted) return;
      setState(() {
        _sessionId = session.id;
        _messages
          ..clear()
          ..addAll(history);
        _isLoadingSession = false;
      });
    } on ApiException catch (e) {
      if (!mounted) return;
      setState(() {
        _loadError = e.message;
        _isLoadingSession = false;
      });
    } on ApiConnectionException catch (e) {
      if (!mounted) return;
      setState(() {
        _loadError = e.message;
        _isLoadingSession = false;
      });
    }
  }

  /// Ending is a deliberate, terminal action (the session moves to
  /// COMPLETED server-side and cannot be resumed) - it only runs when the
  /// customer explicitly asks for a fresh conversation, never on navigation.
  Future<void> _startNewConversation() async {
    final sessionId = _sessionId;
    if (sessionId != null) {
      try {
        await _api!.endSession(sessionId);
      } catch (_) {
        // Best-effort: starting a new session below is what the customer
        // actually asked for, even if ending the old one failed.
      }
    }
    setState(() {
      _messages.clear();
      _sessionId = null;
    });
    await _startSession();
  }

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
                        color: _sessionId != null ? ColorConstant.good : inkFaint,
                        shape: BoxShape.circle,
                      ),
                    ),
                    const SizedBox(width: 7),
                    Text(
                      context.tr('chat.assistant'),
                      style: TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600, color: inkFaint),
                    ),
                  ],
                ),
                Row(
                  children: [
                    InkWell(
                      borderRadius: BorderRadius.circular(20),
                      onTap: _messages.isEmpty ? null : _startNewConversation,
                      child: Padding(
                        padding: const EdgeInsets.all(2.0),
                        child: Icon(
                          Icons.add_comment_outlined,
                          size: 19,
                          color: _messages.isEmpty ? inkFaint.withValues(alpha: 0.4) : inkFaint,
                        ),
                      ),
                    ),
                    const SizedBox(width: 12),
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
                    context.tr('chat.typing'),
                    style: TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: inkFaint),
                  ),
                ],
              ],
            ),
          ),

          // message thread / loading / error states
          Expanded(child: _buildBody(surface, line, ink, inkFaint)),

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
                      _QuickChip(
                        label: _showDiscounts ? 'Hide discounts' : 'Show discounts',
                        surface: surface,
                        line: line,
                        textColor: context.theme.colorScheme.onSurface,
                        active: _showDiscounts,
                        onTap: () => setState(() => _showDiscounts = !_showDiscounts),
                      ),
                      const SizedBox(width: 8),
                      _QuickChip(
                        label: 'More options',
                        surface: surface,
                        line: line,
                        textColor: context.theme.colorScheme.onSurface,
                        onTap: () {},
                      ),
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
                          enabled: _sessionId != null && !_isReplying,
                          onSubmitted: (_) => _sendMessage(),
                          decoration: InputDecoration(
                            hintText: context.tr('chat.inputHint'),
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
                      onTap: _sessionId != null && !_isReplying ? _sendMessage : null,
                      child: Container(
                        width: 40,
                        height: 40,
                        decoration: BoxDecoration(
                          color: _sessionId != null && !_isReplying
                              ? ColorConstant.accent
                              : ColorConstant.accent.withValues(alpha: 0.4),
                          shape: BoxShape.circle,
                        ),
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

  Widget _buildBody(Color surface, Color line, Color ink, Color inkFaint) {
    if (_isLoadingSession) {
      return const Center(child: CircularProgressIndicator(color: ColorConstant.accent));
    }
    if (_loadError != null) {
      return Center(
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 32),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(Icons.cloud_off_rounded, size: 32, color: inkFaint),
              const SizedBox(height: 10),
              Text(_loadError!, textAlign: TextAlign.center, style: TextStyle(fontSize: 13, color: inkFaint)),
              const SizedBox(height: 14),
              TextButton(onPressed: _startSession, child: Text(context.tr('chat.tryAgain'))),
            ],
          ),
        ),
      );
    }
    if (_messages.isEmpty) {
      return Center(
        child: Text(
          context.tr('chat.emptyHint'),
          style: TextStyle(fontSize: 13, color: inkFaint),
        ),
      );
    }
    return ListView.separated(
      controller: _scrollController,
      padding: const EdgeInsets.fromLTRB(18, 12, 18, 8),
      itemCount: _messages.length,
      separatorBuilder: (_, __) => const SizedBox(height: 12),
      itemBuilder: (context, index) => _MessageBubble(
        message: _messages[index],
        surface: surface,
        line: line,
        ink: ink,
        showDiscounts: _showDiscounts,
        onAddToCart: _addToCart,
      ),
    );
  }

  Future<void> _sendMessage() async {
    final text = _inputController.text.trim();
    final sessionId = _sessionId;
    if (text.isEmpty || sessionId == null || _isReplying) return;

    _inputController.clear();
    setState(() {
      _messages.add(
        ChatMessage(
          id: 'pending-${DateTime.now().microsecondsSinceEpoch}',
          sessionId: sessionId,
          sender: ChatSender.customer,
          content: text,
          createdAt: DateTime.now(),
        ),
      );
      _isReplying = true;
    });
    _scrollToBottom();

    try {
      final (reply, products) = await _api!.ask(sessionId, text);
      if (!mounted) return;
      setState(() {
        _messages.add(
          ChatMessage(
            id: 'pending-${DateTime.now().microsecondsSinceEpoch}',
            sessionId: sessionId,
            sender: ChatSender.agent,
            content: reply,
            createdAt: DateTime.now(),
            products: products,
          ),
        );
        _isReplying = false;
      });
    } on ApiException catch (e) {
      if (!mounted) return;
      setState(() {
        _messages.add(
          ChatMessage(
            id: 'error-${DateTime.now().microsecondsSinceEpoch}',
            sessionId: sessionId,
            sender: ChatSender.agent,
            content: e.message,
            createdAt: DateTime.now(),
          ),
        );
        _isReplying = false;
      });
    } on ApiConnectionException catch (e) {
      if (!mounted) return;
      setState(() {
        _messages.add(
          ChatMessage(
            id: 'error-${DateTime.now().microsecondsSinceEpoch}',
            sessionId: sessionId,
            sender: ChatSender.agent,
            content: e.message,
            createdAt: DateTime.now(),
          ),
        );
        _isReplying = false;
      });
    }
    _scrollToBottom();
  }

  /// Re-fetches the full product (chat cards only carry the fields needed to
  /// render them) so [CartState.addProduct] gets the same shape it expects
  /// from the shop/search flow - no separate "chat cart" code path.
  Future<void> _addToCart(ChatProductCard card) async {
    final addedSuffix = context.trOnce('chat.addedToCart');
    final failMsg = context.trOnce('chat.addFailed');
    try {
      final client = context.read<AuthState>().client;
      final product = await ProductApi(client).getPublic(card.id);
      if (!mounted) return;
      context.read<CartState>().addProduct(product);
      Fluttertoast.showToast(msg: '${product.name} $addedSuffix');
    } catch (e) {
      Fluttertoast.showToast(msg: failMsg);
    }
  }

  void _scrollToBottom() {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!_scrollController.hasClients) return;
      _scrollController.animateTo(
        _scrollController.position.maxScrollExtent,
        duration: const Duration(milliseconds: 250),
        curve: Curves.easeOut,
      );
    });
  }
}

class _MessageBubble extends StatelessWidget {
  const _MessageBubble({
    required this.message,
    required this.surface,
    required this.line,
    required this.ink,
    required this.showDiscounts,
    required this.onAddToCart,
  });

  final ChatMessage message;
  final Color surface;
  final Color line;
  final Color ink;
  final bool showDiscounts;
  final void Function(ChatProductCard card) onAddToCart;

  @override
  Widget build(BuildContext context) {
    final isCustomer = message.sender == ChatSender.customer;
    return Align(
      alignment: isCustomer ? Alignment.centerRight : Alignment.centerLeft,
      child: ConstrainedBox(
        constraints: BoxConstraints(maxWidth: MediaQuery.of(context).size.width * 0.78),
        child: Column(
          crossAxisAlignment: isCustomer ? CrossAxisAlignment.end : CrossAxisAlignment.start,
          children: [
            Container(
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
                message.content,
                style: TextStyle(
                  fontSize: 14,
                  height: 1.5,
                  color: isCustomer ? Colors.white : ink,
                ),
              ),
            ),
            if (!isCustomer && message.products.isNotEmpty) ...[
              const SizedBox(height: 8),
              _ProductCardGrid(
                products: message.products,
                surface: surface,
                line: line,
                ink: ink,
                showDiscounts: showDiscounts,
                onAddToCart: onAddToCart,
              ),
            ],
          ],
        ),
      ),
    );
  }
}

/// Up to 4 recommendation boxes for the products this turn's search found.
/// No real photos yet (per the spec: "just create the space") - each box
/// reserves an image slot so photos can be dropped in later without a
/// layout change.
class _ProductCardGrid extends StatelessWidget {
  const _ProductCardGrid({
    required this.products,
    required this.surface,
    required this.line,
    required this.ink,
    required this.showDiscounts,
    required this.onAddToCart,
  });

  final List<ChatProductCard> products;
  final Color surface;
  final Color line;
  final Color ink;
  final bool showDiscounts;
  final void Function(ChatProductCard card) onAddToCart;

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      width: MediaQuery.of(context).size.width * 0.78,
      child: Wrap(
        spacing: 8,
        runSpacing: 8,
        children: [
          for (final product in products)
            SizedBox(
              width: (MediaQuery.of(context).size.width * 0.78 - 8) / 2,
              child: _ProductCard(
                product: product,
                surface: surface,
                line: line,
                ink: ink,
                showDiscount: showDiscounts && product.hasDiscount,
                onAddToCart: () => onAddToCart(product),
              ),
            ),
        ],
      ),
    );
  }
}

class _ProductCard extends StatelessWidget {
  const _ProductCard({
    required this.product,
    required this.surface,
    required this.line,
    required this.ink,
    required this.showDiscount,
    required this.onAddToCart,
  });

  final ChatProductCard product;
  final Color surface;
  final Color line;
  final Color ink;
  final bool showDiscount;
  final VoidCallback onAddToCart;

  @override
  Widget build(BuildContext context) {
    return Container(
      decoration: BoxDecoration(
        color: surface,
        border: Border.all(color: line),
        borderRadius: BorderRadius.circular(14),
      ),
      clipBehavior: Clip.antiAlias,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          // Placeholder for a product photo - reserved space only, per spec.
          AspectRatio(
            aspectRatio: 1.4,
            child: Container(
              color: ColorConstant.surface2.withValues(alpha: 0.5),
              alignment: Alignment.center,
              child: Icon(Icons.image_outlined, size: 22, color: ink.withValues(alpha: 0.25)),
            ),
          ),
          Padding(
            padding: const EdgeInsets.all(10),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  product.name,
                  style: TextStyle(fontSize: 12.5, fontWeight: FontWeight.w700, color: ink),
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                ),
                const SizedBox(height: 4),
                if (showDiscount) ...[
                  Row(
                    children: [
                      Text(
                        '${product.price.toStringAsFixed(2)} ${product.currency}',
                        style: TextStyle(
                          fontSize: 11,
                          color: ink.withValues(alpha: 0.5),
                          decoration: TextDecoration.lineThrough,
                        ),
                      ),
                    ],
                  ),
                  Text(
                    '${product.discountedPrice!.toStringAsFixed(2)} ${product.currency}',
                    style: const TextStyle(
                        fontSize: 13, fontWeight: FontWeight.w700, color: ColorConstant.good),
                  ),
                ] else
                  Text(
                    '${product.price.toStringAsFixed(2)} ${product.currency}',
                    style: TextStyle(fontSize: 13, fontWeight: FontWeight.w700, color: ink),
                  ),
                const SizedBox(height: 8),
                SizedBox(
                  width: double.infinity,
                  height: 30,
                  child: OutlinedButton(
                    style: OutlinedButton.styleFrom(
                      padding: EdgeInsets.zero,
                      textStyle: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.w600),
                    ),
                    onPressed: onAddToCart,
                    child: Text(context.tr('chat.addToCart')),
                  ),
                ),
              ],
            ),
          ),
        ],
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
    required this.onTap,
    this.active = false,
  });

  final String label;
  final Color surface;
  final Color line;
  final Color textColor;
  final VoidCallback onTap;
  final bool active;

  @override
  Widget build(BuildContext context) {
    return Material(
      color: active ? ColorConstant.accentSoft : surface,
      borderRadius: BorderRadius.circular(100),
      child: InkWell(
        borderRadius: BorderRadius.circular(100),
        onTap: onTap,
        child: Container(
          padding: const EdgeInsets.symmetric(horizontal: 13, vertical: 7),
          decoration: BoxDecoration(
            border: Border.all(color: active ? ColorConstant.accent : line),
            borderRadius: BorderRadius.circular(100),
          ),
          child: Text(
            label,
            style: TextStyle(
              fontSize: 12.5,
              fontWeight: FontWeight.w600,
              color: active ? ColorConstant.accent : textColor,
            ),
          ),
        ),
      ),
    );
  }
}
