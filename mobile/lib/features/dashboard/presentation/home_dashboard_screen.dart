import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/network/api_client.dart';
import '../../../shared/widgets/score_badge.dart';
import '../../authentication/data/auth_provider.dart';

class HomeDashboardScreen extends ConsumerStatefulWidget {
  const HomeDashboardScreen({super.key});

  @override
  ConsumerState<HomeDashboardScreen> createState() => _HomeDashboardScreenState();
}

class _HomeDashboardScreenState extends ConsumerState<HomeDashboardScreen> {
  Map<String, dynamic>? _progress;
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final data = await ref.read(apiClientProvider).getDashboardProgress();
      if (mounted) setState(() => _progress = data);
    } catch (_) {
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final auth = ref.watch(authProvider);
    final avg = (_progress?['average_score'] as num?)?.toDouble();
    final completed = (_progress?['completed_interviews'] as int?) ?? 0;
    final goals = (_progress?['active_goals'] as List?) ?? [];

    return Scaffold(
      appBar: AppBar(
        title: Text('Hi, ${auth.fullName ?? 'Candidate'}'),
        actions: [
          IconButton(icon: const Icon(Icons.person_outline), onPressed: () => context.push('/profile')),
          IconButton(icon: const Icon(Icons.settings_outlined), onPressed: () => context.push('/settings')),
        ],
      ),
      body: RefreshIndicator(
        onRefresh: _load,
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            if (_loading) const LinearProgressIndicator(),
            Row(
              children: [
                Expanded(child: ScoreCardTile(label: 'Average Score', score: avg)),
                const SizedBox(width: 12),
                Expanded(
                  child: Card(
                    child: Padding(
                      padding: const EdgeInsets.all(14),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text('Completed', style: Theme.of(context).textTheme.labelLarge),
                          const SizedBox(height: 6),
                          Text('$completed', style: Theme.of(context).textTheme.headlineSmall),
                          const SizedBox(height: 4),
                          const Text('Mock Sessions'),
                        ],
                      ),
                    ),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 16),
            FilledButton.icon(
              onPressed: () => context.push('/interview-setup'),
              icon: const Icon(Icons.play_arrow),
              label: const Text('Start New Interview'),
            ),
            const SizedBox(height: 10),
            OutlinedButton.icon(
              onPressed: () => context.push('/cv-upload'),
              icon: const Icon(Icons.upload_file),
              label: const Text('Upload / Review Resume (PDF)'),
            ),
            const SizedBox(height: 10),
            OutlinedButton.icon(
              onPressed: () => context.push('/history'),
              icon: const Icon(Icons.history),
              label: const Text('Previous Interviews & Reports'),
            ),
            const SizedBox(height: 20),
            Text('Practice Goals & Recommended Learning', style: Theme.of(context).textTheme.titleMedium),
            const SizedBox(height: 8),
            if (goals.isEmpty)
              const Card(
                child: Padding(
                  padding: EdgeInsets.all(16),
                  child: Text('Complete an interview to unlock your evidence-backed 7-day practice plan.'),
                ),
              )
            else
              ...goals.map((g) {
                final m = Map<String, dynamic>.from(g as Map);
                return Card(
                  child: ListTile(
                    leading: CircleAvatar(child: Text('D${m['day']}')),
                    title: Text('${m['task_title']}'),
                    subtitle: Text('${m['evidence_basis']}'),
                  ),
                );
              }),
          ],
        ),
      ),
    );
  }
}
