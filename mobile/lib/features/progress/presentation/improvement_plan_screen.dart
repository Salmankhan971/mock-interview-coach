import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../interview_setup/data/interview_session_provider.dart';

class ImprovementPlanScreen extends ConsumerWidget {
  const ImprovementPlanScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final report = ref.watch(activeInterviewProvider).latestReport ?? {};
    final plan = Map<String, dynamic>.from((report['improvement_plan'] as Map?) ?? {});
    final days = List<Map<String, dynamic>>.from(
      ((plan['days'] as List?) ?? []).map((e) => Map<String, dynamic>.from(e as Map)),
    );

    return Scaffold(
      appBar: AppBar(title: const Text('7-Day Improvement Plan')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          if ((plan['strongest_areas'] as List?)?.isNotEmpty == true)
            Card(
              child: ListTile(
                leading: const Icon(Icons.thumb_up_outlined),
                title: const Text('Strongest Areas'),
                subtitle: Text((plan['strongest_areas'] as List).join(', ')),
              ),
            ),
          if ((plan['weakest_areas'] as List?)?.isNotEmpty == true)
            Card(
              child: ListTile(
                leading: const Icon(Icons.flag_outlined),
                title: const Text('Focus Areas'),
                subtitle: Text((plan['weakest_areas'] as List).join(', ')),
              ),
            ),
          const SizedBox(height: 10),
          ...days.map(
            (d) => Card(
              child: Padding(
                padding: const EdgeInsets.all(14),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text('Day ${d['day']}: ${d['task_title']}', style: Theme.of(context).textTheme.titleSmall),
                    const SizedBox(height: 4),
                    Text('Evidence: ${d['evidence_basis']}'),
                    const SizedBox(height: 6),
                    ...((d['action_steps'] as List?) ?? []).map((s) => Text('• $s')),
                  ],
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }
}
