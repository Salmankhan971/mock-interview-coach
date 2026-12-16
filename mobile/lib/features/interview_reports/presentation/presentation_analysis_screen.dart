import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../interview_setup/data/interview_session_provider.dart';

class PresentationAnalysisScreen extends ConsumerWidget {
  const PresentationAnalysisScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final report = ref.watch(activeInterviewProvider).latestReport ?? {};
    final pres = Map<String, dynamic>.from((report['presentation_delivery'] as Map?) ?? {});
    final comps = List<Map<String, dynamic>>.from(
      ((pres['components'] as List?) ?? []).map((e) => Map<String, dynamic>.from(e as Map)),
    );

    return Scaffold(
      appBar: AppBar(title: const Text('Presentation Delivery Analysis')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Card(
            color: Theme.of(context).colorScheme.secondaryContainer,
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: Text(
                '${pres['disclaimer'] ?? 'Observable framing & delivery metrics only — not a psychological confidence measurement.'}',
              ),
            ),
          ),
          const SizedBox(height: 12),
          ...comps.map(
            (c) => Card(
              child: ListTile(
                title: Text('${c['name']}'),
                subtitle: Text('${c['evidence']}'),
                trailing: Text(
                  c['score'] != null ? '${c['score']}%' : 'N/A',
                  style: const TextStyle(fontWeight: FontWeight.bold),
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }
}
