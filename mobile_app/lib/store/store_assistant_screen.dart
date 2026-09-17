import 'package:flutter/material.dart';
import 'package:mr_sales/api/api_exception.dart';
import 'package:mr_sales/api/owner_chat_api.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/components/custom_appbar.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/l10n/app_strings.dart';
import 'package:mr_sales/state/auth_state.dart';
import 'package:mr_sales/store/store_inventory_report_screen.dart';
import 'package:provider/provider.dart';

/// The store owner's assistant: ask questions about the store's own sales,
/// inventory, and suppliers in plain language.
///
/// Deliberately a separate screen from the customer [ChatScreen] rather than
/// the same widget behind a flag - the two use different token families and
/// different endpoints, mirroring the backend's identity separation.
///
/// The assistant is read-only. Every figure it quotes comes from the same
/// services the report screens call, so an answer here and a number on the
/// Inventory or Suppliers screen can never disagree.
class StoreAssistantScreen extends StatefulWidget {
  const StoreAssistantScreen({super.key});

  @override
  State<StoreAssistantScreen> createState() => _StoreAssistantScreenState();
}

class _StoreAssistantScreenState extends State<StoreAssistantScreen> {
  List<String> _suggestionsFor(BuildContext context) => [
        context.tr('assistant.suggestWeek'),
        context.tr('assistant.suggestLow'),
        context.tr('assistant.suggestOwe'),
      ];

  final _inputController = TextEditingController();
  final _scrollController = ScrollController();

  OwnerChatApi? _api;
  String? _sessionId;
  final List<OwnerChatMessage> _messages = [];
  bool _isReplying = false;
  bool _isLoadingSession = true;
  String? _loadError;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _api ??= OwnerChatApi(context.read<AuthState>().client);
  }

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _startSession());
  }

  @override
  void dispose() {
    _inputController.dispose();
    _scrollController.dispose();
    super.dispose();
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
  /// owner explicitly asks for a fresh conversation, never on navigation.
  Future<void> _startNewConversation() async {
    final sessionId = _sessionId;
    if (sessionId != null) {
      try {
        await _api!.endSession(sessionId);
      } catch (_) {
        // Best-effort: starting a new session below is what the owner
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
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final surface = isDark ? ColorConstant.bgDark2 : ColorConstant.surface;
    final line = isDark ? ColorConstant.bgDark2 : ColorConstant.line;
    final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;
    final inkFaint =
        isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

    return Scaffold(
      appBar: CustomAppBar(
        title: context.tr('assistant.title'),
        actions: [
          IconButton(
            onPressed: _messages.isEmpty ? null : _startNewConversation,
            icon: Icon(Icons.add_comment_outlined, size: 20, color: ink),
            tooltip: context.tr('assistant.newConversation'),
          ),
        ],
      ),
      body: SafeArea(
        child: Column(
          children: [
            Expanded(child: _buildBody(surface, line, ink, inkFaint)),
            Padding(
              padding: const EdgeInsets.fromLTRB(18, 0, 18, 6),
              child: Align(
                alignment: AlignmentDirectional.centerStart,
                child: TextButton.icon(
                  onPressed: () => Navigator.push(
                    context,
                    MaterialPageRoute(builder: (_) => const StoreInventoryReportScreen()),
                  ),
                  icon: const Icon(Icons.file_download_outlined, size: 15),
                  label: Text(context.tr('assistant.fullReports'), style: const TextStyle(fontSize: 12)),
                  style: TextButton.styleFrom(
                    padding: const EdgeInsets.symmetric(horizontal: 4),
                    minimumSize: Size.zero,
                    tapTargetSize: MaterialTapTargetSize.shrinkWrap,
                    foregroundColor: ColorConstant.accent,
                  ),
                ),
              ),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(18, 6, 18, 12),
              child: Column(
                children: [
                  SingleChildScrollView(
                    scrollDirection: Axis.horizontal,
                    child: Row(
                      children: [
                        for (final suggestion in _suggestionsFor(context)) ...[
                          _SuggestionChip(
                            label: suggestion,
                            surface: surface,
                            line: line,
                            textColor: context.theme.colorScheme.onSurface,
                            onTap: _sessionId != null && !_isReplying
                                ? () => _sendMessage(text: suggestion)
                                : null,
                          ),
                          const SizedBox(width: 8),
                        ],
                      ],
                    ),
                  ),
                  const SizedBox(height: 10),
                  Row(
                    children: [
                      Expanded(
                        child: Container(
                          padding: const EdgeInsets.symmetric(
                              horizontal: 18, vertical: 4),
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
                              hintText: context.tr('assistant.askAboutStore'),
                              hintStyle:
                                  TextStyle(color: inkFaint, fontSize: 14),
                              border: InputBorder.none,
                            ),
                            style: TextStyle(color: ink, fontSize: 14),
                          ),
                        ),
                      ),
                      const SizedBox(width: 8),
                      InkWell(
                        borderRadius: BorderRadius.circular(20),
                        onTap: _sessionId != null && !_isReplying
                            ? () => _sendMessage()
                            : null,
                        child: Container(
                          width: 40,
                          height: 40,
                          decoration: BoxDecoration(
                            color: _sessionId != null && !_isReplying
                                ? ColorConstant.accent
                                : ColorConstant.accent.withValues(alpha: 0.4),
                            shape: BoxShape.circle,
                          ),
                          child: _isReplying
                              ? const Padding(
                                  padding: EdgeInsets.all(11),
                                  child: CircularProgressIndicator(
                                      strokeWidth: 2, color: Colors.white),
                                )
                              : const Icon(Icons.arrow_forward_rounded,
                                  size: 17, color: Colors.white),
                        ),
                      ),
                    ],
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildBody(Color surface, Color line, Color ink, Color inkFaint) {
    if (_isLoadingSession) {
      return const Center(
          child: CircularProgressIndicator(color: ColorConstant.accent));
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
              Text(_loadError!,
                  textAlign: TextAlign.center,
                  style: TextStyle(fontSize: 13, color: inkFaint)),
              const SizedBox(height: 14),
              TextButton(
                  onPressed: _startSession, child: Text(context.tr('assistant.tryAgain'))),
            ],
          ),
        ),
      );
    }
    if (_messages.isEmpty) {
      return Center(
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 40),
          child: Text(
            context.tr('assistant.emptyHint'),
            textAlign: TextAlign.center,
            style: TextStyle(fontSize: 13, height: 1.5, color: inkFaint),
          ),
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
      ),
    );
  }

  Future<void> _sendMessage({String? text}) async {
    final content = (text ?? _inputController.text).trim();
    final sessionId = _sessionId;
    if (content.isEmpty || sessionId == null || _isReplying) return;

    _inputController.clear();
    setState(() {
      _messages.add(_local(sessionId, OwnerChatSender.owner, content));
      _isReplying = true;
    });
    _scrollToBottom();

    try {
      final reply = await _api!.ask(sessionId, content);
      if (!mounted) return;
      setState(() {
        _messages.add(_local(sessionId, OwnerChatSender.agent, reply));
        _isReplying = false;
      });
    } on ApiException catch (e) {
      if (!mounted) return;
      setState(() {
        _messages.add(_local(sessionId, OwnerChatSender.agent, e.message));
        _isReplying = false;
      });
    } on ApiConnectionException catch (e) {
      if (!mounted) return;
      setState(() {
        _messages.add(_local(sessionId, OwnerChatSender.agent, e.message));
        _isReplying = false;
      });
    }
    _scrollToBottom();
  }

  /// A locally-rendered bubble. The authoritative copy is persisted
  /// server-side; this only avoids a refetch round trip per turn.
  static OwnerChatMessage _local(
    String sessionId,
    OwnerChatSender sender,
    String content,
  ) =>
      OwnerChatMessage(
        id: 'local-${DateTime.now().microsecondsSinceEpoch}',
        sessionId: sessionId,
        sender: sender,
        content: content,
        createdAt: DateTime.now(),
      );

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
  });

  final OwnerChatMessage message;
  final Color surface;
  final Color line;
  final Color ink;

  @override
  Widget build(BuildContext context) {
    final isOwner = message.sender == OwnerChatSender.owner;
    return Align(
      alignment: isOwner ? Alignment.centerRight : Alignment.centerLeft,
      child: ConstrainedBox(
        constraints:
            BoxConstraints(maxWidth: MediaQuery.of(context).size.width * 0.78),
        child: Container(
          padding: const EdgeInsets.symmetric(horizontal: 15, vertical: 12),
          decoration: BoxDecoration(
            color: isOwner ? ColorConstant.accent : surface,
            border: isOwner ? null : Border.all(color: line),
            borderRadius: BorderRadius.only(
              topLeft: const Radius.circular(18),
              topRight: const Radius.circular(18),
              bottomLeft: Radius.circular(isOwner ? 18 : 4),
              bottomRight: Radius.circular(isOwner ? 4 : 18),
            ),
          ),
          child: Text(
            message.content,
            style: TextStyle(
              fontSize: 14,
              height: 1.5,
              color: isOwner ? Colors.white : ink,
            ),
          ),
        ),
      ),
    );
  }
}

class _SuggestionChip extends StatelessWidget {
  const _SuggestionChip({
    required this.label,
    required this.surface,
    required this.line,
    required this.textColor,
    this.onTap,
  });

  final String label;
  final Color surface;
  final Color line;
  final Color textColor;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    return InkWell(
      borderRadius: BorderRadius.circular(100),
      onTap: onTap,
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 13, vertical: 7),
        decoration: BoxDecoration(
          color: surface,
          border: Border.all(color: line),
          borderRadius: BorderRadius.circular(100),
        ),
        child: Text(
          label,
          style: TextStyle(
              fontSize: 12.5, fontWeight: FontWeight.w600, color: textColor),
        ),
      ),
    );
  }
}
