import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';

class OnboardingScreen extends StatelessWidget {
  const OnboardingScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Welcome')),
      body: Padding(
        padding: const EdgeInsets.all(20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            const Spacer(),
            Icon(Icons.psychology_alt, size: 64, color: Theme.of(context).colorScheme.primary),
            const SizedBox(height: 16),
            Text(
              'Prepare Smarter in English & Urdu',
              style: Theme.of(context).textTheme.headlineSmall,
              textAlign: TextAlign.center,
            ),
            const SizedBox(height: 12),
            const Card(
              child: Padding(
                padding: EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text('• Upload your PDF CV for personalized questions'),
                    SizedBox(height: 6),
                    Text('• Practice in English, Urdu, or mixed Urdu-English'),
                    SizedBox(height: 6),
                    Text('• Optional camera presentation coaching (no raw video saved, no emotion claims)'),
                    SizedBox(height: 6),
                    Text('• Download PDF/DOCX reports & a 7-day improvement plan'),
                  ],
                ),
              ),
            ),
            const Spacer(),
            FilledButton(
              onPressed: () => context.go('/login'),
              child: const Text('Get Started (Sign In)'),
            ),
            const SizedBox(height: 8),
            OutlinedButton(
              onPressed: () => context.go('/register'),
              child: const Text('Create Free Local Account'),
            ),
          ],
        ),
      ),
    );
  }
}
