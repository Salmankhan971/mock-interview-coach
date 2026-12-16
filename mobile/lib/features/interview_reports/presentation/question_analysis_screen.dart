import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../bilingual_transcription/presentation/bilingual_transcript_widget.dart';
import '../../interview_setup/data/interview_session_provider.dart';

class QuestionAnalysisScreen extends ConsumerWidget {
  const QuestionAnalysisScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final report = ref.watch(activeInterviewProvider).latestReport ?? {};
    final qReports = List<Map<String, dynamic>>.from(
      ((report['question_reports'] as List?) ?? []).map((e) => Map<String, dynamic>.from(e as Map)),
    );

    return Scaffold(
      appBar: AppBar(title: const Text('Question-by-Question Analysis')),
      body: ListView.builder(
        padding: const EdgeInsets.all(16),
        itemCount: qReports.length,
        itemBuilder: (context, index) {
          final qr = qReports[index];
          final ev = Map<String, dynamic>.from(qr['evaluation'] as Map);
          final evalSource = (qr['evaluation_source'] ?? ev['evaluation_source'] ?? 'deterministic_fallback').toString();
          final sourceLabel = evalSource == 'ollama_llm' ? 'AI model' : 'Basic check';
          return Card(
            margin: const EdgeInsets.only(bottom: 12),
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Expanded(
                        child: Text(
                          'Q${index + 1} (${qr['answer_score']}/100): ${qr['question_text']}',
                          style: Theme.of(context).textTheme.titleSmall,
                        ),
                      ),
                      const SizedBox(width: 8),
                      Chip(
                        label: Text(sourceLabel, style: const TextStyle(fontSize: 11)),
                        visualDensity: VisualDensity.compact,
                      ),
                    ],
                  ),
                  const SizedBox(height: 8),
                  BilingualTranscriptWidget(
                    originalTranscript: '${qr['original_spoken_answer'] ?? ''}',
                    primaryLanguage: '${qr['language_detected'] ?? 'unknown'}',
                  ),
                  const SizedBox(height: 8),
                  Text('Strengths: ${((ev['strengths'] as List?) ?? []).join('; ')}'),
                  Text('Weaknesses: ${((ev['weaknesses'] as List?) ?? []).join('; ')}'),
                  Text('Suggestions: ${((ev['suggestions'] as List?) ?? []).join('; ')}'),
                ],
              ),
            ),
          );
        },
      ),
    );
  }
}
