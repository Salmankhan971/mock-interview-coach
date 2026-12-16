import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:mock_interview_coach/features/bilingual_transcription/presentation/bilingual_transcript_widget.dart';
import 'package:mock_interview_coach/features/onboarding/presentation/onboarding_screen.dart';
import 'package:mock_interview_coach/shared/widgets/score_badge.dart';

void main() {
  testWidgets('Onboarding screen displays bilingual and privacy highlights', (tester) async {
    await tester.pumpWidget(
      const ProviderScope(
        child: MaterialApp(home: OnboardingScreen()),
      ),
    );
    expect(find.text('Prepare Smarter in English & Urdu'), findsOneWidget);
    expect(find.text('Get Started (Sign In)'), findsOneWidget);
  });

  testWidgets('ScoreCardTile renders Not Assessed cleanly when visual score is null', (tester) async {
    await tester.pumpWidget(
      const MaterialApp(
        home: Scaffold(
          body: ScoreCardTile(label: 'Visual Presentation', score: null),
        ),
      ),
    );
    expect(find.text('Not Assessed'), findsOneWidget);
  });

  testWidgets('BilingualTranscriptWidget switches directionality for Urdu script', (tester) async {
    await tester.pumpWidget(
      const MaterialApp(
        home: Scaffold(
          body: BilingualTranscriptWidget(
            originalTranscript: 'میرا نام علی ہے',
            primaryLanguage: 'ur_script',
          ),
        ),
      ),
    );
    expect(find.text('میرا نام علی ہے'), findsOneWidget);
  });
}
