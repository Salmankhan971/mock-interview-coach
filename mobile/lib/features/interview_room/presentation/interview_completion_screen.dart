import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';

class InterviewCompletionScreen extends StatelessWidget {
  const InterviewCompletionScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Interview Completed')),
      body: Padding(
        padding: const EdgeInsets.all(24),
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Icon(Icons.verified, size: 72, color: Theme.of(context).colorScheme.primary),
            const SizedBox(height: 16),
            Text(
              'Your Mock Interview Report is Ready',
              style: Theme.of(context).textTheme.headlineSmall,
              textAlign: TextAlign.center,
            ),
            const SizedBox(height: 12),
            const Text(
              'Review your bilingual answer evaluations, observable presentation delivery metrics, and personalized 7-day improvement plan.',
              textAlign: TextAlign.center,
            ),
            const SizedBox(height: 24),
            FilledButton(
              onPressed: () => context.go('/final-report'),
              child: const Text('View Final Report'),
            ),
            const SizedBox(height: 10),
            OutlinedButton(
              onPressed: () => context.go('/home'),
              child: const Text('Back to Home Dashboard'),
            ),
          ],
        ),
      ),
    );
  }
}
