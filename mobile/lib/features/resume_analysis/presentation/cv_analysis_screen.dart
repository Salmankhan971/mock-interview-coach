import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/network/api_client.dart';
import '../../interview_setup/data/interview_session_provider.dart';

class CvAnalysisScreen extends ConsumerStatefulWidget {
  const CvAnalysisScreen({super.key});

  @override
  ConsumerState<CvAnalysisScreen> createState() => _CvAnalysisScreenState();
}

class _CvAnalysisScreenState extends ConsumerState<CvAnalysisScreen> {
  bool _confirming = false;

  Future<void> _confirmAndContinue() async {
    final active = ref.read(activeInterviewProvider);
    if (active.resumeId == null || active.structuredCv == null) return;
    setState(() => _confirming = true);
    try {
      await ref.read(apiClientProvider).confirmResume(active.resumeId!, active.structuredCv!);
      if (mounted) context.push('/interview-setup');
    } finally {
      if (mounted) setState(() => _confirming = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final active = ref.watch(activeInterviewProvider);
    final cv = active.structuredCv ?? {};
    final analysis = active.cvAnalysis ?? {};
    final skills = List<String>.from((analysis['technical_skill_list'] as List?) ?? (cv['skills'] as List?) ?? []);
    final uncertain = List<Map<String, dynamic>>.from(
      ((cv['uncertain_fields'] as List?) ?? []).map((e) => Map<String, dynamic>.from(e as Map)),
    );

    return Scaffold(
      appBar: AppBar(title: const Text('CV Analysis & Review')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('Candidate Profile', style: Theme.of(context).textTheme.titleMedium),
                  const SizedBox(height: 8),
                  Text('Name: ${cv['name'] ?? 'Not detected'}'),
                  Text('Email: ${cv['email'] ?? 'Not detected'}'),
                  Text('Level: ${analysis['experience_level_estimate'] ?? 'entry'}'),
                  const SizedBox(height: 8),
                  Text('${analysis['candidate_profile'] ?? ''}'),
                ],
              ),
            ),
          ),
          const SizedBox(height: 12),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('Identified Technical Skills', style: Theme.of(context).textTheme.titleMedium),
                  const SizedBox(height: 8),
                  Wrap(
                    spacing: 6,
                    runSpacing: 6,
                    children: skills.map((s) => Chip(label: Text(s))).toList(),
                  ),
                ],
              ),
            ),
          ),
          if (uncertain.isNotEmpty) ...[
            const SizedBox(height: 12),
            Card(
              color: Theme.of(context).colorScheme.secondaryContainer,
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text('Fields Flagged for Confirmation', style: TextStyle(fontWeight: FontWeight.bold)),
                    const SizedBox(height: 6),
                    ...uncertain.map((u) => Text('• ${u['field_name']}: ${u['reason']}')),
                  ],
                ),
              ),
            ),
          ],
          const SizedBox(height: 20),
          FilledButton(
            onPressed: _confirming ? null : _confirmAndContinue,
            child: const Text('Confirm CV & Configure Interview'),
          ),
        ],
      ),
    );
  }
}
