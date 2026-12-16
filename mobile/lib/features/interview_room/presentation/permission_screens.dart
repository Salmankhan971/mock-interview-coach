import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:permission_handler/permission_handler.dart';

import '../../../core/network/api_client.dart';
import '../../interview_setup/data/interview_session_provider.dart';

class MicrophonePermissionScreen extends ConsumerStatefulWidget {
  const MicrophonePermissionScreen({super.key});

  @override
  ConsumerState<MicrophonePermissionScreen> createState() => _MicrophonePermissionScreenState();
}

class _MicrophonePermissionScreenState extends ConsumerState<MicrophonePermissionScreen> {
  String _status = 'Microphone permission has not been requested yet.';

  Future<void> _requestMic() async {
    final res = await Permission.microphone.request();
    if (res.isGranted) {
      ref.read(activeInterviewProvider.notifier).setConsent(microphoneConsent: true);
      final active = ref.read(activeInterviewProvider);
      if (!mounted) return;
      if (active.cameraEnabled) {
        context.push('/camera-permission');
      } else {
        await ref.read(apiClientProvider).startInterview(active.sessionId!, {
          'camera_consent': false,
          'microphone_consent': true,
          'camera_analysis_enabled': false,
          'text_only_mode': false,
        });
        if (mounted) context.go('/live-interview');
      }
    } else if (res.isPermanentlyDenied) {
      setState(() => _status = 'Permission permanently denied. Open app settings to allow microphone access.');
      await openAppSettings();
    } else {
      setState(() => _status = 'Permission denied. You can enable it in settings or use Text-Only mode.');
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Microphone Permission & Consent')),
      body: Padding(
        padding: const EdgeInsets.all(20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            const Card(
              child: Padding(
                padding: EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text('How Speech Processing Works', style: TextStyle(fontWeight: FontWeight.bold)),
                    SizedBox(height: 8),
                    Text('• Audio is transcribed locally via faster-whisper in Urdu and English.'),
                    Text('• Speech metrics measure WPM, pauses, and filler frequency.'),
                    Text('• Temporary WAV audio is deleted immediately after transcription.'),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 16),
            Text(_status),
            const Spacer(),
            FilledButton.icon(
              onPressed: _requestMic,
              icon: const Icon(Icons.mic),
              label: const Text('Grant Microphone Consent & Test'),
            ),
          ],
        ),
      ),
    );
  }
}

class CameraPermissionScreen extends ConsumerStatefulWidget {
  const CameraPermissionScreen({super.key});

  @override
  ConsumerState<CameraPermissionScreen> createState() => _CameraPermissionScreenState();
}

class _CameraPermissionScreenState extends ConsumerState<CameraPermissionScreen> {
  String _status = 'Camera access is optional.';

  Future<void> _requestCamera() async {
    final res = await Permission.camera.request();
    if (res.isGranted) {
      ref.read(activeInterviewProvider.notifier).setConsent(cameraConsent: true);
      if (mounted) context.push('/camera-preview');
    } else if (res.isPermanentlyDenied) {
      setState(() => _status = 'Camera permanently denied. Open app settings to enable camera or continue audio-only.');
      await openAppSettings();
    } else {
      setState(() => _status = 'Camera denied. You may continue with audio-only coaching.');
    }
  }

  Future<void> _continueWithoutCamera() async {
    final active = ref.read(activeInterviewProvider);
    await ref.read(apiClientProvider).startInterview(active.sessionId!, {
      'camera_consent': false,
      'microphone_consent': active.microphoneConsent,
      'camera_analysis_enabled': false,
      'text_only_mode': false,
    });
    if (mounted) context.go('/live-interview');
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Camera Permission & Consent')),
      body: Padding(
        padding: const EdgeInsets.all(20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            const Card(
              child: Padding(
                padding: EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text('Visual Presentation Privacy Notice', style: TextStyle(fontWeight: FontWeight.bold)),
                    SizedBox(height: 8),
                    Text('• Measures ONLY observable framing: face visibility, head pose, upper-body posture, and approximate camera gaze.'),
                    Text('• Never detects emotions, honesty, or psychological confidence.'),
                    Text('• Never records raw video or biometric face embeddings.'),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 16),
            Text(_status),
            const Spacer(),
            FilledButton.icon(
              onPressed: _requestCamera,
              icon: const Icon(Icons.videocam),
              label: const Text('Allow Camera & Preview Framing'),
            ),
            const SizedBox(height: 8),
            OutlinedButton(
              onPressed: _continueWithoutCamera,
              child: const Text('Disable Camera & Continue Audio-Only'),
            ),
          ],
        ),
      ),
    );
  }
}
