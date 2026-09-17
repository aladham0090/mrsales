import 'package:flutter/material.dart';
import 'package:mr_sales/components/colors.dart';

/// Small hand-rolled bar chart for report KPI breakdowns (top products,
/// expense categories, supplier spend, ...) - the same no-dependency
/// CustomPainter approach as [RevenueChart] in `revenue_chart.dart`, just
/// generalised to any labeled value list instead of a fixed revenue series.
class LabeledBarChart extends StatelessWidget {
  const LabeledBarChart({
    super.key,
    required this.values,
    required this.labels,
    this.valueSuffix = '',
    this.height = 150,
  });

  final List<double> values;
  final List<String> labels;
  final String valueSuffix;
  final double height;

  @override
  Widget build(BuildContext context) {
    if (values.isEmpty) return const SizedBox.shrink();
    final maxValue = values.fold<double>(0, (a, b) => a > b ? a : b);
    return SizedBox(
      height: height,
      child: CustomPaint(
        size: Size.infinite,
        painter: _LabeledBarChartPainter(
          values: values,
          labels: labels,
          maxValue: maxValue <= 0 ? 1 : maxValue,
          valueSuffix: valueSuffix,
          barColor: ColorConstant.accent,
          axisColor: ColorConstant.line,
          labelColor: ColorConstant.inkFaint,
        ),
      ),
    );
  }
}

class _LabeledBarChartPainter extends CustomPainter {
  _LabeledBarChartPainter({
    required this.values,
    required this.labels,
    required this.maxValue,
    required this.valueSuffix,
    required this.barColor,
    required this.axisColor,
    required this.labelColor,
  });

  final List<double> values;
  final List<String> labels;
  final double maxValue;
  final String valueSuffix;
  final Color barColor;
  final Color axisColor;
  final Color labelColor;

  @override
  void paint(Canvas canvas, Size size) {
    const labelBand = 18.0;
    final chartHeight = size.height - labelBand;
    final axisPaint = Paint()
      ..color = axisColor
      ..strokeWidth = 1;
    canvas.drawLine(
      Offset(0, chartHeight),
      Offset(size.width, chartHeight),
      axisPaint,
    );
    if (values.isEmpty) return;

    final barWidth = size.width / values.length;
    final barPaint = Paint()..color = barColor;
    final emptyPaint = Paint()..color = barColor.withValues(alpha: 0.12);

    for (var i = 0; i < values.length; i++) {
      final value = values[i];
      final ratio = value / maxValue;
      final barHeight = ratio * (chartHeight - 4);
      final left = i * barWidth + barWidth * 0.18;
      final right = (i + 1) * barWidth - barWidth * 0.18;
      final top = chartHeight - barHeight;

      final rect = RRect.fromRectAndRadius(
        Rect.fromLTRB(left, top, right, chartHeight),
        const Radius.circular(3),
      );
      canvas.drawRRect(rect, value > 0 ? barPaint : emptyPaint);

      if (i < labels.length) {
        final tp = TextPainter(
          text: TextSpan(
            text: labels[i],
            style: TextStyle(fontSize: 9.5, color: labelColor),
          ),
          textDirection: TextDirection.ltr,
          maxLines: 1,
          ellipsis: '…',
        )..layout(maxWidth: barWidth);
        tp.paint(
          canvas,
          Offset(i * barWidth + (barWidth - tp.width) / 2, chartHeight + 3),
        );
      }
    }
  }

  @override
  bool shouldRepaint(covariant _LabeledBarChartPainter oldDelegate) {
    return oldDelegate.values != values || oldDelegate.maxValue != maxValue;
  }
}
