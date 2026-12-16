import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../interview_setup/data/interview_session_provider.dart';

class InterviewProgressScreen extends ConsumerWidget {
  const InterviewProgressScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final active = ref.watch(activeInterviewProvider);
    return Scaffold(
      appBar: AppBar(title: const Text('Interview Progress')),
      body: ListView.builder(
        padding: const EdgeInsets.all(16),
        itemCount: active.questions.length,
        itemBuilder: (context, index) {
          final q = active.questions[index];
          final done = index < active.currentIndex;
          final current = index == active.currentIndex;
          return Card(
            child: ListTile(
              leading: Icon(
                done ? Icons.check_circle : (current ? Icons.play_circle : Icons.radio_button_unchecked),
              ),
              title: Text('${q['question']}'),
              subtitle: Text('${q['category']} • ${q['difficulty']}'),
            ),
          );
        },
      ),
    );
  }
}
