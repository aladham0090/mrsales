import 'package:flutter/material.dart';
import 'package:mr_sales/api/report_api.dart';
import 'package:mr_sales/components/colors.dart';

/// Hand-rolled daily-revenue bar chart. No charting dependency - the app has
/// no other charts yet, so a small CustomPainter is less overhead than a
/// package with its own theming/versioning surface for one chart.
class RevenueChart extends StatelessWidget {
  const RevenueChart({super.key, required this.points, required this.currency});

  final List<RevenuePoint> points;
  final String currency;

  @override
  Widget build(BuildContext context) {
    if (points.isEmpty) {
      return const SizedBox.shrink();
    }
    final maxRevenue = points.map((p) => p.revenue).fold<double>(0, (a, b) => a > b ? a : b);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          'Peak day: ${maxRevenue.toStringAsFixed(2)} $currency',
          style: TextStyle(fontSize: 11.5, color: ColorConstant.inkFaint, fontWeight: FontWeight.w600),
        ),
        const SizedBox(height: 10),
        SizedBox(
          height: 140,
          child: CustomPaint(
            size: Size.infinite,
            painter: _RevenueChartPainter(
              points: points,
              maxRevenue: maxRevenue <= 0 ? 1 : maxRevenue,
              barColor: ColorConstant.accent,
              axisColor: ColorConstant.line,
            ),
          ),
        ),
      ],
    );
  }
}

class _RevenueChartPainter extends CustomPainter {
  _RevenueChartPainter({
    required this.points,
    required this.maxRevenue,
    required this.barColor,
    required this.axisColor,
  });

  final List<RevenuePoint> points;
  final double maxRevenue;
  final Color barColor;
  final Color axisColor;

  @override
  void paint(Canvas canvas, Size size) {
    final axisPaint = Paint()
      ..color = axisColor
      ..strokeWidth = 1;
    canvas.drawLine(Offset(0, size.height), Offset(size.width, size.height), axisPaint);

    if (points.isEmpty) return;

    final barWidth = size.width / points.length;
    final barPaint = Paint()..color = barColor;
    final emptyPaint = Paint()..color = barColor.withValues(alpha: 0.12);

    for (var i = 0; i < points.length; i++) {
      final point = points[i];
      final ratio = point.revenue / maxRevenue;
      final barHeight = ratio * (size.height - 4);
      final left = i * barWidth + barWidth * 0.2;
      final right = (i + 1) * barWidth - barWidth * 0.2;
      final top = size.height - barHeight;

      final rect = RRect.fromRectAndRadius(
        Rect.fromLTRB(left, top, right, size.height),
        const Radius.circular(3),
      );
      canvas.drawRRect(
        rect,
        point.revenue > 0 ? barPaint : emptyPaint,
      );
    }
  }

  @override
  bool shouldRepaint(covariant _RevenueChartPainter oldDelegate) {
    return oldDelegate.points != points || oldDelegate.maxRevenue != maxRevenue;
  }
}
