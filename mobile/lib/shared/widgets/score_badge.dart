import 'package:flutter/material.dart';

class ScoreCardTile extends StatelessWidget {
  const ScoreCardTile({
    super.key,
    required this.label,
    required this.score,
    this.subtitle,
  });

  final String label;
  final double? score;
  final String? subtitle;

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    final display = score != null ? '${score!.toStringAsFixed(1)}%' : 'Not Assessed';
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(label, style: Theme.of(context).textTheme.labelLarge),
            const SizedBox(height: 6),
            Text(
              display,
              style: Theme.of(context).textTheme.headlineSmall?.copyWith(
                    color: score != null ? cs.primary : cs.onSurfaceVariant,
                    fontWeight: FontWeight.bold,
                  ),
            ),
            if (subtitle != null) ...[
              const SizedBox(height: 4),
              Text(subtitle!, style: Theme.of(context).textTheme.bodySmall),
            ],
          ],
        ),
      ),
    );
  }
}
