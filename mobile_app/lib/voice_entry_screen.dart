import 'package:flutter/material.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/l10n/app_strings.dart';
import 'package:mr_sales/theme.dart';
import 'package:mr_sales/voice_conversation_screen.dart';

/// Voice-entry screen, reached by tapping the mic button from Chat/Home.
///
/// A dedicated pre-conversation moment: big mic button, a short prompt, and
/// a few quick-start chips, before dropping into the live
/// [VoiceConversationScreen].
class VoiceEntryScreen extends StatelessWidget {
  const VoiceEntryScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final surface = isDark ? ColorConstant.bgDark2 : ColorConstant.surface;
    final line = isDark ? ColorConstant.bgDark2 : ColorConstant.line;
    final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;
    final inkFaint = isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

    return Scaffold(
      body: SafeArea(
        child: Column(
          children: [
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 8),
              child: Row(
                children: [
                  InkWell(
                    borderRadius: BorderRadius.circular(20),
                    onTap: () => Navigator.pop(context),
                    child: Icon(Icons.arrow_back_ios_new_rounded, size: 18, color: ink),
                  ),
                ],
              ),
            ),
            Expanded(
              child: Padding(
                padding: const EdgeInsets.symmetric(horizontal: 32),
                child: Column(
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: [
                    Text(
                      context.tr('voice.headline'),
                      textAlign: TextAlign.center,
                      style: AppTheme.headlineLarge.copyWith(fontSize: 26, color: ink),
                    ),
                    const SizedBox(height: 10),
                    Text(
                      context.tr('voice.subtitle'),
                      textAlign: TextAlign.center,
                      style: TextStyle(fontSize: 14, height: 1.5, color: inkFaint),
                    ),
                    const SizedBox(height: 56),
                    _MicHero(
                      onTap: () => Navigator.push(
                        context,
                        MaterialPageRoute(builder: (context) => const VoiceConversationScreen()),
                      ),
                    ),
                    const SizedBox(height: 48),
                    Wrap(
                      spacing: 9,
                      runSpacing: 9,
                      alignment: WrapAlignment.center,
                      children: [
                        _Chip(label: context.tr('voice.chipDeal'), surface: surface, line: line, textColor: inkFaint),
                        _Chip(label: context.tr('voice.chipTrack'), surface: surface, line: line, textColor: inkFaint),
                        _Chip(label: context.tr('voice.chipStores'), surface: surface, line: line, textColor: inkFaint),
                      ],
                    ),
                  ],
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _MicHero extends StatefulWidget {
  const _MicHero({required this.onTap});

  final VoidCallback onTap;

  @override
  State<_MicHero> createState() => _MicHeroState();
}

class _MicHeroState extends State<_MicHero> with SingleTickerProviderStateMixin {
  late final AnimationController _controller;

  @override
  void initState() {
    super.initState();
    _controller = AnimationController(vsync: this, duration: const Duration(milliseconds: 2400))
      ..repeat();
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return GestureDetector(
      onTap: widget.onTap,
      child: SizedBox(
        width: 140,
        height: 140,
        child: Stack(
          alignment: Alignment.center,
          children: [
            _PulseRing(controller: _controller, delay: 0.0, scale: 1.35, size: 140),
            _PulseRing(controller: _controller, delay: 0.5, scale: 1.35, size: 112),
            Container(
              width: 96,
              height: 96,
              decoration: BoxDecoration(
                shape: BoxShape.circle,
                gradient: const LinearGradient(
                  begin: Alignment.topLeft,
                  end: Alignment.bottomRight,
                  colors: [ColorConstant.accent, ColorConstant.accentDark],
                ),
                boxShadow: [
                  BoxShadow(
                    color: ColorConstant.accent.withValues(alpha: 0.35),
                    blurRadius: 28,
                    offset: const Offset(0, 12),
                  ),
                ],
              ),
              child: const Icon(Icons.mic_none_rounded, size: 34, color: Colors.white),
            ),
          ],
        ),
      ),
    );
  }
}

class _PulseRing extends StatelessWidget {
  const _PulseRing({
    required this.controller,
    required this.delay,
    required this.scale,
    required this.size,
  });

  final AnimationController controller;
  final double delay;
  final double scale;
  final double size;

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: controller,
      builder: (context, child) {
        final t = (controller.value + delay) % 1.0;
        final ringScale = 0.9 + (scale - 0.9) * t;
        final opacity = (1 - t).clamp(0.0, 1.0) * 0.5;
        return Opacity(
          opacity: opacity,
          child: Transform.scale(
            scale: ringScale,
            child: Container(
              width: size,
              height: size,
              decoration: const BoxDecoration(shape: BoxShape.circle, color: ColorConstant.accent),
            ),
          ),
        );
      },
    );
  }
}

class _Chip extends StatelessWidget {
  const _Chip({required this.label, required this.surface, required this.line, required this.textColor});

  final String label;
  final Color surface;
  final Color line;
  final Color textColor;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 15, vertical: 9),
      decoration: BoxDecoration(
        color: surface,
        border: Border.all(color: line),
        borderRadius: BorderRadius.circular(100),
      ),
      child: Text(label, style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: textColor)),
    );
  }
}
