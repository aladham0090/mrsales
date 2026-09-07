import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/chat_screen.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/components/custom_appbar.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/l10n/app_strings.dart';
import 'package:mr_sales/state/auth_state.dart';
import 'package:mr_sales/store/store_assistant_screen.dart';

/// Help & Support screen, reached from Settings. Two options: open the AI
/// chat assistant, or see the support email — Mr.Sales has no ticketing
/// system yet, so "Contact us" is a plain, non-actionable text row.
///
/// Settings is shared by both the customer and store shells, so "Chat with
/// our AI" routes to whichever assistant matches the signed-in identity:
/// the store owner assistant ([StoreAssistantScreen], `/owner-chat`) for a
/// store user, the customer [ChatScreen] otherwise.
class HelpSupportScreen extends StatelessWidget {
  const HelpSupportScreen({super.key});

  static const _supportEmail = 'support@mrsales.com';

  void _openChat(BuildContext context) {
    final isStore = context.read<AuthState>().status == AuthStatus.store;
    Navigator.push(
      context,
      MaterialPageRoute(
        builder: (_) => isStore ? const StoreAssistantScreen() : const ChatScreen(),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final surface = isDark ? ColorConstant.bgDark2 : ColorConstant.surface;
    final line = isDark ? ColorConstant.bgDark2 : ColorConstant.line;
    final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;
    final inkFaint = isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

    return Scaffold(
      appBar: CustomAppBar(title: context.tr('help.title')),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.fromLTRB(20, 12, 20, 24),
          children: [
            InkWell(
              borderRadius: BorderRadius.circular(16),
              onTap: () => _openChat(context),
              child: Container(
                padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
                decoration: BoxDecoration(
                  color: surface,
                  border: Border.all(color: line),
                  borderRadius: BorderRadius.circular(16),
                ),
                child: Row(
                  children: [
                    Icon(Icons.auto_awesome_outlined, size: 19, color: ink),
                    const SizedBox(width: 13),
                    Expanded(
                      child: Text(context.tr('help.chatWithAi'),
                          style: TextStyle(fontSize: 14, fontWeight: FontWeight.w600, color: ink)),
                    ),
                    Icon(Icons.chevron_right_rounded, size: 18, color: ink.withValues(alpha: 0.4)),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 10),
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
              decoration: BoxDecoration(
                color: surface,
                border: Border.all(color: line),
                borderRadius: BorderRadius.circular(16),
              ),
              child: Row(
                children: [
                  Icon(Icons.mail_outline_rounded, size: 19, color: ink),
                  const SizedBox(width: 13),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(context.tr('help.contactUs'),
                            style: TextStyle(fontSize: 14, fontWeight: FontWeight.w600, color: ink)),
                        const SizedBox(height: 2),
                        Text('${context.tr('help.emailUsAt')}$_supportEmail',
                            style: TextStyle(fontSize: 12.5, color: inkFaint)),
                      ],
                    ),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
