import 'package:flutter/material.dart';
import 'package:mr_sales/chat_screen.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/components/custom_appbar.dart';
import 'package:mr_sales/extensions/context_extension.dart';

/// Help & Support screen, reached from Settings. Two options: open the AI
/// chat assistant, or see the support email — Mr.Sales has no ticketing
/// system yet, so "Contact us" is a plain, non-actionable text row.
class HelpSupportScreen extends StatelessWidget {
  const HelpSupportScreen({super.key});

  static const _supportEmail = 'support@mrsales.com';

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final surface = isDark ? ColorConstant.bgDark2 : ColorConstant.surface;
    final line = isDark ? ColorConstant.bgDark2 : ColorConstant.line;
    final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;
    final inkFaint = isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

    return Scaffold(
      appBar: const CustomAppBar(title: 'Help & support'),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.fromLTRB(20, 12, 20, 24),
          children: [
            InkWell(
              borderRadius: BorderRadius.circular(16),
              onTap: () => Navigator.push(
                context,
                MaterialPageRoute(builder: (_) => const ChatScreen()),
              ),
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
                      child: Text('Chat with our AI',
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
                        Text('Contact us', style: TextStyle(fontSize: 14, fontWeight: FontWeight.w600, color: ink)),
                        const SizedBox(height: 2),
                        Text('Email us at: $_supportEmail',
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
