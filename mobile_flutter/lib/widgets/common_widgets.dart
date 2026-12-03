import 'package:flutter/material.dart';

String formatBrl(num? value) {
  final val = (value ?? 0).toDouble();
  final neg = val < 0;
  final fixed = val.abs().toStringAsFixed(2);
  final parts = fixed.split('.');
  final intPart = parts[0];
  final decPart = parts[1];
  final buffer = StringBuffer();
  for (int i = 0; i < intPart.length; i++) {
    final posFromRight = intPart.length - i;
    buffer.write(intPart[i]);
    if (posFromRight > 1 && posFromRight % 3 == 1) {
      buffer.write('.');
    }
  }
  return '${neg ? "-" : ""}R\$ $buffer,$decPart';
}

String formatBrDate(String? iso) {
  if (iso == null || iso.trim().isEmpty) return '-';
  final clean = iso.trim().split('T').first;
  final parts = clean.split('-');
  if (parts.length == 3) {
    return '${parts[2]}/${parts[1]}/${parts[0]}';
  }
  return clean;
}

Color urgencyColor(String urgency) {
  switch (urgency.toLowerCase()) {
    case 'alta':
      return const Color(0xFFEF4444);
    case 'media':
      return const Color(0xFFF59E0B);
    default:
      return const Color(0xFF10B981);
  }
}

Color scoreColor(int score) {
  if (score >= 80) return const Color(0xFF10B981);
  if (score >= 60) return const Color(0xFF38BDF8);
  if (score >= 40) return const Color(0xFFF59E0B);
  return const Color(0xFFEF4444);
}

class TagBadge extends StatelessWidget {
  final String text;
  final Color color;

  const TagBadge({super.key, required this.text, required this.color});

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
      decoration: BoxDecoration(
        color: color.withAlpha(36),
        borderRadius: BorderRadius.circular(999),
        border: Border.all(color: color.withAlpha(110)),
      ),
      child: Text(
        text,
        style: TextStyle(
          color: color,
          fontSize: 11,
          fontWeight: FontWeight.w600,
        ),
      ),
    );
  }
}

class EmptyStateCard extends StatelessWidget {
  final IconData icon;
  final String title;
  final String subtitle;

  const EmptyStateCard({
    super.key,
    required this.icon,
    required this.title,
    required this.subtitle,
  });

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(icon, size: 40, color: scheme.primary),
            const SizedBox(height: 12),
            Text(
              title,
              textAlign: TextAlign.center,
              style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w600),
            ),
            const SizedBox(height: 6),
            Text(
              subtitle,
              textAlign: TextAlign.center,
              style: TextStyle(color: scheme.onSurfaceVariant, fontSize: 13),
            ),
          ],
        ),
      ),
    );
  }
}

String formatLatencyLabel(int ms) {
  if (ms <= 0) return '';
  if (ms < 1000) return '${ms}ms';
  return '${(ms / 1000).toStringAsFixed(1)}s';
}

void showSnack(BuildContext context, String msg, {bool isError = false}) {
  if (!context.mounted) return;
  ScaffoldMessenger.of(context).showSnackBar(
    SnackBar(
      content: Text(msg),
      backgroundColor: isError ? const Color(0xFFB91C1C) : null,
      behavior: SnackBarBehavior.floating,
    ),
  );
}
