import 'dart:math' as math;

import 'package:flutter/material.dart';

import 'common_widgets.dart';

const List<Color> _chartPalette = <Color>[
  Color(0xFF10B981),
  Color(0xFF38BDF8),
  Color(0xFFF59E0B),
  Color(0xFFEF4444),
  Color(0xFFA855F7),
  Color(0xFFEC4899),
  Color(0xFF14B8A6),
];

class CategoryDonutChart extends StatelessWidget {
  final List<dynamic> categories;
  final String title;

  const CategoryDonutChart({
    super.key,
    required this.categories,
    this.title = 'Distribuição de Gastos por Categoria',
  });

  @override
  Widget build(BuildContext context) {
    final items = categories
        .map((e) => Map<String, dynamic>.from(e as Map))
        .where((c) => ((c['spent'] as num?)?.toDouble() ?? 0.0) > 0)
        .take(6)
        .toList();

    final total = items.fold<double>(
      0.0,
      (acc, c) => acc + ((c['spent'] as num?)?.toDouble() ?? 0.0),
    );

    return Card(
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(title, style: const TextStyle(fontSize: 14.5, fontWeight: FontWeight.w600)),
            const SizedBox(height: 12),
            if (items.isEmpty || total <= 0)
              Text(
                'Sem despesas pagas registradas neste período para montar o gráfico.',
                style: TextStyle(fontSize: 12.5, color: Theme.of(context).colorScheme.onSurfaceVariant),
              )
            else
              Row(
                crossAxisAlignment: CrossAxisAlignment.center,
                children: [
                  SizedBox(
                    width: 118,
                    height: 118,
                    child: Stack(
                      alignment: Alignment.center,
                      children: [
                        CustomPaint(
                          size: const Size(118, 118),
                          painter: _DonutPainter(
                            values: items.map((e) => (e['spent'] as num).toDouble()).toList(),
                            colors: _chartPalette,
                          ),
                        ),
                        Column(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Text(
                              'Total',
                              style: TextStyle(
                                fontSize: 10.5,
                                color: Theme.of(context).colorScheme.onSurfaceVariant,
                              ),
                            ),
                            Text(
                              formatBrl(total),
                              style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.bold),
                            ),
                          ],
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(width: 14),
                  Expanded(
                    child: Column(
                      children: List.generate(items.length, (i) {
                        final cat = items[i];
                        final color = _chartPalette[i % _chartPalette.length];
                        final spent = (cat['spent'] as num).toDouble();
                        final share = (cat['share_pct'] as num?)?.toDouble() ??
                            ((spent / total) * 100.0);
                        return Padding(
                          padding: const EdgeInsets.only(bottom: 6),
                          child: Row(
                            children: [
                              Container(
                                width: 10,
                                height: 10,
                                decoration: BoxDecoration(color: color, shape: BoxShape.circle),
                              ),
                              const SizedBox(width: 6),
                              Expanded(
                                child: Text(
                                  cat['category'].toString(),
                                  maxLines: 1,
                                  overflow: TextOverflow.ellipsis,
                                  style: const TextStyle(fontSize: 12),
                                ),
                              ),
                              Text(
                                '${share.toStringAsFixed(0)}%',
                                style: TextStyle(
                                  fontSize: 11.5,
                                  fontWeight: FontWeight.w600,
                                  color: Theme.of(context).colorScheme.onSurfaceVariant,
                                ),
                              ),
                              const SizedBox(width: 6),
                              Text(
                                formatBrl(spent),
                                style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.bold),
                              ),
                            ],
                          ),
                        );
                      }),
                    ),
                  ),
                ],
              ),
          ],
        ),
      ),
    );
  }
}

class _DonutPainter extends CustomPainter {
  final List<double> values;
  final List<Color> colors;

  const _DonutPainter({required this.values, required this.colors});

  @override
  void paint(Canvas canvas, Size size) {
    final total = values.fold<double>(0.0, (a, b) => a + b);
    if (total <= 0) return;
    final center = Offset(size.width / 2, size.height / 2);
    final radius = math.min(size.width, size.height) / 2 - 10;
    final rect = Rect.fromCircle(center: center, radius: radius);

    double startAngle = -math.pi / 2;
    for (int i = 0; i < values.length; i++) {
      final sweep = (values[i] / total) * math.pi * 2;
      final paint = Paint()
        ..style = PaintingStyle.stroke
        ..strokeWidth = 18
        ..strokeCap = StrokeCap.butt
        ..color = colors[i % colors.length];
      canvas.drawArc(rect, startAngle, math.max(0.03, sweep - 0.03), false, paint);
      startAngle += sweep;
    }
  }

  @override
  bool shouldRepaint(covariant _DonutPainter oldDelegate) => oldDelegate.values != values;
}

class CashflowSixMonthChart extends StatelessWidget {
  final List<dynamic> monthlyTrend;

  const CashflowSixMonthChart({super.key, required this.monthlyTrend});

  @override
  Widget build(BuildContext context) {
    final items = monthlyTrend.map((e) => Map<String, dynamic>.from(e as Map)).toList();
    double maxVal = 1.0;
    for (final m in items) {
      maxVal = math.max(maxVal, (m['income'] as num?)?.toDouble() ?? 0.0);
      maxVal = math.max(
        maxVal,
        ((m['expense'] as num?)?.toDouble() ?? 0.0) +
            ((m['estimated'] as num?)?.toDouble() ?? 0.0),
      );
    }

    return Card(
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text('Fluxo dos Últimos 6 Meses', style: TextStyle(fontSize: 14.5, fontWeight: FontWeight.w600)),
            const SizedBox(height: 6),
            Wrap(
              spacing: 12,
              children: const [
                _LegendDot(color: Color(0xFF10B981), label: 'Receitas'),
                _LegendDot(color: Color(0xFFEF4444), label: 'Despesas'),
                _LegendDot(color: Color(0xFFF59E0B), label: 'Estimado'),
              ],
            ),
            const SizedBox(height: 12),
            if (items.isEmpty)
              const Text('Sem dados suficientes para exibir o histórico de 6 meses.', style: TextStyle(fontSize: 12.5))
            else
              SizedBox(
                height: 122,
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.end,
                  children: items.map((m) {
                    final inc = (m['income'] as num?)?.toDouble() ?? 0.0;
                    final exp = (m['expense'] as num?)?.toDouble() ?? 0.0;
                    final est = (m['estimated'] as num?)?.toDouble() ?? 0.0;
                    final incH = inc > 0 ? ((inc / maxVal) * 76).clamp(4.0, 76.0) : 3.0;
                    final expH = exp > 0 ? ((exp / maxVal) * 76).clamp(4.0, 76.0) : 3.0;
                    final estH = est > 0 ? ((est / maxVal) * 76).clamp(3.0, 40.0) : 0.0;
                    return Expanded(
                      child: Column(
                        mainAxisAlignment: MainAxisAlignment.end,
                        children: [
                          Row(
                            mainAxisAlignment: MainAxisAlignment.center,
                            crossAxisAlignment: CrossAxisAlignment.end,
                            children: [
                              Container(
                                width: 8,
                                height: incH,
                                decoration: BoxDecoration(
                                  color: const Color(0xFF10B981),
                                  borderRadius: BorderRadius.circular(3),
                                ),
                              ),
                              const SizedBox(width: 3),
                              Column(
                                mainAxisAlignment: MainAxisAlignment.end,
                                children: [
                                  if (estH > 0)
                                    Container(
                                      width: 8,
                                      height: estH,
                                      margin: const EdgeInsets.only(bottom: 1),
                                      decoration: BoxDecoration(
                                        color: const Color(0xFFF59E0B),
                                        borderRadius: BorderRadius.circular(3),
                                      ),
                                    ),
                                  Container(
                                    width: 8,
                                    height: expH,
                                    decoration: BoxDecoration(
                                      color: const Color(0xFFEF4444),
                                      borderRadius: BorderRadius.circular(3),
                                    ),
                                  ),
                                ],
                              ),
                            ],
                          ),
                          const SizedBox(height: 6),
                          Text((m['label'] ?? '').toString(), style: const TextStyle(fontSize: 11)),
                        ],
                      ),
                    );
                  }).toList(),
                ),
              ),
          ],
        ),
      ),
    );
  }
}

class MonthlyBurnLineChart extends StatelessWidget {
  final List<dynamic> dailyCumulative;

  const MonthlyBurnLineChart({super.key, required this.dailyCumulative});

  @override
  Widget build(BuildContext context) {
    final pts = dailyCumulative.map((e) => Map<String, dynamic>.from(e as Map)).toList();
    final actual = pts.map((p) => (p['cumulative_expense'] as num?)?.toDouble() ?? 0.0).toList();
    final ideal = pts.map((p) => (p['ideal_pace'] as num?)?.toDouble() ?? 0.0).toList();
    final latestActual = actual.isNotEmpty ? actual.last : 0.0;
    final latestIdeal = ideal.isNotEmpty ? ideal.last : 0.0;

    return Card(
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text('Ritmo Acumulado de Gastos no Mês', style: TextStyle(fontSize: 14.5, fontWeight: FontWeight.w600)),
            const SizedBox(height: 6),
            Wrap(
              spacing: 12,
              children: const [
                _LegendDot(color: Color(0xFF38BDF8), label: 'Gasto Real Acumulado'),
                _LegendDot(color: Color(0xFF94A3B8), label: 'Ritmo Ideal (Orçamento)'),
              ],
            ),
            const SizedBox(height: 10),
            if (pts.isEmpty)
              const Text('Sem dados acumulados no mês ainda.', style: TextStyle(fontSize: 12.5))
            else ...[
              SizedBox(
                height: 110,
                width: double.infinity,
                child: CustomPaint(
                  painter: _BurnLinePainter(actual: actual, ideal: ideal),
                ),
              ),
              const SizedBox(height: 6),
              Text(
                latestIdeal > 0
                    ? 'Até hoje: ${formatBrl(latestActual)} vs ritmo previsto de ${formatBrl(latestIdeal)}'
                    : 'Acumulado até hoje no mês: ${formatBrl(latestActual)}',
                style: TextStyle(fontSize: 11.5, color: Theme.of(context).colorScheme.onSurfaceVariant),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

class _BurnLinePainter extends CustomPainter {
  final List<double> actual;
  final List<double> ideal;

  const _BurnLinePainter({required this.actual, required this.ideal});

  @override
  void paint(Canvas canvas, Size size) {
    if (actual.isEmpty) return;
    double maxVal = 1.0;
    for (final v in actual) {
      maxVal = math.max(maxVal, v);
    }
    for (final v in ideal) {
      maxVal = math.max(maxVal, v);
    }

    final gridPaint = Paint()
      ..color = const Color(0xFF475569).withAlpha(65)
      ..strokeWidth = 1;
    for (final frac in const [0.25, 0.5, 0.75, 1.0]) {
      final y = size.height * (1 - frac);
      canvas.drawLine(Offset(0, y), Offset(size.width, y), gridPaint);
    }

    final n = actual.length;
    double xAt(int i) => n <= 1 ? size.width / 2 : (i / (n - 1)) * size.width;
    double yAt(double val) => size.height - ((val / maxVal) * (size.height - 8)) - 4;

    if (ideal.any((v) => v > 0)) {
      final idealPath = Path();
      for (int i = 0; i < ideal.length; i++) {
        final pt = Offset(xAt(i), yAt(ideal[i]));
        if (i == 0) {
          idealPath.moveTo(pt.dx, pt.dy);
        } else {
          idealPath.lineTo(pt.dx, pt.dy);
        }
      }
      canvas.drawPath(
        idealPath,
        Paint()
          ..style = PaintingStyle.stroke
          ..strokeWidth = 1.8
          ..color = const Color(0xFF94A3B8).withAlpha(180),
      );
    }

    final actualPath = Path();
    final fillPath = Path();
    for (int i = 0; i < n; i++) {
      final pt = Offset(xAt(i), yAt(actual[i]));
      if (i == 0) {
        actualPath.moveTo(pt.dx, pt.dy);
        fillPath.moveTo(pt.dx, size.height);
        fillPath.lineTo(pt.dx, pt.dy);
      } else {
        actualPath.lineTo(pt.dx, pt.dy);
        fillPath.lineTo(pt.dx, pt.dy);
      }
    }
    fillPath.lineTo(xAt(n - 1), size.height);
    fillPath.close();

    canvas.drawPath(
      fillPath,
      Paint()..color = const Color(0xFF38BDF8).withAlpha(42),
    );
    canvas.drawPath(
      actualPath,
      Paint()
        ..style = PaintingStyle.stroke
        ..strokeWidth = 2.5
        ..color = const Color(0xFF38BDF8),
    );
    canvas.drawCircle(
      Offset(xAt(n - 1), yAt(actual.last)),
      3.5,
      Paint()..color = const Color(0xFF38BDF8),
    );
  }

  @override
  bool shouldRepaint(covariant _BurnLinePainter oldDelegate) =>
      oldDelegate.actual != actual || oldDelegate.ideal != ideal;
}

class CommitmentGaugeBar extends StatelessWidget {
  final Map<String, dynamic> commitment;

  const CommitmentGaugeBar({super.key, required this.commitment});

  @override
  Widget build(BuildContext context) {
    final income = (commitment['income'] as num?)?.toDouble() ?? 0.0;
    final paid = (commitment['paid_expense'] as num?)?.toDouble() ?? 0.0;
    final pendingConf = (commitment['pending_confirmed'] as num?)?.toDouble() ?? 0.0;
    final est = (commitment['estimated_pending'] as num?)?.toDouble() ?? 0.0;
    final projected = (commitment['projected_balance'] as num?)?.toDouble() ?? 0.0;

    final totalOut = paid + pendingConf + est;
    final denom = math.max(income, totalOut);
    final flexPaid = denom > 0 ? ((paid / denom) * 100).round().clamp(0, 100) : 0;
    final flexPend = denom > 0 ? ((pendingConf / denom) * 100).round().clamp(0, 100) : 0;
    final flexEst = denom > 0 ? ((est / denom) * 100).round().clamp(0, 100) : 0;
    final flexFree = math.max(0, 100 - flexPaid - flexPend - flexEst);

    return Card(
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                const Text('Comprometimento & Previsão', style: TextStyle(fontSize: 14.5, fontWeight: FontWeight.w600)),
                TagBadge(
                  text: 'Previsto: ${formatBrl(projected)}',
                  color: projected < 0
                      ? const Color(0xFFEF4444)
                      : (est > 0 ? const Color(0xFFF59E0B) : const Color(0xFF10B981)),
                ),
              ],
            ),
            const SizedBox(height: 10),
            ClipRRect(
              borderRadius: BorderRadius.circular(8),
              child: SizedBox(
                height: 12,
                child: Row(
                  children: [
                    if (flexPaid > 0)
                      Expanded(flex: flexPaid, child: Container(color: const Color(0xFFEF4444))),
                    if (flexPend > 0)
                      Expanded(flex: flexPend, child: Container(color: const Color(0xFF38BDF8))),
                    if (flexEst > 0)
                      Expanded(flex: flexEst, child: Container(color: const Color(0xFFF59E0B))),
                    if (flexFree > 0 || (flexPaid + flexPend + flexEst) == 0)
                      Expanded(
                        flex: math.max(1, flexFree),
                        child: Container(color: const Color(0xFF10B981).withAlpha(65)),
                      ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 10),
            Wrap(
              spacing: 12,
              runSpacing: 4,
              children: [
                _LegendDot(color: const Color(0xFFEF4444), label: 'Pago: ${formatBrl(paid)}'),
                _LegendDot(color: const Color(0xFF38BDF8), label: 'Pendente: ${formatBrl(pendingConf)}'),
                _LegendDot(color: const Color(0xFFF59E0B), label: 'Estimado: ${formatBrl(est)}'),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

class _LegendDot extends StatelessWidget {
  final Color color;
  final String label;

  const _LegendDot({required this.color, required this.label});

  @override
  Widget build(BuildContext context) {
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Container(width: 9, height: 9, decoration: BoxDecoration(color: color, shape: BoxShape.circle)),
        const SizedBox(width: 5),
        Text(label, style: const TextStyle(fontSize: 11.5)),
      ],
    );
  }
}
