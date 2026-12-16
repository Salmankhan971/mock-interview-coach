import 'package:flutter/material.dart';

class BilingualTranscriptWidget extends StatelessWidget {
  const BilingualTranscriptWidget({
    super.key,
    required this.originalTranscript,
    required this.primaryLanguage,
    this.technicalTerms = const [],
  });

  final String originalTranscript;
  final String primaryLanguage;
  final List<String> technicalTerms;

  @override
  Widget build(BuildContext context) {
    final isRtl = RegExp(r'[\u0600-\u06FF]').hasMatch(originalTranscript);
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                const Icon(Icons.translate, size: 18),
                const SizedBox(width: 8),
                Text(
                  'Detected Mode: $primaryLanguage',
                  style: Theme.of(context).textTheme.labelMedium,
                ),
              ],
            ),
            const SizedBox(height: 8),
            Directionality(
              textDirection: isRtl ? TextDirection.rtl : TextDirection.ltr,
              child: Text(
                originalTranscript.isEmpty ? '(No speech transcribed yet)' : originalTranscript,
                style: Theme.of(context).textTheme.bodyMedium,
              ),
            ),
            if (technicalTerms.isNotEmpty) ...[
              const SizedBox(height: 10),
              Wrap(
                spacing: 6,
                runSpacing: 6,
                children: technicalTerms
                    .map((t) => Chip(label: Text(t), visualDensity: VisualDensity.compact))
                    .toList(),
              ),
            ],
          ],
        ),
      ),
    );
  }
}
