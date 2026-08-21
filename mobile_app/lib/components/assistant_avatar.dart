import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:mr_sales/components/colors.dart';

/// The Mr.Sales assistant character: a small, legless, rounded "bot" that
/// idles with a gentle sway and reacts with a livelier wobble while the
/// assistant is "replying" - matches the approved design concept's floating
/// 3D-style avatar.
class AssistantAvatar extends StatefulWidget {
  const AssistantAvatar({super.key, this.size = 84, this.isReplying = false});

  final double size;
  final bool isReplying;

  @override
  State<AssistantAvatar> createState() => _AssistantAvatarState();
}

class _AssistantAvatarState extends State<AssistantAvatar>
    with TickerProviderStateMixin {
  late final AnimationController _idleController;
  late final AnimationController _replyController;
  late final AnimationController _blinkController;

  @override
  void initState() {
    super.initState();
    _idleController = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 3600),
    )..repeat();
    _replyController = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 900),
    );
    _blinkController = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 4500),
    )..repeat();

    if (widget.isReplying) _replyController.repeat();
  }

  @override
  void didUpdateWidget(covariant AssistantAvatar oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.isReplying && !_replyController.isAnimating) {
      _replyController.repeat();
    } else if (!widget.isReplying && _replyController.isAnimating) {
      _replyController.stop();
      _replyController.reset();
    }
  }

  @override
  void dispose() {
    _idleController.dispose();
    _replyController.dispose();
    _blinkController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: Listenable.merge([_idleController, _replyController, _blinkController]),
      builder: (context, child) {
        final idle = math.sin(_idleController.value * 2 * math.pi);
        final replyScale = widget.isReplying
            ? 1 + 0.05 * math.sin(_replyController.value * 2 * math.pi)
            : 1.0;
        final replyLift = widget.isReplying
            ? -3 * math.sin(_replyController.value * 2 * math.pi)
            : 0.0;
        final blinkPhase = _blinkController.value;
        final eyeScaleY = blinkPhase > 0.92 && blinkPhase < 0.96 ? 0.15 : 1.0;

        return Transform.translate(
          offset: Offset(0, idle * 5 + replyLift),
          child: Transform.rotate(
            angle: idle * -0.03,
            child: Transform.scale(
              scale: replyScale,
              child: SizedBox(
                width: widget.size,
                height: widget.size,
                child: CustomPaint(
                  painter: _AvatarPainter(eyeScaleY: eyeScaleY),
                ),
              ),
            ),
          ),
        );
      },
    );
  }
}

class _AvatarPainter extends CustomPainter {
  _AvatarPainter({required this.eyeScaleY});

  final double eyeScaleY;

  @override
  void paint(Canvas canvas, Size size) {
    final rect = Offset.zero & size;
    final center = rect.center;

    // soft ambient shadow inside the body
    final glowPaint = Paint()
      ..shader = RadialGradient(
        colors: [ColorConstant.surface2.withValues(alpha: 0.6), Colors.transparent],
      ).createShader(rect.deflate(size.width * 0.06));
    canvas.drawOval(rect.deflate(size.width * 0.06), glowPaint);

    // body: a soft, rounded blob (no legs)
    final bodyRect = rect.deflate(size.width * 0.02);
    final bodyRRect = RRect.fromRectAndCorners(
      bodyRect,
      topLeft: Radius.circular(size.width * 0.42),
      topRight: Radius.circular(size.width * 0.42),
      bottomLeft: Radius.circular(size.width * 0.46),
      bottomRight: Radius.circular(size.width * 0.46),
    );
    final bodyPaint = Paint()
      ..shader = LinearGradient(
        begin: Alignment.topLeft,
        end: Alignment.bottomRight,
        colors: [
          ColorConstant.bg,
          ColorConstant.surface2,
          ColorConstant.inkFaint.withValues(alpha: 0.35),
        ],
      ).createShader(bodyRect);
    canvas.drawShadow(
      Path()..addRRect(bodyRRect),
      ColorConstant.ink.withValues(alpha: 0.25),
      6,
      false,
    );
    canvas.drawRRect(bodyRRect, bodyPaint);

    // face plate
    final faceWidth = size.width * 0.62;
    final faceHeight = size.height * 0.4;
    final faceRect = Rect.fromCenter(center: center, width: faceWidth, height: faceHeight);
    final facePaint = Paint()..color = ColorConstant.ink;
    canvas.drawRRect(
      RRect.fromRectAndRadius(faceRect, Radius.circular(faceHeight * 0.55)),
      facePaint,
    );

    // eyes
    final eyeWidth = faceHeight * 0.16;
    final eyeHeight = faceHeight * 0.32 * eyeScaleY;
    final eyeGap = faceWidth * 0.22;
    final eyePaint = Paint()..color = ColorConstant.accentSoft;
    for (final dx in [-eyeGap, eyeGap]) {
      final eyeRect = Rect.fromCenter(
        center: center + Offset(dx, 0),
        width: eyeWidth,
        height: eyeHeight,
      );
      canvas.drawRRect(
        RRect.fromRectAndRadius(eyeRect, Radius.circular(eyeWidth * 0.5)),
        eyePaint,
      );
    }

    // antenna
    final antennaTop = Offset(center.dx, bodyRect.top - size.height * 0.11);
    final antennaBottom = Offset(center.dx, bodyRect.top + size.height * 0.02);
    canvas.drawLine(
      antennaBottom,
      antennaTop,
      Paint()
        ..color = ColorConstant.inkFaint
        ..strokeWidth = size.width * 0.03
        ..strokeCap = StrokeCap.round,
    );
    canvas.drawCircle(antennaTop, size.width * 0.045, Paint()..color = ColorConstant.accent);
  }

  @override
  bool shouldRepaint(covariant _AvatarPainter oldDelegate) =>
      oldDelegate.eyeScaleY != eyeScaleY;
}
