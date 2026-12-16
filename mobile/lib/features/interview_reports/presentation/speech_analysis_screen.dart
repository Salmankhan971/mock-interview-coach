import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../interview_setup/data/interview_session_provider.dart';

class SpeechAnalysisScreen extends ConsumerWidget {
  const SpeechAnalysisScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final report = ref.watch(activeInterviewProvider).latestReport ?? {};
    final qReports = List<Map<String, dynamic>>.from(
      ((report['question_reports'] as List?) ?? []).map((e) => Map<String, dynamic>.from(e as Map)),
    );

    return Scaffold(
      appBar: AppBar(title: const Text('Speech & Communication Analysis')),
      body: ListView.builder(
        padding: const EdgeInsets.all(16),
        itemCount: qReports.length,
        itemBuilder: (context, index) {
          final qr = qReports[index];
          final sm = qr['speech_metrics'] as Map?;
          return Card(
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('Q${index + 1}: ${qr['question_text']}', style: Theme.of(context).textTheme.titleSmall),
                  const SizedBox(height: 6),
                  if (sm == null)
                    const Text('No audio timing metrics recorded (text-only or skipped).')
                  else ...[
                    Text('Pace: ${sm['words_per_minute']} WPM | Words: ${sm['word_count']}'),
                    Text('Speaking Duration: ${sm['speaking_duration_seconds']}s | Long Pauses: ${sm['long_pause_count']}'),
                    Text('Filler Words: ${sm['total_filler_words']} (${sm['filler_counts']})'),
                    if ((sm['suggestions'] as List?)?.isNotEmpty == true)
                      Text('Notes: ${(sm['suggestions'] as List).join(' ')}'),
                  ],
                ],
              ),
            ),
          );
        },
      ),
    );
  }
}
