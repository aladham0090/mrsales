import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/l10n/app_strings.dart';

/// Live voice back-and-forth with the assistant, reached from Chat or the
/// voice-entry screen. Full-screen dark mode with a glowing character and a
/// simple animated waveform standing in for a real listening indicator.
class VoiceConversationScreen extends StatefulWidget {
  const VoiceConversationScreen({super.key});

  @override
  State<VoiceConversationScreen> createState() => _VoiceConversationScreenState();
}

class _VoiceConversationScreenState extends State<VoiceConversationScreen>
    with TickerProviderStateMixin {
  late final AnimationController _idleController;
  late final AnimationController _waveController;

  @override
  void initState() {
    super.initState();
    _idleController = AnimationController(vsync: this, duration: const Duration(milliseconds: 3600))
      ..repeat();
    _waveController = AnimationController(vsync: this, duration: const Duration(milliseconds: 1000))
      ..repeat();
  }

  @override
  void dispose() {
    _idleController.dispose();
    _waveController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: ColorConstant.bgDark,
      body: DecoratedBox(
        decoration: const BoxDecoration(
          gradient: LinearGradient(
            begin: Alignment.topCenter,
            end: Alignment.bottomCenter,
            colors: [ColorConstant.bgDark, ColorConstant.bgDark2],
          ),
        ),
        child: SafeArea(
          child: Column(
            children: [
              Padding(
                padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 8),
                child: Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    InkWell(
                      borderRadius: BorderRadius.circular(20),
                      onTap: () => Navigator.pop(context),
                      child: const Icon(Icons.close_rounded, size: 22, color: ColorConstant.inkOnDarkSoft),
                    ),
                    const Text(
                      '00:24',
                      style: TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600, color: ColorConstant.inkOnDarkSoft),
                    ),
                    const SizedBox(width: 22),
                  ],
                ),
              ),
              Expanded(
                child: Column(
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: [
                    AnimatedBuilder(
                      animation: _idleController,
                      builder: (context, child) {
                        final t = math.sin(_idleController.value * 2 * math.pi);
                        return Transform.translate(
                          offset: Offset(0, t * 8),
                          child: child,
                        );
                      },
                      child: _GlowingOrb(controller: _idleController),
                    ),
                    const SizedBox(height: 36),
                    Text(
                      context.tr('voice.listening'),
                      style: const TextStyle(
                        fontSize: 19,
                        fontWeight: FontWeight.w500,
                        color: ColorConstant.inkOnDark,
                      ),
                    ),
                    const SizedBox(height: 8),
                    const Padding(
                      padding: EdgeInsets.symmetric(horizontal: 48),
                      child: Text(
                        '"Find me a store nearby that sells electronics"',
                        textAlign: TextAlign.center,
                        style: TextStyle(fontSize: 13, height: 1.5, color: ColorConstant.inkOnDarkSoft),
                      ),
                    ),
                    const SizedBox(height: 32),
                    _Waveform(controller: _waveController),
                  ],
                ),
              ),
              Padding(
                padding: const EdgeInsets.only(bottom: 40),
                child: Row(
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: [
                    _RoundButton(icon: Icons.keyboard_alt_outlined, onTap: () => Navigator.pop(context)),
                    const SizedBox(width: 28),
                    _RoundButton(
                      icon: Icons.mic_none_rounded,
                      size: 72,
                      iconSize: 26,
                      isPrimary: true,
                      onTap: () {},
                    ),
                    const SizedBox(width: 28),
                    _RoundButton(icon: Icons.volume_up_outlined, onTap: () {}),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _GlowingOrb extends StatelessWidget {
  const _GlowingOrb({required this.controller});

  final AnimationController controller;

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: controller,
      builder: (context, child) {
        final glow = 0.5 + 0.4 * (0.5 + 0.5 * math.sin(controller.value * 2 * math.pi));
        return SizedBox(
          width: 180,
          height: 180,
          child: Stack(
            alignment: Alignment.center,
            children: [
              Container(
                width: 180,
                height: 180,
                decoration: BoxDecoration(
                  shape: BoxShape.circle,
                  gradient: RadialGradient(
                    colors: [ColorConstant.accent.withValues(alpha: glow * 0.45), Colors.transparent],
                  ),
                ),
              ),
              Container(
                width: 118,
                height: 118,
                decoration: BoxDecoration(
                  shape: BoxShape.circle,
                  gradient: const LinearGradient(
                    begin: Alignment.topLeft,
                    end: Alignment.bottomRight,
                    colors: [Color(0xff3a3128), Color(0xff17140f)],
                  ),
                  boxShadow: [
                    BoxShadow(color: Colors.black.withValues(alpha: 0.4), blurRadius: 40, offset: const Offset(0, 20)),
                  ],
                ),
                child: Center(
                  child: Container(
                    width: 66,
                    height: 42,
                    decoration: BoxDecoration(
                      color: const Color(0xff1a1611),
                      borderRadius: BorderRadius.circular(22),
                    ),
                    child: Row(
                      mainAxisAlignment: MainAxisAlignment.center,
                      children: [
                        _Eye(),
                        const SizedBox(width: 14),
                        _Eye(),
                      ],
                    ),
                  ),
                ),
              ),
            ],
          ),
        );
      },
    );
  }
}

class _Eye extends StatelessWidget {
  @override
  Widget build(BuildContext context) {
    return Container(
      width: 8,
      height: 12,
      decoration: BoxDecoration(color: ColorConstant.accent, borderRadius: BorderRadius.circular(4)),
    );
  }
}

class _Waveform extends StatelessWidget {
  const _Waveform({required this.controller});

  final AnimationController controller;

  static const _delays = [0.0, 0.1, 0.2, 0.3, 0.15, 0.25, 0.05];

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      height: 28,
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          for (final delay in _delays) ...[
            AnimatedBuilder(
              animation: controller,
              builder: (context, child) {
                final t = (controller.value + delay) % 1.0;
                final h = 0.3 + 0.7 * (0.5 + 0.5 * math.sin(t * 2 * math.pi));
                return Container(
                  width: 3,
                  height: 28 * h,
                  decoration: BoxDecoration(color: ColorConstant.accent, borderRadius: BorderRadius.circular(2)),
                );
              },
            ),
            const SizedBox(width: 4),
          ],
        ],
      ),
    );
  }
}

class _RoundButton extends StatelessWidget {
  const _RoundButton({
    required this.icon,
    required this.onTap,
    this.size = 52,
    this.iconSize = 20,
    this.isPrimary = false,
  });

  final IconData icon;
  final VoidCallback onTap;
  final double size;
  final double iconSize;
  final bool isPrimary;

  @override
  Widget build(BuildContext context) {
    return InkWell(
      borderRadius: BorderRadius.circular(size / 2),
      onTap: onTap,
      child: Container(
        width: size,
        height: size,
        decoration: BoxDecoration(
          shape: BoxShape.circle,
          gradient: isPrimary
              ? const LinearGradient(colors: [ColorConstant.accent, ColorConstant.accentDark])
              : null,
          color: isPrimary ? null : const Color(0xff342c22),
          boxShadow: isPrimary
              ? [BoxShadow(color: ColorConstant.accent.withValues(alpha: 0.4), blurRadius: 24, offset: const Offset(0, 10))]
              : null,
        ),
        child: Icon(icon, size: iconSize, color: isPrimary ? Colors.white : ColorConstant.inkOnDarkSoft),
      ),
    );
  }
}
