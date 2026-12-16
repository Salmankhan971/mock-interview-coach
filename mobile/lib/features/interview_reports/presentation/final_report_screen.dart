import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../shared/widgets/score_badge.dart';
import '../../interview_setup/data/interview_session_provider.dart';

class FinalReportScreen extends ConsumerWidget {
  const FinalReportScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final active = ref.watch(activeInterviewProvider);
    final report = active.latestReport;
    if (report == null) {
      return Scaffold(
        appBar: AppBar(title: const Text('Final Report')),
        body: const Center(child: Text('No report loaded yet.')),
      );
    }

    final scores = Map<String, dynamic>.from(report['final_scores'] as Map);
    final sessionId = report['session_id'] as String;

    return Scaffold(
      appBar: AppBar(title: const Text('Interview Report')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          ScoreCardTile(
            label: 'Overall Coaching Score',
            score: (scores['overall_coaching_score'] as num?)?.toDouble(),
            subtitle: '${scores['coaching_disclaimer']}',
          ),
          const SizedBox(height: 10),
          Row(
            children: [
              Expanded(
                child: ScoreCardTile(
                  label: 'Answer Quality',
                  score: (scores['answer_quality_score'] as num?)?.toDouble(),
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: ScoreCardTile(
                  label: 'Technical Knowledge',
                  score: (scores['technical_knowledge_score'] as num?)?.toDouble(),
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          Row(
            children: [
              Expanded(
                child: ScoreCardTile(
                  label: 'Communication',
                  score: (scores['communication_delivery_score'] as num?)?.toDouble(),
                  subtitle: scores['communication_status']?.toString(),
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: ScoreCardTile(
                  label: 'Visual Presentation',
                  score: (scores['visual_presentation_score'] as num?)?.toDouble(),
                  subtitle: '${scores['visual_status']}',
                ),
              ),
            ],
          ),
          if (scores['missing_data_explanation'] != null) ...[
            const SizedBox(height: 10),
            Card(
              child: Padding(
                padding: const EdgeInsets.all(12),
                child: Text('${scores['missing_data_explanation']}'),
              ),
            ),
          ],
          if (report['evaluation_transparency_note'] != null) ...[
            const SizedBox(height: 10),
            Card(
              color: Colors.amber.shade50,
              child: Padding(
                padding: const EdgeInsets.all(12),
                child: Text('${report['evaluation_transparency_note']}'),
              ),
            ),
          ],
          const SizedBox(height: 16),
          ListTile(
            leading: const Icon(Icons.quiz),
            title: const Text('Question-by-Question Analysis'),
            trailing: const Icon(Icons.chevron_right),
            onTap: () => context.push('/question-analysis'),
          ),
          ListTile(
            leading: const Icon(Icons.visibility),
            title: const Text('Presentation Delivery Analysis'),
            trailing: const Icon(Icons.chevron_right),
            onTap: () => context.push('/presentation-analysis'),
          ),
          ListTile(
            leading: const Icon(Icons.graphic_eq),
            title: const Text('Speech & Communication Analysis'),
            trailing: const Icon(Icons.chevron_right),
            onTap: () => context.push('/speech-analysis'),
          ),
          ListTile(
            leading: const Icon(Icons.calendar_today),
            title: const Text('Personalized 7-Day Improvement Plan'),
            trailing: const Icon(Icons.chevron_right),
            onTap: () => context.push('/improvement-plan'),
          ),
          const SizedBox(height: 16),
          FilledButton.icon(
            onPressed: () => context.push('/pdf-viewer', extra: sessionId),
            icon: const Icon(Icons.picture_as_pdf),
            label: const Text('Open & Share PDF Report'),
          ),
        ],
      ),
    );
  }
}
