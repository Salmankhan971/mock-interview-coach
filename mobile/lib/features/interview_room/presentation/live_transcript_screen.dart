import 'package:flutter/material.dart';

import '../../bilingual_transcription/presentation/bilingual_transcript_widget.dart';

class LiveTranscriptScreen extends StatelessWidget {
  const LiveTranscriptScreen({super.key, this.transcript = ''});

  final String transcript;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Live Bilingual Transcript')),
      body: Padding(
        padding: const EdgeInsets.all(16),
        child: BilingualTranscriptWidget(
          originalTranscript: transcript,
          primaryLanguage: 'bilingual',
        ),
      ),
    );
  }
}
